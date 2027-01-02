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
for priv in [False,True]:
    raw=make('book'+str(priv))
    i=add(raw,priv)
    token=call('unlock/'+i,{})['token'] if priv else ''
    query=req(i+'?token='+token)
    mode='nsfw' if priv else 'sfw'
    d=dict(query,mode=mode,channel='web',approved=True)
    with patch.object(t.kindle_mail,'deliver',side_effect=AssertionError('NO MAIL')) as smtp:
        call('web-copy',dict(d,approved=False),409)
        call('web-copy',dict(d,channel='mail'),409)
        call('direct-send',d,409)
        if priv:call('web-copy',dict(d,tokens={}),403)
        with patch.object(t,'WEB_LIMIT',100):call('web-copy',d,409)
        assert not list(t.sessionpath.glob('ink-web-*'))
        r=call('web-copy',d);out=Path(r['path'])
        assert out.is_relative_to(t.sessionpath) and out.read_bytes()==raw and r['count']==1
        call('web-copy',d,409)
        call('web-clean',dict(token='wrong'));assert out.exists()
        call('web-clean',dict(token=r['token']));assert not out.exists()
        opts=dict(title='Test',edition='C',mode='rtl',layout='auto',target='web',strategy='compress',quality=95,pair='off',chapters=[dict(query['chapters'][0],label='demo')],tokens=query['tokens'],web=True,channel='web',send=False)
        call('collection',dict(opts,target='mail'),409)
        call('collection',dict(opts,send=True),409)
        call('collection',opts);b=wait(i)
        assert b['status']=='已完成',b['progress']
        job=call('print-jobs',dict(mode=mode))['jobs'][-1]
        assert job['web'] and not job['account'] and job['webCount']==1 and not job['sent']
        jobreq=dict(job=job['key'],mode=mode,channel='web',approved=True,tokens=query['tokens'])
        if priv:call('web-copy',dict(jobreq,tokens={}),403)
        call('web-copy',dict(jobreq,mode='sfw' if priv else 'nsfw'),409)
        r=call('web-copy',jobreq)
        out=Path(r['path']);assert t.reader.info(out)[0]==6
        t.expire_web(r['token']);assert not out.exists()
        assert not call('web-status')['tokens'] and not list(t.sessionpath.glob('ink-web-*'))
        assert t.verified(*t.direct_asset(t.book(i),json.loads(b['exports'])[0]['name']))
        smtp.assert_not_called()
    print('Web handoff, guard, cleanup, expiry, build and no mail passed',priv)
