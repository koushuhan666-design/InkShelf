from fixture import *
from PIL import Image
from unittest.mock import patch
import json,zipfile
def make(name,seed):
    pages=[]
    for n in range(1,7):
        Image.new('RGB',(240,320),(seed,n*38,20)).save(base/f'Q{n}.jpg')
        item=dict(size=(240,320))
        if n%2:item['chapter']='第'+str((n+1)//2)+'话'
        pages.append(item)
    t.engine.publish(base,pages,'Q',name,True)
    return (base/(name+'.epub')).read_bytes()
def add(raw,starts=None,title='a.epub'):
    sample=lambda: (io.BytesIO(raw),title)
    info=call('import-scan',dict(books=sample()))['rows'][0]
    assert info['pages']==6 and info['starts']==[1,3,5],info
    q=dict(books=sample(),mode='sfw',loc='local',series='abc',chapterPlans=json.dumps([dict(starts=starts,digest=info['digest'])]))
    return call('import',q)
def wait(i):
    for _ in range(450):
        b=t.book(i)
        if b['status'] not in ('制作中','排队中'):return b
        time.sleep(.1)
    raise AssertionError('timeout')
def req(ch):
    d=dict(chapters=[dict(id=i,start=a,end=z) for i,a,z in ch])
    d['entries']=call('direct-options',d)['choices'][0]
    return d
def hashes(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return [hashlib.sha256(z.read(f)).digest() for f in t.reader.images(z)[0]]
raw=make('test',40);raw2=make('test2',100)
assert not add(raw,[1,3,8])['ids']
a=add(raw)['ids'][0]
b=add(raw2,[1,4],'b.epub')['ids'][0]
assert not list(t.sessionpath.glob('ink-scan-*'))
assert t.chapter_bounds(t.book(b))==[(1,3),(4,6)]
expected=[hashes(raw)[:2]+hashes(raw)[4:],hashes(raw2)[3:]]
seen=[]
def deliver(path,log,mail):
    seen.append(hashes(path.read_bytes()))
    return '发件服务器已接受邮件'
with patch.object(t.kindle_mail,'settings',return_value=dict(recipient='test@example.invalid',sender='from@example.invalid')),patch.object(t.kindle_mail,'deliver',side_effect=deliver) as smtp:
    call('direct-options',dict(chapters=[]),409)
    call('direct-options',dict(chapters=[dict(id=a,start=2,end=3)]),409)
    x=req([(a,1,2),(a,5,6),(b,4,6)])
    p=call('direct-info',x)
    assert p['partial'] and p['count']==2
    call('direct-send',dict(x,approved=p,chapters=x['chapters'][:1]),409)
    assert not smtp.called
    call('direct-send',dict(x,approved=p))
    r=wait(a);assert r['status']=='已完成',r['progress']
    assert seen==expected
    print('Scan, manual confirmation, ranges validation, two files with nonadjacent chapters, all image digests matched. No actual mail.')
    chapters=[dict(id=a,start=1,end=2,label='第一话'),dict(id=a,start=5,end=6,label='第三话')]
    call('collection',dict(chapters=chapters,edition='C',target='mail',mode='ltr',layout='auto',pair='off',trim=False,fill=True,quality=95,title='选章'))
    r=wait(a);assert r['status']=='已完成',r['progress']
    third=req([(a,5,6)])
    f=third['entries'][0]
    assert f['filename'] and f['ranges']==[[3,4]],f
    assert not req([(a,3,4)])['entries'][0]['filename']
    assert len(call('direct-options',third)['choices'])==2
    out=t.dest(r)/f['filename'];expected=hashes(out.read_bytes())[2:]
    again=dict(third,approved=call('direct-info',third))
    notice=call('direct-send',again)
    assert not notice['ok'] and len(notice['repeats'])==1 and smtp.call_count==2
    assert call('direct-send',dict(again,repeatProof=notice['proof']))['ok']
    assert wait(a)['status']=='已完成' and seen[-1]==expected
    out.unlink()
    assert not req([(a,5,6)])['entries'][0]['filename']
    print('Real production mapping, missing output fallback, source choice and exact chapter resend passed')

    # Combine a new chapter with one that was delivered previously.
    mixed=req([(a,3,4),(a,5,6)])
    job=dict(mixed,approved=call('direct-info',mixed))
    notice=call('direct-send',dict(job,repeatProof=notice['proof']))
    assert not notice['ok'] and [r['index'] for r in notice['repeats']]==[1]
    assert smtp.call_count==3 and not t.busy()['busy']
    make_job=dict(chapters=[dict(r,label='测试') for r in mixed['chapters']],edition='C',target='mail',mode='ltr',layout='auto',pair='off',trim=False,fill=True,quality=95,title='再次制作',send=True,recipient='test@example.invalid',sender='from@example.invalid')
    check=call('collection',make_job)
    assert check['repeats']==notice['repeats'] and not t.busy()['busy']
    assert call('collection',dict(make_job,repeatProof=check['proof']))['ok']
    result=wait(a)
    assert result['status']=='已完成' and smtp.call_count==4,result['progress']
    assert len(call('collection',make_job)['repeats'])==2
    assert not t.repeat_warning(job,'someone@example.invalid')
    assert len(t.repeat_warning(job,'TEST@example.invalid')['repeats'])==2
    assert all('example.invalid' not in str(r) for r in t.sql('select * from submissions'))
    with patch.object(t.kindle_mail,'settings',return_value=dict(recipient='second@example.invalid',sender='from@example.invalid')):
        smtp.side_effect=['发件服务器已接受邮件','失败']
        assert call('direct-send',dict(x,approved=call('direct-info',x)))['ok']
        assert wait(a)['status']=='发送未完成'
        assert [r['index'] for r in t.repeat_warning(x,'second@example.invalid')['repeats']]==[0,1]
    print('Duplicate guard across both send paths, partial overlap, recipient isolation, proof and failure passed')
