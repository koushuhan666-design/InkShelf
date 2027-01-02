"""Separate chapters, overlap, ordering, safe cancellation, encrypted restore and receipts."""
from fixture import *
import zipfile,json,threading
from unittest.mock import patch
from PIL import Image
import ink_jobs
data=io.BytesIO()
with zipfile.ZipFile(data,'w') as z:
    for n in range(8):
        im=Image.new('RGB',(180,230),(n*25,50,220));im.putpixel((20,30),(0,0,0))
        raw=io.BytesIO();im.save(raw,'PNG')
        z.writestr(f'{n//2+1:02d}/{n+1}.png',raw.getvalue())
def upload(mode):
    return call('import',dict(books=(io.BytesIO(data.getvalue()),'synthetic.zip'),mode=mode,loc='local'))['ids'][0]
i=upload('sfw')
def make(*numbers,**kw):
    chapters=[dict(id=i,start=2*n-1,end=2*n,label='Chapter '+str(n)) for n in numbers]
    d=dict(title='Trial',edition='C',mode='rtl',layout='auto',target='web',strategy='compress',quality=95,pair='off',chapters=chapters,queueUI=True)
    return dict(d,**kw)
def panel(**kw):return call('print-jobs',dict(mode='sfw',**kw))['jobs']
def idle():
    for _ in range(1200):
        if not t.print_queue.scheduled:return
        time.sleep(.08)
    raise AssertionError('worker stuck')
def wait_paused():
    for _ in range(200):
        if any(j.get('paused') for j in panel()):return
        time.sleep(.05)
    raise AssertionError('pause was not acknowledged')
def files():return json.loads(t.book(i)['exports'])
paused=threading.Event();started=threading.Event()
real=t.engine.render
def gate(*a,**k):
    started.set();assert paused.wait(25)
    return real(*a,**k)
with patch.object(t.engine,'render',side_effect=gate):
    call('collection',make(1));assert started.wait(15)
    call('collection',make(2));call('collection',make(3));call('collection',make(4))
    call('collection',make(2),409)
    assert call('collection',make(2,quality=85))['versionProof']
    a,b,c,d=panel()
    assert a['status']=='running' and b['status']=='waiting'
    assert call('print-jobs',dict(mode='nsfw'))['jobs']==[]
    assert a['meter']==dict(done=0,total=2)
    call('print-jobs',dict(mode='nsfw',action='pause',key=a['key']),409)
    panel(action='pause',key=a['key'])
    paused.set();wait_paused()
    assert panel()[0]['pausing'] and not files()
    assert next(x for x in call("books")["books"] if x["id"]==i)["progress"].startswith("已暂停")
    panel(action='move',key=d['key'],target=b['key'])
    assert [j['key'] for j in panel()]==[a['key'],d['key'],b['key'],c['key']]
    panel(action='down',key=d['key']);panel(action='up',key=d['key'])
    assert panel(action='hold',key=b['key'])[2]['held']
    panel(action='cancel',key=c['key'])
    assert call('collection',make(2,3))['overlap']==[0]
    panel(action='continue',key=a['key']);idle()
    assert len(files())==2 and panel()[2]['held']
    t.print_queue=ink_jobs.Queue(t);t.print_queue.restore()
    assert not t.print_queue.scheduled and panel()[2]['held']
    panel(action='release',key=b['key']);idle()
    print('Pause, resume, reorder, skip held tasks and restore passed')
assert [x['selection'][0][1] for x in files()]==[3,7,1],panel()
assert all(x['size']<=190000000 and x['master'] for x in files())
print('Same source, distinct pages, duplicate, overlap, reorder, cancel and shelf privacy passed')
ref={k:files()[0][k] for k in ('name','digest','selection')}
before=files()
started.clear();paused.clear()
with patch.object(t.engine,'render',side_effect=gate):
    call('collection',make(2,replace=ref));assert started.wait(12)
    panel(action='pause',key=panel()[-1]['key']);paused.set();wait_paused()
    panel(action='stop',key=panel()[-1]['key']);idle()
