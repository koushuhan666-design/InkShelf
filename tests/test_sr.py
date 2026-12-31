from fixture import *
from PIL import Image, ImageDraw
from unittest.mock import patch
import json,zipfile,base64
import sr_store,v4
data=io.BytesIO()
with zipfile.ZipFile(data,'w') as z:
 for n in range(4):
    im=Image.new('RGB',(200,290),(222,210,190))
    ink=ImageDraw.Draw(im); ink.rectangle((25,18,182,265),outline=(30,10,10),width=5)
    ink.line((35+n*15,66,128,190),fill=(130,35,85),width=4)
    raw=io.BytesIO();im.save(raw,'PNG')
    z.writestr(f'{n//2+1:02d}/{n+1}.png',raw.getvalue())
i=call('import',dict(books=(io.BytesIO(data.getvalue()),'encrypted.zip'),mode='nsfw',loc='local'))['ids'][0]
b=t.book(i);src=t.folder(b)/b['source']
ch=dict(id=i,start=3,end=4,label='test')
assert t.chapter_bounds(b)==[(1,2),(3,4)]
def wait():
 for _ in range(1200):
    r=call('sr-progress')
    if not r['active']:return r
    time.sleep(.08)
 raise Exception('stuck')
def build_wait():
 for _ in range(900):
    r=t.book(i)
    if r['status'] not in ('制作中','排队中'):
        assert r['status']=='已完成',r['progress']
        return r
    time.sleep(.08)
 raise Exception('stuck')
def launch(d):
 plan=call('sr-plan',d)
 return call('sr-start',dict(d,proof=plan['proof']))
d=dict(chapters=[ch],method='anime')
call('sr-plan',d,403)
k=call('unlock/'+i,{})['token'];uri=i+'?token='+k;d['tokens']={i:k}
assert call('sr-plan',d)['total']==2
call('sr-start',dict(d,proof='invalid'),409)
call('sr-plan',dict(d,chapters=[dict(ch,start=2)]),409)
with patch.object(t.kindle_mail,'deliver',side_effect=AssertionError('no send')) as smtp:
 launch(d);r=wait();print('Pre-render',r)
 assert (r['done'],r['failed'],r['large'])==(2,0,0)
 assert not json.loads(t.book(i)['exports'])
 assert call('sr-plan',d)['hits']==2
 assert call('sr-plan',dict(d,method='balanced'))['hits']==0
 assert call('storage')['srBytes']>0
 assert all(p.read_bytes().startswith(t.vault.MAGIC) for p in sr_store.root.rglob('*.ink'))
 t.enrich.upscale.cache_clear();sr_store.init(t.HOME)
 code=call('read/'+uri,{})['id']
 assert Image.open(io.BytesIO(call('leaf/'+code+'/1?stored=1'))).size==(200,290)
 assert Image.open(io.BytesIO(call('leaf/'+code+'/3?stored=1'))).size==(400,580)
 assert Image.open(io.BytesIO(call('leaf/'+code+'/3'))).size==(200,290)
 with patch.object(t.enrich,'upscale',side_effect=AssertionError('no inference')) as infer,patch.object(v4,'stages',side_effect=AssertionError('no repeat')) as compute:
    launch(d);assert wait()['hits']==2
    assert call('enhance/'+code+'/3/anime')==call('leaf/'+code+'/3?stored=1')
    q=dict(edition='A',mode='rtl',layout='auto',pair='all',quality=95,trim=True,fill=True,start=3,end=4,page=1,previewToken=call('preview/open',{})['token'],target='web',tokens=d['tokens'])
    prev=call('preview/render/'+uri,q)
    assert prev['through']==2 and '复用超分 2 页' in prev['note'],prev['note']
    assert '复用超分' not in call('preview/render/'+uri,dict(q,edition='C'))['note']
    call('collection',dict(q,chapters=[ch],title='fixture'))
    export=build_wait();assert '复用超分 2 页' in export['progress']
    with t.vault.archive(t.dest(export)/json.loads(export['exports'])[0]['name']) as z:
        assert z.read('1.jpg')==base64.b64decode(prev['after'])
    infer.assert_not_called();compute.assert_not_called()
 print('Encrypted page cache reload, no repeated GPU inference, A spread preview matched final JPEG, C bypassed')
 session=dict(session=code,first=1,last=1,method='fast')
 launch(session);assert not wait()['failed']
 with patch.object(v4,'stages',wraps=v4.stages) as compute:
    call('build/'+uri,dict(q,edition='B',previewToken=''))
    assert '复用超分 3 页' in build_wait()['progress']
    assert compute.call_count==1,compute.call_count
 print('Partly cached spread: exactly one uncached page computed in single file production')
 job=launch(dict(session,first=1,last=4,method='balanced'))
 call('sr-clear',{},409);call('sr-stop',dict(job=job['job']));assert wait()['stopped']
 call('lock',{i:k});call('leaf/'+code+'/3?stored=1',expected=403);call('sr-plan',session,403)
 call('sr-clear',{});assert not call('storage')['srBytes']
 assert len(json.loads(t.book(i)['exports']))==2 and src.is_file()
 smtp.assert_not_called()
 print('Stop, privacy lock, scoped cleanup, no real mail passed')
