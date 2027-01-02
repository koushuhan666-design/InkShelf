from fixture import *
import sr_store,cv2 as cv,numpy as np,json,zipfile
from PIL import Image
from unittest.mock import patch
buf=io.BytesIO()
with zipfile.ZipFile(buf,'w') as z:
 for n in range(4):
    im=Image.new('RGB',(130,190),(100+n*10,145,180))
    im.paste((210,200,190),(23,37,80,107))
    raw=io.BytesIO();im.save(raw,'PNG');z.writestr(f'Ch{n//2+1}/{n}.png',raw.getvalue())
i=call('import',dict(books=(io.BytesIO(buf.getvalue()),'test.zip'),mode='nsfw',loc='local'))['ids'][0]
k=call('unlock/'+i,{})['token'];uri=i+'?token='+k
ch=dict(id=i,start=1,end=2);title=dict(start=1,end=2,title='第一章')
call('chapter-title/'+i,title,403)
call('chapter-title/'+uri,dict(title,end=4),409)
call('chapter-title/'+uri,title)
b=next(b for b in call('books?mode=nsfw')['books'] if b['id']==i)
assert b['info']['toc'][0]['title']=='第一章' and b['title']!='第一章'
req=dict(chapters=[ch],method='anime',tokens={i:k})
prefs=dict(call('books')['defaults'],version='made')
assert prefs['srTone']=='follow' and prefs['edition']=='C' and prefs['tuning']==[3,3,5,4]
assert call('sr-plan',req)['tone']=='color'
call('workflow',dict(prefs,edition='A'))
assert call('sr-plan',req)['tone']=='A'
call('workflow',dict(prefs,edition='B'))
assert call('sr-plan',req)['tone']=='B'
call('workflow',dict(prefs,edition='C'))
assert call('sr-plan',req)['tone']=='color'
call('workflow',dict(prefs,srTone='A',edition='B'))
assert call('sr-plan',req)['tone']=='A'
call('workflow',dict(prefs,srTone='bad'),400)
call('sr-plan',dict(req,tone='bad'),400)
plan=call('sr-plan',req)
call('sr-start',dict(req,proof=plan['proof'],tone='B'),409)
def launch(tone):
 d=dict(req,tone=tone)
 call('sr-start',dict(d,proof=call('sr-plan',d)['proof']))
 for _ in range(900):
    status=call('sr-progress')
    if not status['active']:
        assert status['done']==2 and not status['failed'] and status['tone']==tone,status
        return status['hits']
    time.sleep(.06)
 raise AssertionError('timeout')
assert launch('A')==0
code=call('read/'+uri,{})['id'];page='leaf/'+code+'/1?stored=1'
baseImage=call(page+'&tone=color')
black=call(page);bright=call(page+'&tone=B')
assert black==call(page+'&tone=A') and len({black,bright,baseImage})==3
assert Image.open(io.BytesIO(black)).mode=='L' and Image.open(io.BytesIO(baseImage)).mode=='RGB'
store=sr_store.Store(t.folder(t.book(i))/t.book(i)['source'])
assert store.read(1)==baseImage
for mode,idx,view in [('A',2,black),('B',1,bright)]:
 import v4
 expected=t.engine.finish_tone(v4.line_tones(store.gray(1))[idx],mode)[0]
 assert np.array_equal(expected,np.asarray(Image.open(io.BytesIO(view))))
with patch.object(t.enrich,'upscale',side_effect=AssertionError('unexpected GPU call')):
 assert launch('B')==2 and call(page)==bright
 assert call('enhance/'+code+'/1/anime?tone=A')==black
 assert store.read(1)==baseImage
 assert launch('color')==2 and call(page)==baseImage
 call(page+'&tone=unknown',expected=400)
assert all(p.read_bytes().startswith(t.vault.MAGIC) for p in sr_store.root.rglob('*.ink'))
call('lock',{i:k});call(page,expected=403)
print('PASS selection rename, defaults, colour/ink/bright pixels, neutral reuse, session lock')
call('appearance',dict(theme='dark'))
assert b'data-theme="dark"' in call('')
call('appearance',dict(theme='invalid'),400)
assert b'data-theme="dark"' in call('')
call('appearance',dict(theme='light'))
assert b'data-theme="dark"' not in call('')
print('PASS persisted dark mode, validation and reset')

call('appearance',dict(theme='system'))
assert b'data-theme="system"' in call('')
