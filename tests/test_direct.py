from fixture import *
import json,zipfile,shutil
from PIL import Image
from unittest.mock import patch
def make(stem):
    pages=[]
    for n in range(1,7):
        Image.new('RGB',(170,250),(n*20,50,40)).save(base/f'Q{n}.jpg')
        pages.append(dict(size=(170,250),chapter='封面' if n==1 else '第 %03d 頁'%n if n<6 else 'tail marker'))
    t.engine.publish(base,pages,'Q',stem,True)
    return (base/(stem+'.epub')).read_bytes()
def add(raw,priv):
    return call('import',dict(books=(io.BytesIO(raw),'book.epub'),mode='nsfw' if priv else 'sfw',loc='local'))['ids'][0]
def wait(i):
    for _ in range(300):
        b=t.book(i)
        if b['status'] not in ('制作中','排队中'):return b
        time.sleep(.1)
    raise AssertionError('timeout')
def req(uri,name=''):
    i,_,token=uri.partition('?token=')
    d=dict(chapters=[dict(id=i,start=1,end=6)],tokens={i:token})
    choices=call('direct-options',d)['choices']
    d['entries']=next(c for c in choices if c[0]['filename']==name)
    return d
def plan(uri,name=''):return call('direct-info',req(uri,name))
def send(uri,p,expect=200):
    payload=dict(req(uri,p['plans'][0]['filename']),approved=p)
    result=call('direct-send',payload,expect)
    if expect==200 and not result['ok']:
        assert result['repeats'][0]['index']==0 and not result['repeats'][0]['partial']
        assert smtp.call_count>0
        assert call('direct-send',dict(payload,repeatProof=result['proof']))['ok']
    return result
def deliver(path,log,mail):
    assert path.is_relative_to(t.sessionpath) and path.read_bytes()==expected and mail==conf['recipient']
    return '发件服务器已接受邮件'
conf=dict(recipient='reader@example.invalid',sender='sender@example.invalid')
labels=[(1,'封面')]+[(n,f'第 {n:03d} 頁') for n in range(2,194)]+[(194,'尾页')]
assert len(t.enrich.clean(labels,194))<=1
assert not t.enrich.clean([(1,'封面'),(2,'第 002 頁'),(3,'Page 003'),(4,'尾页')],4)
assert [v['page'] for v in t.enrich.clean([(1,'第1话'),(2,'第2话'),(3,'第3话')],3)]==[1,2,3]
assert not t.enrich.clean([(1,'1'),(2,'2'),(3,'3')],3)
assert [v['page'] for v in t.enrich.clean([(1,'第1话'),(2,'第 002 頁'),(3,'第2话'),(4,'第004页')],4)]==[1,3]
with patch.object(t.kindle_mail,'settings',return_value=conf),patch.object(t.kindle_mail,'deliver',side_effect=deliver) as smtp,patch.object(t.engine,'render',side_effect=AssertionError('no reencoding')):
 for priv in (False,True):
    raw=make(str(priv))
    i=add(raw,priv)
    if priv:call('direct-info',req(i),403)
    uri=i+('?token='+call('unlock/'+i,{})['token'] if priv else '')
    old={'toc':[dict(page=n,title='封面' if n==1 else '第 %03d 頁'%n if n<6 else 'footer') for n in range(1,7)]}
    t.sql('update descriptions set info=? where id=?',json.dumps(old),i)
    info=next(x['info'] for x in call('books?mode='+('nsfw' if priv else 'sfw'))['books'] if x['id']==i)
    assert not info['toc'] and not call('read/'+uri,{})['toc']
    p=plan(uri)
    assert p['count']==1 and not p['split']
    smtp.reset_mock()
    send(uri,dict(p,count=2),409)
    send(uri,dict(p,address='other@example.invalid'),409)
    smtp.assert_not_called()
    expected=raw
    for j in range(2):
        assert send(uri,p)['ok']==(j==0)
        b=wait(i)
        assert b['status']=='已完成' and b['exports']=='[]'
    assert smtp.call_count==2
    expected=make('other')
    out=t.dest(b)/'other.epub'
    out.write_bytes(expected)
    t.sql('update books set exports=? where id=?',json.dumps([dict(name='other.epub',digest=hashlib.sha256(expected).hexdigest(),size=len(expected),pages=6)]),i)
    details=plan(uri,'other.epub')
    send(uri,details)
    assert wait(i)['status']=='已完成' and smtp.call_count==3
    if priv:out.file.unlink()
    out.write_bytes(expected[:-1]+b'x')
    # Same-size tampering now disables the export before a job is queued.
    selected=dict(chapters=details['chapters'])
    assert not any(e['filename'] for c in call('direct-options',selected)['choices'] for e in c)
    assert wait(i)['status']=='已完成' and smtp.call_count==3
    assert not list(t.sessionpath.glob('ink-direct-*'))
print('Legacy and new TOC cleanup, mixed labels, private access, identical direct delivery, repeat, existing export and modified file blocked')