assert panel()[-1]['status']=='cancel' and before==files() and not list(t.sessionpath.glob('ink-build-*'))
with patch.object(t.print_queue,'kick'):
    call('collection',make(1,2))
    assert panel()[-1]['status']=='waiting'
t.print_queue=ink_jobs.Queue(t);t.print_queue.restore();idle()
assert len(files())==4 and len(files()[0]['selection'])==2
with patch.object(t.print_queue,'kick'):
    call('collection',make(3,4))
with patch.object(t,'ishere',return_value=False):
    t.print_queue.kick();idle();assert panel()[-1]['status']=='offline'
panel();idle();assert len(files())==5
print('Stop before replace, restore queue and offline/reconnect passed')
if os.environ.get('INK_CUGAN_TEST'):
    import shutil,cugan,sr_store
    shutil.copytree(os.environ['INK_CUGAN_TEST'],t.HOME/'realcugan')
    opts=make(3,model='cugan',edition='D',pair='all')
    p=dict(opts,start=5,end=6,page=1,previewToken=call('preview/open',{})['token'])
    src=t.folder(t.book(i))/t.book(i)['source']
    store=sr_store.Store(src)
    t.sr_page(store,5,'cugan',True)
    assert store.gray(5,'cugan').shape==(460,360) and store.gray(5,'anime') is None
    with patch.object(cugan,'upscale',wraps=cugan.upscale) as model:
        preview=call('preview/render/'+i,p)
        assert preview['through']==2 and 'Real-CUGAN' in preview['note'] and model.call_count==1
        call('collection',dict(opts,previewToken=p['previewToken']));idle()
        assert model.call_count==1 and files()[0]['pages']==1 and files()[0]['recipe']['options']['model']=='cugan'
    print('Real SE 2x n3, one side cached, preview, export and exact model matching passed')
with zipfile.ZipFile(data,'a') as z:z.comment=b'private copy'
secret=upload('nsfw')
token=call('unlock/'+secret,{})['token']
req=make(1,model='cugan',edition='A',tokens={secret:token});req['chapters'][0]['id']=secret
if os.environ.get('INK_CUGAN_TEST'):
    assert call('sr-plan',dict(method='cugan',chapters=req['chapters'],tokens=req['tokens']))['total']==2
else:call('collection',req,409)
with patch.object(t.print_queue,'kick'):
    call('collection',dict(req,edition='C',model='off'))
t.print_queue=ink_jobs.Queue(t);t.print_queue.restore()
assert not t.print_queue.scheduled and all(x['title']!='private' for x in panel())
assert token not in str(t.print_queue.jobs())
call('print-jobs',dict(mode='nsfw'));idle()
assert t.book(secret)['status']=='已完成'
print('Private restart waits, no stored session tokens, private model preflight verified')
import numpy as np
data=io.BytesIO()
rng=np.random.default_rng(7)
with zipfile.ZipFile(data,'w') as z:
    for n in range(8):
        raw=io.BytesIO()
        Image.fromarray(rng.integers(0,256,(230,180),dtype='uint8')).save(raw,'PNG')
        z.writestr(f'{n//2+1:02d}/{n+1}.png',raw.getvalue())
i=upload('sfw')
account=dict(address='target@example.invalid',sender='sender@example.invalid',limit=34)
mock=dict(recipient=account['address'],sender=account['sender'])
with patch.object(t,'recipient',return_value=account),patch.object(t.kindle_mail,'settings',return_value=mock),patch.object(t.kindle_mail,'deliver',side_effect=['发件服务器已接受邮件',OSError('unconfirmed')]) as delivery:
    with patch.dict(t.epub_limit.CAPS,mail=3000000):
        call('collection',make(1,2,3,4,target='mail',strategy='split',send=True,**mock));idle()
    j=panel()[-1]
    assert j['sent']==[1] and j['pending']==2 and j['status']=='confirm',j
    assert 'example.invalid' not in str(t.print_queue.jobs())
    t.print_queue.restore();idle()
    call('print-jobs',dict(mode='sfw',action='resume',key=j['key'],**account),409)
    assert delivery.call_count==2
    print('Accepted first part and uncertain second part protected from automatic resend')
