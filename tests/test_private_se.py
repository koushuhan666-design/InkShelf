"""Test both shelves with disposable data, a fake external mount, and no outbound traffic."""
from fixture import *
import json,zipfile,shutil,subprocess
from unittest.mock import patch
from PIL import Image,ImageDraw
import sr_store,cugan

fake=base/'remote-test';fake.mkdir()
call('location',dict(path=str(fake)))
remote=t.active()
raw=io.BytesIO()
with zipfile.ZipFile(raw,'w') as z:
    for n in range(3):
        im=Image.new('RGB',(180,250),(248-n*16,248,240))
        d=ImageDraw.Draw(im)
        d.rectangle((20,10,160,225),outline=(10,10,15),width=3)
        d.line((22,190,135,30+n*12),fill=(25,12,20),width=3)
        d.text((45,141),'INK 123',fill=(10,10,10))
        frame=io.BytesIO();im.save(frame,'PNG')
        z.writestr(f'{n+1}.png',frame.getvalue())
i=call('import',dict(books=(io.BytesIO(raw.getvalue()),'private-example.cbz'),mode='nsfw',loc=remote['id']))['ids'][0]
src=t.folder(t.book(i))/t.book(i)['source']
assert isinstance(src,t.vault.Asset) and src.file.is_relative_to(fake)
token=call('unlock/'+i,{})['token'];uri=i+'?token='+token
ch=dict(id=i,start=1,end=3,label='Test')
d=dict(method='cugan',chapters=[ch],tone='color',tokens={i:token})
req=dict(title='Test',edition='D',model='cugan',mode='rtl',layout='auto',target='web',strategy='compress',quality=95,pair='off',chapters=[ch],tokens=d['tokens'])
call('sr-plan',dict(d,tokens={}),403)
call('collection',dict(req,tokens={}),403)
assert 'Real-CUGAN' in call('sr-plan',d,409)['error']
assert 'Real-CUGAN' in call('collection',req,409)['error']
if os.name!='nt':
    redirected=base/'test-redirect';redirected.mkdir()
    (redirected/'.scratch').symlink_to(fake,target_is_directory=True)
    try:cugan.scratch(redirected)
    except cugan.ModelError:pass
    else:raise AssertionError('unsafe path accepted')
print('Missing model, access checks and redirected scratch handled')
model=os.environ.get('INK_CUGAN_TEST')
if not model:raise SystemExit(0)
shutil.copytree(model,t.HOME/'realcugan')
def assert_encrypted():
    assert not list(t.sessionpath.glob('ink-se-*'))
    for p in fake.rglob('*'):
        if p.is_file() and p.name not in ('.sealed','.inkshelf-id'):
            assert p.suffix=='.ink' and p.read_bytes().startswith(t.vault.MAGIC)
    assert all(p.read_bytes().startswith(t.vault.MAGIC) for p in sr_store.root.rglob('*.ink'))
def fail(args,**kw):
    path=Path(kw['cwd'])
    assert path.is_relative_to(t.sessionpath) and not path.is_relative_to(fake)
    assert 'private-example' not in str(args) and str(fake) not in str(args)
    if os.name!='nt':assert (path.stat().st_mode&0o077)==0 and ((path/'input.png').stat().st_mode&0o077)==0
    raise subprocess.TimeoutExpired(args,1)
with patch.object(cugan.subprocess,'run',side_effect=fail):
    try:cugan.upscale(src,1)
    except cugan.ModelError:pass
    else:raise AssertionError('missing model failure')
assert_encrypted()
def wait(test):
    for _ in range(1600):
        if test():return
        time.sleep(.06)
    raise AssertionError('timeout')
with patch.object(t.kindle_mail,'deliver',side_effect=AssertionError('mail disabled')) as mail:
    plan=call('sr-plan',d);assert plan['hits']==0
    call('sr-start',dict(d,proof=plan['proof']))
    wait(lambda:not call('sr-progress')['active'])
    assert call('sr-plan',d)['hits']==3
    assert_encrypted()
    store=sr_store.Store(src)
    assert store.gray(1,'anime') is None
    assert store.gray(1,'cugan').shape==(500,360)
    code=call('read/'+uri,{})['id']
    assert Image.open(io.BytesIO(call('leaf/'+code+'/1?stored=1'))).size==(360,500)
    assert call('sr-plan',dict(method='cugan',session=code,first=1,last=3))['hits']==3
    with patch.object(cugan,'upscale',side_effect=AssertionError('incorrect cache miss')):
        proof=call('preview/open',{})['token']
        preview=call('preview/render/'+uri,dict(req,start=1,end=3,page=1,previewToken=proof))
        assert 'Real-CUGAN' in preview['note'] and '复用超分' in preview['note']
        call('collection',dict(req,previewToken=proof))
        wait(lambda:not t.print_queue.scheduled)
    b=t.book(i)
    assert b['status']=='已完成',b['progress']
    f=json.loads(b['exports'])[0];asset=t.output_asset(b,f)
    assert isinstance(asset,t.vault.Asset) and t.verified(asset,f['digest']) and t.reader.info(asset)[0]==3
    assert f['recipe']['options']['model']=='cugan'
    assert not call('print-jobs',dict(mode='sfw'))['jobs']
    assert not list(t.sessionpath.glob('ink-build-*'))
    # Queue a fresh, uncached version. A different model must never run as a fallback.
    with patch.object(cugan,'upscale',wraps=cugan.upscale) as infer,patch.object(t.v4,'stages',side_effect=AssertionError('wrong model')):
        call('collection',dict(req,reuseSR=False))
        wait(lambda:not t.print_queue.scheduled)
        assert infer.call_count==3
    latest=t.book(i);records=json.loads(latest['exports'])
    assert latest['status']=='已完成' and len(records)==2 and records[1]==f
    assert all(isinstance(t.output_asset(latest,rec),t.vault.Asset) for rec in records)
    # Reopening the finished edition must not require revealing a file in Finder.
    opened=call('read/'+uri,{'output':records[0]['name']})
    assert opened['pages']==3
    call('lock',{i:token});call('leaf/'+code+'/1?stored=1',expected=403)
    assert_encrypted();mail.assert_not_called()
print('Private Real-CUGAN 2x n3, reader, preview, exact cache, protected EPUB, timeout cleanup and lock passed')
