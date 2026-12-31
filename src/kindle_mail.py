"""Send one document through the user's TLS-protected SMTP account."""
import json, os, re, smtplib, ssl, tempfile
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import make_msgid,formatdate
from pathlib import Path
from keyring.backends.macOS import Keyring

config=Path(os.environ.get('INKSHELF_COMMUNITY_HOME',Path.home()/'Library/Application Support/InkShelfCommunity'))/'kindle-mail.json'
service='InkShelfCommunity.QQ.SMTP'
vault=Keyring()
# Host, TLS port, security, allowed domains and conservative pre-encoding EPUB budget in MB.
profiles={
    'qq':('smtp.qq.com',465,'ssl',('qq.com','foxmail.com'),34),
    'gmail':('smtp.gmail.com',465,'ssl',('gmail.com','googlemail.com'),17),
    '163':('smtp.163.com',465,'ssl',('163.com',),15),
    '126':('smtp.126.com',465,'ssl',('126.com',),15),
    'icloud':('smtp.mail.me.com',587,'starttls',('icloud.com','me.com','mac.com'),13)
}
domain_re=re.compile(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}')

def settings():
    return validate(json.loads(config.read_text()))

def validate(data):
    provider=data.get('provider','qq')
    sender=data['sender'].strip()
    recipient=data['recipient'].strip()
    local,_,domain=sender.rpartition('@')
    domain=domain.lower()
    if (not re.fullmatch(r'[a-zA-Z0-9_+%-]+(?:\.[a-zA-Z0-9_+%-]+)*',local)
            or len(local)>64 or len(sender)>254 or not domain_re.fullmatch(domain)):
        raise ValueError('请填写完整的发件邮箱地址。')
    if not re.fullmatch(r'[a-zA-Z0-9_+-]+(?:\.[a-zA-Z0-9_+-]+)*@kindle\.com',recipient,re.I) or len(recipient)>180:
        raise ValueError('请填写亚马逊分配的 @kindle.com 个人文档地址。')
    if not isinstance(provider,str):raise ValueError('请选择邮箱服务商。')
    if provider=='custom':
        host=data.get('host','')
        port=data.get('port')
        security=data.get('security')
        if not isinstance(host,str) or len(host)>253 or not domain_re.fullmatch(host.strip().lower()):
            raise ValueError('请填写服务商提供的 SMTP 域名，不含协议、端口或路径。')
        host=host.strip().lower()
        if type(port)!=int or not 1<=port<=65535 or security not in ('ssl','starttls'):
            raise ValueError('请核对 SMTP 端口和加密方式。')
    elif provider in profiles:
        host,port,security,domains,_=profiles[provider]
        if domain not in domains:raise ValueError('发件地址与服务商不符。自有域名请选「自定义 SMTP」。')
    else:raise ValueError('请选择邮箱服务商。')
    return dict(provider=provider,sender=local+'@'+domain,recipient=recipient,
                host=host,port=port,security=security)

def budget(conf):
    return profiles[conf.get('provider','qq')][-1] if conf.get('provider','qq') in profiles else 12

def credential(conf):
    if conf.get('provider','qq')=='qq':return service
    return f"{service.removesuffix('.QQ.SMTP')}.SMTP.{conf['provider']}.{conf['security']}.{conf['host']}:{conf['port']}"

def save(sender,recipient,secret,**options):
    data=validate(dict(sender=sender,recipient=recipient,**options))
    label=credential(data)
    if data['provider']=='gmail':secret=secret.replace(' ','')
    if not secret:
        old=settings() if config.exists() else None
        if not old or credential(old)!=label or old['sender']!=data['sender'] or not vault.get_password(label,data['sender']):
            raise ValueError('请填写该发件邮箱的客户端授权码或应用专用密码。')
    elif not secret.isascii() or not secret.isprintable() or len(secret)>256:
        raise ValueError('请检查授权码，勿包含换行或非英文符号。')
    with tempfile.NamedTemporaryFile(mode='w',dir=config.parent,delete=False) as out:
        json.dump(data,out)
    try:
        if secret:vault.set_password(label,data['sender'],secret)
        os.replace(out.name,config)
    finally:
        Path(out.name).unlink(missing_ok=True)

def clear():
    if not config.exists():return
    conf=settings()
    label=credential(conf)
    if vault.get_password(label,conf['sender']) is not None:
        vault.delete_password(label,conf['sender'])
    config.unlink(missing_ok=True)

def connect(conf):
    context=ssl.create_default_context()
    if conf['security']=='ssl':
        return smtplib.SMTP_SSL(conf['host'],conf['port'],timeout=35,context=context)
    if conf['security']!='starttls':raise ValueError('需要 TLS 加密')
    smtp=smtplib.SMTP(conf['host'],conf['port'],timeout=35)
    try:
        smtp.ehlo()
        smtp.starttls(context=context)
        smtp.ehlo()
        return smtp
    except Exception:
        smtp.close()
        raise

def deliver(book,log,expected):
    conf=settings()
    if conf['recipient']!=expected:return '收件地址有变，已停止提交'
    sender,recipient=conf['sender'],conf['recipient']
    if book.suffix!='.epub' or book.stat().st_size>50_000_000:
        return '附件超出本地邮件限制或格式不符，请用网页推送'
    secret=vault.get_password(credential(conf),sender)
    if not secret:return '请在发送设置中填写授权码或应用专用密码'
    msg=EmailMessage(policy=SMTP)
    msg['From']=sender
    msg['To']=recipient
    msg['Subject']=book.stem
    msg['Date']=formatdate(localtime=True)
    msg['Message-ID']=make_msgid(domain=sender.rsplit('@',1)[1])
    msg.set_content('InkShelf')
    msg.add_attachment(book.read_bytes(),maintype='application',subtype='epub+zip',filename=book.name)
    raw=msg.as_bytes()
    submitted=False
    try:
        with connect(conf) as smtp:
            smtp.login(sender,secret)
            if len(raw)>int(smtp.esmtp_features.get('size') or 100_000_000):
                return '邮件编码后超出发件服务器限制，请改用网页推送'
            log('正在提交到发件服务器 · '+book.name)
            submitted=True
            smtp.sendmail(sender,[recipient],raw)
        return '发件服务器已接受邮件 · Amazon 入库待核验 · 设备下载未知'
    except smtplib.SMTPAuthenticationError:return '身份验证失败，请检查 SMTP 权限、授权码或应用专用密码'
    except (smtplib.SMTPResponseException,smtplib.SMTPRecipientsRefused):return '发件服务器拒绝了邮件，请检查邮箱或改用网页推送'
    except Exception:return '邮件提交结果不明，请先核对已发送和云端书库' if submitted else '邮件服务器连接或加密验证失败，尚未提交'
