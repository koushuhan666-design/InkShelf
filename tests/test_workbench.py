"""Version safety, page edits, cache isolation and landscape output on synthetic pages."""
from fixture import *
from PIL import Image
from unittest.mock import patch
import base64,json,zipfile
import sr_store
raw=io.BytesIO()
with zipfile.ZipFile(raw,'w') as z:
    for n in range(6):
        p=io.BytesIO();Image.new('RGB',(360,240) if n==3 else (155,240),(35*n+20,)*3).save(p,'PNG')
        z.writestr(('a/' if n<4 else 'b/')+str(n)+'.png',p.getvalue())
def get(b):return json.loads(t.book(b)['exports'])
def wait(i,success=True):
    for _ in range(600):
        b=t.book(i)
        if b['status'] not in ('排队中','制作中'):
            assert (b['status']=='已完成')==success,b['progress']
            return get(i)
        time.sleep(.08)
    raise AssertionError('timeout')
def ref(f):return {k:f[k] for k in ('name','digest','selection')}
def exercise(mode):
    i=call('import',dict(books=(io.BytesIO(raw.getvalue()),'test.cbz'),loc='local',mode=mode))['ids'][0]
    token=call('unlock/'+i,{})['token'] if mode=='nsfw' else ''
    uri=i+('?token='+token if token else '')
    b=t.book(i);src=t.folder(b)/b['source']
    first=dict(id=i,start=1,end=4,label='one',marks={'1':'single','2':'join','4':'split'})
    last=dict(id=i,start=5,end=6,label='two')
    d=dict(title='test',target='web',mode='rtl',pair='off',quality=95,layout='auto',trim=False,fill=True,
           sideways=True,edition='C',tokens={i:token},chapters=[first])
    preview=call('preview/open',{})['token']
    p=dict(d,start=1,end=4,page=2,previewToken=preview,marks=first['marks'])
    a=call('preview/render/'+uri,p)
    assert a['through']==3 and a['turned'] and a['size']==[1264,1680]
    image=Image.open(io.BytesIO(base64.b64decode(a['after'])))
    assert image.getpixel((500,300))>image.getpixel((500,1300))
    assert call('preview/render/'+uri,dict(p,page=4))['count']==2
    assert not call('preview/render/'+uri,dict(p,sideways=False))['turned']
    assert not call('preview/render/'+uri,dict(p,page=1))['turned']
    call('preview/render/'+uri,dict(p,marks={'1':'join','2':'split'}),409)
    disabled=sr_store.Store(src)
    tmp=io.BytesIO();Image.new('RGB',(310,480),'red').save(tmp,'PNG');disabled.save(1,'anime',tmp.getvalue())
    with patch.object(sr_store.Store,'gray',side_effect=AssertionError('cache bypass failed')):
        q=call('preview/render/'+uri,dict(p,page=1,reuseSR=False,edition='B'))
        assert '复用超分' not in q['note']
    call('collection',dict(d,previewToken=preview));old=wait(i)[0]
    assert old['recipe']['marks']==[first['marks']] and old['turned']==[2] and old['pages']==4
    oldfile=t.output_asset(t.book(i),old)
    with t.vault.archive(oldfile) as z:
        assert z.read('2.jpg')==base64.b64decode(a['after'])
        assert b'ink-turned-2' in z.read('book.opf')
    opened=call('read/'+uri,dict(output=old['name']))
    assert opened['spreads']==[2] and opened['turned']==[2]
    assert sr_store.Store(oldfile).read(1) is None
    assert Image.open(io.BytesIO(call('leaf/'+opened['id']+'/1?stored=1'))).size==(1264,1680)
    call('collection',dict(d,chapters=[first,last]));both,prior=wait(i)
    assert prior==old
    call('collection',dict(d,replace=ref(both)),409)
    call('collection',dict(d,replace=dict(ref(old),digest='changed')),409)
    picked=dict(id=i,filename=old['name'])
    details=call('direct-options',dict(d,probe=True))
    assert len(details['versions'][0])==2
    req=dict(d,picks=[picked])
    entries=call('direct-options',req)['choices'][0]
    assert len(entries)==1 and entries[0]['filename']==old['name']
    with patch.object(t.kindle_mail,'settings',return_value=dict(sender='test@example.invalid',recipient='device@example.invalid')):
        assert call('direct-info',dict(req,entries=entries))['plans'][0]['digest']==old['digest']
        call('direct-info',dict(d,picks=[dict(picked,filename=both['name'])],entries=entries),409)
    req2=dict(d,chapters=[first,last],picks=[picked,dict(id=i,filename=both['name'])])
    assert len(call('direct-options',req2)['choices'][0])==2
    change=dict(d,chapters=[dict(first,marks={'2':'single','3':'single'})],replace=ref(old))
    with patch.object(t.engine,'validate',side_effect=ValueError('test')):
        call('collection',change);assert wait(i,False)==[both,old] and oldfile.is_file()
    call('collection',change);new,remaining=wait(i)
    assert remaining==both and new['name']!=old['name'] and not oldfile.is_file() and new['turned']==[4]
    assert not call('direct-options',req)['choices']
    call('leaf/'+opened['id']+'/1?stored=1',expected=404)
    assert disabled.read(1) and sr_store.Store(t.output_asset(t.book(i),new)).read(1) is None
    call('sr-clear',{});assert not disabled.read(1)
    print(mode,'preview, rotation, approval, cache, exact versions and rollback OK')
exercise('sfw')
with zipfile.ZipFile(raw,"a") as z:z.comment=b"separate encrypted fixture"
exercise('nsfw')
