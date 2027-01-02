"""Check tone curves, edition-independent enhancement and tuned EPUB on synthetic pages."""
from fixture import *
import base64,itertools,json,zipfile,engine,v4
from PIL import Image
from unittest.mock import patch
for args in itertools.product((0,90),(0,55),(-50,50),(-50,50)):
    lut=engine.tone_lut(args)
    assert lut==sorted(lut) and (lut[0],lut[-1])==(0,255)
assert engine.tone_lut([0]*4)==list(range(256))
tone=[38,0,-9,17]
p=dict(action='save',shelf='nsfw',name='test',edition='A',tuning=tone)
assert call('tone-presets',p)['items'][0]['tuning']==tone
assert not call('tone-presets',dict(shelf='sfw',action='list'))['items']
call('tone-presets',p,409)
assert not call('tone-presets',dict(p,action='delete'))['items']
for bad in (None,{},[0]*3,[91,0,0,0],[0,56,0,0],[0,0,-51,0],[0,0,0,51],[False,0,0,0]):
    call('tone-presets',dict(p,tuning=bad),400)
raw=io.BytesIO()
with zipfile.ZipFile(raw,'w') as z:
    data=io.BytesIO()
    image=Image.new('L',(256,400),128)
    image.paste(220,(10,10,110,200))
    image.save(data,'PNG');z.writestr('01.png',data.getvalue())
i=call('import',dict(books=(io.BytesIO(raw.getvalue()),'mid.cbz'),loc='local',mode='sfw'))['ids'][0]
token=call('preview/open',{})['token']
d=dict(edition='C',mode='rtl',layout='auto',pair='off',quality=95,trim=False,fill=True,start=1,end=1,page=1,previewToken=token,target='web')
uri='preview/render/'+i
with patch.object(v4,'stages',wraps=v4.stages) as network:
    for edition in ('A','B','D'):
        call(uri,dict(d,edition=edition))
    assert network.call_count==1
orig=call(uri,d)
assert call(uri,dict(d,tuning=[0]*4))['hit']
adj=call(uri,dict(d,tuning=tone))
assert orig['after']!=adj['after'] and not adj.get('hit')
assert call(uri,dict(d,tuning=tone))['hit']
call('collection',dict(d,chapters=[dict(id=i,start=1,end=1,label='sample')],tokens={},title='test',tuning=tone))
for _ in range(500):
    b=t.book(i)
    if b['status'] not in ('排队中','制作中'):break
    time.sleep(.1)
assert b['status']=='已完成',b['progress']
result=json.loads(b['exports'])[0]
assert result['recipe']['options']['tuning']==tone
with (t.folder(b)/result['name']).open('rb') as stream,zipfile.ZipFile(stream) as z:
    assert z.read('1.jpg')==base64.b64decode(adj['after'])
print('Tone curves, presets, inference reuse, cache separation and EPUB master passed')
def gray(ink,paper,width=25):
    im=Image.new('L',(240,400),paper)
    im.paste(ink,(12,0,12+width,400))
    return im
import numpy as np
def faded(samples):
    result=engine.suggest_tone(samples)
    a=np.array(gray(135,255))
    if result['edition']!='C':
        if result['edition']!='E':a=v4.line_tones(a)[2 if result['edition']=='A' else 1]
        a=engine.finish_tone(a,result['edition'])[0]
    corrected=engine.ink_proof(np.array(engine.tone_lut(result['tuning']))[a])
    assert corrected[200,22]<engine.ink_proof(135)-18 and corrected[200,210]==217
faded([gray(135,255)])
assert engine.suggest_tone([gray(0,255)])['edition']=='B'
assert engine.suggest_tone([gray(0,212)])['tuning'][1]>0
assert engine.suggest_tone([gray(60,250,140)])['tuning'][2]>0
assert engine.suggest_tone([gray(255,255)])['count']==0
faded([gray(135,255),gray(125,245),gray(0,255)])
# A faded scan with a grey background needs both black and white correction.
scan=call('tone-suggest',dict(samples=[dict(id=i,page=1)]))
lut=engine.tone_lut(scan['tuning'])
assert lut[128]<128 and lut[220]>220 and scan['count']==1
assert engine.suggest_tone([gray(255,255)])['tuning']==[0]*4
import numpy as np
dots=Image.fromarray(((np.indices((400,240)).sum(0)%2)*140+80).astype('uint8'))
screen=engine.suggest_tone([dots])
assert screen['tuning'][3]<=0 and '纹理' in screen['reason']
mixed=engine.suggest_tone([gray(120,255),gray(40,210,160)])
assert mixed['edition']=='C' and max(map(abs,mixed['tuning']))<=6
assert engine.suggest_tone([gray(45,160,155)])['tuning'][1]==0
call('tone-suggest',dict(samples=[dict(id=i,page=2)]),400)
call('tone-suggest',dict(samples=[dict(id=i,page=1)]*6),400)
raw2=io.BytesIO()
with zipfile.ZipFile(raw2,'w') as z:
    buf=io.BytesIO();gray(68,238).save(buf,'PNG');z.writestr('2.png',buf.getvalue())
secret=call('import',dict(books=(io.BytesIO(raw2.getvalue()),'private.cbz'),loc='local',mode='nsfw'))['ids'][0]
params=dict(samples=[dict(id=secret,page=1)])
call('tone-suggest',params,403)
assert call('tone-suggest',dict(params,tokens={secret:call('unlock/'+secret,{})['token']}))['count']==1
print('Local sample analysis, paper/ink bias, blank fallback and private checks passed')

# A common pale ink value with a near-white page and a small solid black header.
test=np.full((500,360),255,np.uint8)
for y in range(0,480,21):
    test[y:y+4,12:346]=100+y%57
    test[y+5:y+6,12:346]=188
test[27:30,30:140]=0
pale=Image.fromarray(test)
proof=engine.suggest_tone([pale]*8+[gray(255,255)])
assert proof['edition']=='E' and proof['count']==8,proof
assert engine.ink_proof(0)==43 and engine.ink_proof(255)==217 and len(set(engine.ink_proof(np.arange(256))))==16
axis=np.arange(256,dtype=np.uint8)[None,:]
mapped=engine.finish_tone(axis,'E')[0].ravel()
assert np.all(np.diff(mapped.astype(int))>=0) and mapped[0]==0 and mapped[-1]==255 and mapped[150]<78
assert engine.finish_tone(test,'E')[0][42,80]<mapped[test[42,80]]
assert engine.suggest_tone([gray(55,210,150)])['edition']!='E'
assert engine.suggest_tone([dots])['edition']!='E'
ticket='a'*32
p=dict(samples=[dict(id=i,page=x+1) for x in range(96)],ticket=ticket)
with patch.object(t,'book',return_value=dict(t.book(i),pages=96)),patch.object(t.reader,'render',return_value=pale) as fetch:
    assert call('tone-suggest',p)['count']==96 and fetch.call_count==96
    call('tone-suggest',dict(p,samples=p['samples']+[dict(id=i,page=97)]),400)
    assert call('tone-progress',dict(ticket=ticket))['done']==-1
assert not t._tone_runs
print('Pale line compensation, screen mapping, protection and 96-page ceiling passed')
