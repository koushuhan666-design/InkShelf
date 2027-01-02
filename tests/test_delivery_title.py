"""Check the actual outgoing files and package titles without contacting SMTP."""
from fixture import *
from unittest.mock import patch
from PIL import Image
from xml.etree import ElementTree as ET
import json,zipfile,engine,numpy as np
ramp=np.tile(np.arange(256,dtype='uint8'),(120,1))
row=engine.clear_ink(ramp)[0]
assert (np.diff(row.astype(int))>=0).all() and row[0]==0 and row[12]==12 and 143<row[128]<160 and 232<row[232]<251
assert t.delivery_title(dict(title='One Punch Man 2-A-05ef86c00800.epub'))=='One Punch Man 2'
assert t.delivery_title(dict(title='CON'))=='_CON'
assert t.delivery_title(dict(title='第 19 卷',series='漫画 99'))=='漫画 99'
title='城市 & 海'
data=io.BytesIO()
with zipfile.ZipFile(data,'w') as z:
    for n in range(2):
        buf=io.BytesIO();Image.fromarray(ramp).save(buf,'PNG')
        z.writestr(f'{n}.png',buf.getvalue())
i=call('import',dict(books=(io.BytesIO(data.getvalue()),'test-1.cbz'),mode='sfw',series=title,loc='local'))['ids'][0]
def wait():
    for _ in range(1000):
        b=t.book(i)
        if b['status'] not in ('制作中','排队中'):
            assert b['status']=='已完成',b['progress']
            return json.loads(b['exports'])[0]
        time.sleep(.06)
    raise AssertionError('timeout')
def inspect(p):
    assert p.name==title+'.epub',p.name
    with zipfile.ZipFile(p) as z:
        assert z.testzip() is None
        assert ET.fromstring(z.read('book.opf')).find('.//{*}title').text==title
        assert ET.fromstring(z.read('nav.xhtml')).find('.//{*}h1').text==title
        return z.read('1.jpg')
seen=[]
def deliver(p,*args):
    seen.append(inspect(p))
    return '发件服务器已接受邮件'
account=dict(sender='test@example.invalid',recipient='device@example.invalid')
chapters=[dict(id=i,start=1,end=2,label='第一卷')]
with patch.object(t.kindle_mail,'settings',return_value=account),patch.object(t.kindle_mail,'deliver',side_effect=deliver) as smtp:
    d=dict(**account,send=True,chapters=chapters,title='城市 & 海 · 第一卷',edition='D',mode='rtl',sideways=True,
           pair='off',layout='auto',trim=True,fill=False,target='mail',quality=95)
    call('collection',d);f=wait()
    assert smtp.call_count==1 and f['recipe']['options']['edition']=='D'
    choice=call('direct-options',dict(chapters=chapters,probe=True))
    q=dict(chapters=chapters,picks=[choice['versions'][0][0]],entries=choice['choices'][0])
    q['approved']=call('direct-info',q)
    assert q['approved']['plans'][0]['stem']==title
    warning=call('direct-send',q);assert warning['repeats']
    call('direct-send',dict(q,repeatProof=warning['proof']))
    wait();assert smtp.call_count==2 and seen[0]==seen[1]
    src=t.dest(t.book(i))/f['name']
    assert hashlib.sha256(src.read_bytes()).hexdigest()==f['digest']
    with zipfile.ZipFile(src) as z:assert z.read('1.jpg')==seen[0]
    legacy=base/'legacy'
    legacy.mkdir()
    old=base/'old-B-91abcdef4300-邮件Q85.epub'
    with zipfile.ZipFile(src) as r,zipfile.ZipFile(old,'w') as w:
        for part in r.infolist():
            raw=r.read(part)
            if part.filename in ('book.opf','nav.xhtml'):raw=t.epub_limit.rename_xml(raw,part.filename,old.stem)
            w.writestr(part,raw)
    assert inspect(t.delivery_copy(old,legacy/'send',title,False))==seen[0]
print('Clean title, escaped metadata, unchanged image bytes, direct resend, legacy and make-and-send passed with mock SMTP')
