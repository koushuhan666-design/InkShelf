"""Single-recipient Send to Kindle using a user-owned QQ sender."""
import json, ssl, smtplib
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import make_msgid,formatdate
from pathlib import Path
from keyring.backends.macOS import Keyring
import re

import os
config=Path(os.environ.get('INKSHELF_COMMUNITY_HOME',Path.home()/'Library/Application Support/InkShelfCommunity'))/'kindle-mail.json'
service='InkShelfCommunity.QQ.SMTP'
vault=Keyring()

def settings():
    return validate(json.loads(config.read_text()))

def validate(data):
    if not re.fullmatch(r'[0-9]+@qq\.com',data['sender']) or not re.fullmatch(r'[A-Za-z0-9._+-]+@kindle\.com',data['recipient']):
        raise ValueError('邮箱配置无效')
    return data

def save(sender,recipient,secret):
    import tempfile
    data=validate(dict(sender=sender,recipient=recipient))
    if not secret or not secret.isascii() or not secret.isalnum() or len(secret)>128:
        raise ValueError('请输入邮箱提供的 SMTP 授权码')
    with tempfile.NamedTemporaryFile(mode='w',dir=config.parent,delete=False) as out:
        json.dump(data,out)
    try:
        vault.set_password(service,sender,secret)
        os.replace(out.name,config)
    finally:
        Path(out.name).unlink(missing_ok=True)

def clear():
    if not config.exists():return
    sender=settings()['sender']
    if vault.get_password(service,sender) is not None:
        vault.delete_password(service,sender)
    config.unlink(missing_ok=True)

def connect():
    return smtplib.SMTP_SSL('smtp.qq.com',465,timeout=35,context=ssl.create_default_context())

def deliver(book,log,expected):
    conf=settings()
    if conf['recipient']!=expected:return '收件地址有变，已停止提交'
    sender,recipient=conf['sender'],conf['recipient']
    if book.suffix!='.epub' or book.stat().st_size>50_000_000:
        return '附件超出本地邮件限制或格式不符，请用网页推送'
    secret=vault.get_password(service,sender)
    if not secret:return '请在发送设置中重新保存 QQ 邮箱授权码'
    msg=EmailMessage(policy=SMTP)
    msg['From']=sender
    msg['To']=recipient
    msg['Subject']=book.stem
    msg['Date']=formatdate(localtime=True)
    msg['Message-ID']=make_msgid(domain='qq.com')
    msg.set_content('InkShelf')
    msg.add_attachment(book.read_bytes(),maintype='application',subtype='epub+zip',filename=book.name)
    raw=msg.as_bytes()
    submitted=False
    try:
        with connect() as smtp:
            smtp.login(sender,secret)
            if len(raw)>int(smtp.esmtp_features.get('size') or 100_000_000):
                return '邮件编码后超出发件服务器限制，请改用网页推送'
            log('正在提交到 QQ 邮箱 · '+book.name)
            submitted=True
            smtp.sendmail(sender,[recipient],raw)
        return 'QQ 邮箱已接受邮件 · Amazon 入库待核验 · 设备下载未知'
    except smtplib.SMTPAuthenticationError:return '授权失效，请重新验证 QQ 邮箱授权码'
    except (smtplib.SMTPResponseException,smtplib.SMTPRecipientsRefused):return '发件服务器拒绝了邮件，请检查邮箱或改用网页推送'
    except Exception:return '邮件提交结果不明，请先核对已发送和云端书库' if submitted else '连接 QQ 邮箱失败，尚未提交'
