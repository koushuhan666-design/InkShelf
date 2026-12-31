"""Exercise provider-specific settings without network access or real credentials."""
from fixture import *
from unittest.mock import patch,MagicMock
import json, ssl, smtplib
m=t.kindle_mail
recipient='library'+'@kindle.com'
epub=base/'sample.epub'
epub.write_bytes(b'fixture')
with patch.object(m,'vault') as ring, patch.object(smtplib,'SMTP_SSL') as secure, patch.object(smtplib,'SMTP') as upgrade:
    # The previous release stored two addresses and a separate QQ Keychain entry.
    m.config.write_text(json.dumps(dict(sender='0'+'@qq.com',recipient=recipient)))
    assert m.settings()['provider']=='qq' and m.credential(m.settings())==m.service
    ring.get_password.return_value='fakeOnly'
    for name,domain,server,port in [('qq','qq.com','smtp.qq.com',465),
        ('gmail','gmail.com','smtp.gmail.com',465),('163','163.com','smtp.163.com',465),
        ('126','126.com','smtp.126.com',465),('icloud','icloud.com','smtp.mail.me.com',587),
        ('custom','example.invalid','smtp.example.invalid',2525)]:
        sender='1@'+domain
        payload=dict(provider=name,sender=sender,recipient=recipient,secret='fakeOnly')
        if name=='custom':payload.update(host=server,port=port,security='starttls')
        if name=='gmail':payload['secret']='fake Only'
        if name=='icloud':payload['secret']='fake-test-only'
        call('mail-settings',payload)
        assert not secure.called and not upgrade.called
        assert 'fake' not in m.config.read_text()
        public=call('mail-settings')
        assert 'secret' not in public and public['host']==server and public['port']==port
        assert ring.set_password.call_args.args[2]==payload['secret'].replace(' ','')
        assert call('recipient')['limit']==m.budget(public)
        connector=secure if port==465 else upgrade
        wire=connector.return_value
        wire.__enter__.return_value=wire
        wire.esmtp_features={}
        assert m.deliver(epub,lambda _:None,recipient).startswith('发件服务器已接受邮件')
        assert connector.call_args.args==(server,port)
        if port!=465:
            context=wire.starttls.call_args.kwargs['context']
            assert [c[0] for c in wire.method_calls][:4]==['ehlo','starttls','ehlo','login']
        else:context=connector.call_args.kwargs['context']
        assert context.check_hostname and context.verify_mode==ssl.CERT_REQUIRED
        wire.login.assert_called_once_with(sender,'fakeOnly')
        assert wire.sendmail.call_count==1
        secure.reset_mock();upgrade.reset_mock()
    before=m.config.read_bytes()
    for override in [dict(host='https://example.invalid'),dict(host='other.example.invalid',secret=''),
        dict(port=65536),dict(port=True),dict(security='plain'),dict(provider='unknown'),
        dict(sender='bad\r\nBcc: a'),dict(recipient='x@example.invalid'),dict(provider='gmail')]:
        call('mail-settings',{**payload,**override},409)
        assert m.config.read_bytes()==before
    upgrade.return_value.starttls.side_effect=smtplib.SMTPNotSupportedError()
    m.deliver(epub,lambda _:None,recipient)
    upgrade.return_value.login.assert_not_called()
    upgrade.return_value.sendmail.assert_not_called()
    upgrade.return_value.close.assert_called_once()
print('Legacy configuration, 6 SMTP profiles, verified TLS, no plaintext fallback, scoped credentials passed')
