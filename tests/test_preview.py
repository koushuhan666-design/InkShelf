"""Use generated, non-personal pages. The trial JPEG must survive into the master EPUB."""
from fixture import *
from unittest.mock import patch
from PIL import Image
import base64, json, zipfile, numpy as np, pymupdf, engine, v4

rng=np.random.default_rng(145)
# Irregular ink crossing the seam, a white gutter, and a repeated page border.
edge=rng.integers(20,230,(600,1),dtype=np.uint8)
left=np.tile(edge,(1,380))
right=np.roll(left,3,axis=0)
report={}
assert engine.join(left,right,False,report=report) is not None and report['shift']==3
assert engine.join(left,np.full_like(left,255),False) is None
assert engine.join(left,np.roll(left,10,axis=0),False) is None
assert engine.join(left,np.flipud(left),False) is None
weak=np.full_like(left,240);weak[:,:5]=edge
report={}
assert engine.join(left,weak,False,report=report) is None and 'review' in report
assert engine.join(left,weak,True) is not None
images=[Image.fromarray(v) for v in (left,right,left,left,right)]
assert [(n,m) for n,m,*_ in engine.groups(images,'ltr','auto',{3:'single'},'C')]==[(1,2),(3,3),(4,5)]
assert all(n==m for n,m,*_ in engine.groups(images,'strip','auto',{},'C'))
assert all(n==m for n,m,*_ in engine.groups([Image.new('L',(600,350))]*2,'ltr','auto',{},'C'))

def add(data,name,private=False):
    return call('import',dict(books=(io.BytesIO(data),name),mode='nsfw' if private else 'sfw',loc='local'))['ids'][0]
def comic(images):
    contents=io.BytesIO()
    with zipfile.ZipFile(contents,'w') as z:
        for n,image in enumerate(images):
            f=io.BytesIO();image.save(f,'PNG');z.writestr(str(n)+'.png',f.getvalue())
    return contents.getvalue()
def wait(i):
    for _ in range(400):
        b=t.book(i)
        if b['status'] not in ('制作中','排队中'):break
        time.sleep(.2)
    assert b['status']=='已完成',b['progress']
    f=t.folder(b)/json.loads(b['exports'])[0]['name']
    with f.open('rb') as stream,zipfile.ZipFile(stream) as z:return z.read('1.jpg')

i=add(comic(images),'sample.zip')
p=call('preview/open',{})['token']
d=dict(edition='C',mode='ltr',layout='auto',pair='auto',quality=95,trim=False,fill=True,start=1,end=5,page=1,marks={'3':'single'},previewToken=p,target='web')
scan=call('preview/scan/'+i,d)
assert [r['page'] for r in scan['rows']]==[1,4] and scan['next']==6
joined=call('preview/render/'+i,d)
assert joined['through']==2 and joined['size']==[1680,1264] and abs(joined['seam']-.5)<.01
separate=call('preview/render/'+i,dict(d,marks={'1':'single'}))
assert separate['through']==1 and separate['size']==[1264,1680]
assert not call('preview/render/'+i,dict(d,quality=85)).get('hit')
assert call('preview/render/'+i,d).get('hit')
assert not t.book(i)['progress'] and not json.loads(t.book(i)['exports'])
call('collection',dict(d,chapters=[dict(id=i,label='chapter',start=1,end=5,marks=d['marks'])],title='sample'))
assert wait(i)==base64.b64decode(joined['after'])
call('preview/render/'+i,d,409)
s=add(comic([Image.new('L',(400,1700),'white')]),'strip.zip')
d.update(previewToken=call('preview/open',{})['token'],end=1,mode='strip',marks={})
a=call('preview/render/'+s,d)
b=call('preview/render/'+s,dict(d,piece=-1))
assert a['count']>=3 and a['piece']==0 and b['piece']==a['count']-1
call('preview/close',d)
assert not t._preview_pages

with pymupdf.open() as pdf:
    for n in range(2):
        page=pdf.new_page(width=260,height=370)
        page.insert_text((30,100),f'Preview quality {n+1}',fontsize=22)
        page.draw_line((16,108),(228,108))
    i=add(pdf.tobytes(),'sheets.pdf',True)
d.update(previewToken=call('preview/open',{})['token'],single=True,end=2,mode='rtl',pair='all',edition='A')
call('preview/render/'+i,d,403)
token=call('unlock/'+i,{})['token']
uri=i+'?token='+token
with patch.object(v4,'stages',wraps=v4.stages) as render:
    page=call('preview/render/'+uri,d)
    assert page['through']==2 and render.call_count==1
    assert call('preview/render/'+uri,d)['hit'] and render.call_count==1
    call('build/'+uri,d)
    assert wait(i)==base64.b64decode(page['after'])
    assert render.call_count==1
assert not list(t.sessionpath.glob('ink-preview-*'))
print('Spread scan, weak seam, manual split, strip slices, private PDF and 1:1 master JPEG reuse passed')
