from fixture import *
from unittest.mock import patch
from html.parser import HTMLParser

class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids=set()
    def handle_starttag(self,tag,attrs):
        attr=dict(attrs)
        if 'id' in attr:
            assert attr['id'] not in self.ids
            self.ids.add(attr['id'])
        if attr.get('id') in {'autoSfw','autoNsfw','aiSfw','aiNsfw','useVision','importOnline','importAI'}:
            assert 'checked' not in attr
page=Page()
html=call('').decode()
page.feed(html)
assert not {'autoArchive','directArchive','archivePlan','archiveLogin','archiveList'} & page.ids
assert 'openWorkflow' in page.ids and 'directSetup' in page.ids
assert not {'mailSetup','makeChapter','details','disk','actionsBox','changeChapter'} & page.ids
assert '直接阅读' in html and '加入书架' in html
assert '秘密书架' in html and '普通书架' in html
assert 'NSFW' not in html and 'SFW' not in html
assert {'themeSwitch','direct','add','removedChapters','workMenu','linkedEdit','srTone','readerTone','mailBox','autoSfw','autoNsfw','aiSfw','aiNsfw','useVision','importOnline','importAI','setupForSend','mailSave','appPreferences','preferences','preferenceBox','viewLibraryKey','openMail','openStorage','mailGuide','mailProvider','guideProvider','guideSteps','guideNote','smtpHost','smtpPort','smtpSecurity'} <= page.ids
assert t.kindle_mail.config.parent==t.HOME
with patch.object(t.kindle_mail,'vault') as ring, patch.object(t.kindle_mail,'connect') as smtp:
    assert not call('mail-settings')['sender']
    call('mail-settings',dict(sender='bad',recipient='bad',secret='test'),409)
    ring.set_password.assert_not_called()
    data=dict(sender='0'+'@qq.com',recipient='fixture'+'@kindle.com',secret='fixtureOnly')
    call('mail-settings',data)
    ring.set_password.assert_called_once_with(t.kindle_mail.service,data['sender'],data['secret'])
    info=call('mail-settings')
    assert info['sender']==data['sender'] and info['recipient']==data['recipient'] and 'secret' not in info
    assert info['provider']=='qq' and info['host']=='smtp.qq.com'
    assert data['secret'] not in t.kindle_mail.config.read_text()
    call('mail-settings',{'clear':True})
    ring.delete_password.assert_called_once()
    assert not t.kindle_mail.config.exists()
    smtp.assert_not_called()
print('Empty first launch, mail preferences and Keychain isolation passed')
