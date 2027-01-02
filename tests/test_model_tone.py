"""Model/tone independence, print preview and output on generated non-personal pages."""
from fixture import *
import base64,zipfile,shutil,json,engine,v4,sr_store,cugan
from PIL import Image,ImageDraw
from unittest.mock import patch

prefs=dict(call('books')['defaults'],version='made')
assert prefs['edition']=='C' and prefs['tuning']==[3,3,5,4]
with t.connect() as c:
    c.execute('insert or replace into workflow values(1,?)',(json.dumps(dict(edition='C',model='cugan')),))
legacy=call('books')['defaults']
assert legacy['model']=='off' and not legacy['autoTone'] and not any(legacy['tuning'])
call('workflow',dict(prefs,model='other'),400)
call('workflow',dict(prefs,tuning=[-1,1,1,1]),400)
raw=io.BytesIO()
with zipfile.ZipFile(raw,'w') as z:
    data=io.BytesIO()
    image=Image.new('L',(224,304),232)
    pen=ImageDraw.Draw(image)
    for k in range(16):pen.line((10,k*18,200,140+k*10),fill=k*14,width=2)
    image.save(data,'PNG');z.writestr('01.png',data.getvalue())
i=call('import',dict(books=(io.BytesIO(raw.getvalue()),'sample.cbz'),loc='local',mode='sfw'))['ids'][0]
uri='preview/render/'+i
if os.environ.get('INK_CUGAN_TEST'):shutil.copytree(os.environ['INK_CUGAN_TEST'],t.HOME/'realcugan')
for model in ['off',*sr_store.METHODS]:
    prefs.update(model=model,tuning=[3,3,5,4])
    call('workflow',prefs)
    actual=call('books')['defaults']
    assert actual['model']==model and actual['tuning']==prefs['tuning']
    d=dict(actual,pair='off',start=1,end=1,page=1,previewToken=call('preview/open',{})['token'])
    if model=='cugan' and not os.environ.get('INK_CUGAN_TEST'):
        call(uri,d,409);continue
    with patch.object(v4,'stages',wraps=v4.stages) as network,patch.object(t.enrich,'upscale',wraps=t.enrich.upscale) as other,patch.object(cugan,'upscale',wraps=cugan.upscale) as se:
        raw=call(uri,dict(d,tuning=[0]*4))
        for ed in 'ABDE':
            page=call(uri,dict(d,edition=ed,tuning=[0]*4))
            assert raw['after']!=page['after']
        adj=call(uri,d)
        assert adj['after']!=raw['after']
        assert call(uri,d)['hit']
        assert network.call_count+other.call_count+se.call_count==int(model!='off')
        if model in ('fast','balanced'):assert other.call_args.args[3]==model
        if model in ('off','cugan'):d.update(edition='E');adj=call(uri,d)
        title='sample-'+model
        call('collection',dict(d,chapters=[dict(id=i,start=1,end=1,label='sample')],tokens={},title=title))
        for _ in range(500):
            b=t.book(i)
            if b['status'] not in ('排队中','制作中'):break
            time.sleep(.1)
        assert b['status']=='已完成',b['progress']
        result=json.loads(b['exports'])[0]
        assert result['recipe']['options']['model']==model
        with (t.folder(b)/result['name']).open('rb') as stream,zipfile.ZipFile(stream) as z:
            assert z.read('1.jpg')==base64.b64decode(adj['after'])
        assert network.call_count+other.call_count+se.call_count==int(model!='off')
        print('Model, all base curves, inference count and EPUB matched:',model)
