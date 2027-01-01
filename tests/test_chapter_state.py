from fixture import *
import json,zipfile,sr_store
from unittest.mock import patch
from PIL import Image
sample=io.BytesIO()
with zipfile.ZipFile(sample,'w') as z:
 for n in range(6):
    page=io.BytesIO()
    Image.new('RGB',(110,150),(50,n*20,140)).save(page,'PNG')
    z.writestr('Ch%d/%d.png'%(n//2+1,n),page.getvalue())
i=call('import',dict(books=(io.BytesIO(sample.getvalue()),'chapters.cbz'),mode='nsfw',loc='local'))['ids'][0]
uri=i+'?token='+call('unlock/'+i,{})['token']
get=lambda:next(x for x in call('books?mode=nsfw')['books'] if x['id']==i)
assert get()['sourceOK'] and not get()['sentRanges']
book=t.book(i);src=t.folder(book)/book['source'];old=src.read_bytes()
rows=[dict(id=i,start=a,end=a+1,label=str(a)) for a in (1,3,5)]
cache=sr_store.Store(src)
counts=lambda:call('chapter-sr',dict(mode='nsfw',chapters=rows))['counts']
assert counts()==[0,0,0]
cache.save(1,'anime',page.getvalue());cache.save(1,'fast',page.getvalue());cache.save(2,'anime',page.getvalue());cache.save(5,'anime',page.getvalue())
assert counts()==[2,0,1]
asset=cache.asset(2,'anime').file;data=asset.read_bytes();asset.write_bytes(data[:-1]+bytes([data[-1]^1]))
assert counts()==[1,0,1]
assert call('sr-plan',dict(chapters=rows[:1],tokens={i:uri.split('=')[1]},method='anime'))['hits']==1
asset.write_bytes(data)
payload=dict(hide=True,start=3,end=4,members=[i]);route='chapter-visibility/'
call(route+i,payload,403)
call(route+uri,dict(payload,end=6),409)
call(route+uri,payload)
assert get()['hiddenRanges']==[[3,4]] and src.read_bytes()==old
args=dict(chapters=rows,tokens={i:uri.split('=')[1]},edition='C',target='web',mode='ltr',layout='auto',pair='off',trim=False,fill=True,quality=95,title='collection')
call('collection',args,409)
call('direct-options',args,409)
call('sr-plan',dict(args,method='anime'),409)
assert call('collection',dict(args,chapters=rows[::2]))['ok']
for _ in range(300):
 if not t.busy()['busy']:break
 time.sleep(.1)
f=get()['exports'][0]
assert f['available'] and len(f['selection'])==2
call(route+uri,dict(payload,hide=False))
assert not get()['hiddenRanges']
out=t.output_asset(t.book(i),f)
remove=dict(name=f['name'],digest=f['digest'],members=f['members'],selection=f['selection'])
call('show-file/'+uri,dict(name=''),403)
call('remove-output/'+i,remove,403)
call('remove-output/'+uri,dict(remove,name=book['source']),400)
call('remove-output/'+uri,dict(remove,selection=[]),409)
data=out.file.read_bytes()
out.file.write_bytes(data[:-1]+bytes([data[-1]^1]))
assert not get()['exports'][0]['available']
call('remove-output/'+uri,remove,409)
out.file.write_bytes(data)
assert get()['exports'][0]['available']
t.save_submissions('one@example.invalid',rows[:1])
t.save_submissions('one@example.invalid',rows[2:],True)
with patch.object(t.kindle_mail,'settings',return_value=dict(recipient='one@example.invalid',sender='from@example.invalid')):
 assert [r[-1] for r in get()['sentRanges']]==[0,1]
assert not get()['sentRanges']
with patch.object(t.index,'save',side_effect=OSError()):
 call('remove-output/'+uri,remove,409)
assert out.is_file() and len(get()['exports'])==1
call('remove-output/'+uri,remove)
assert not out.is_file() and not get()['exports'] and counts()==[2,0,1] and src.read_bytes()==old
print('Private hide/restore, range validation, SR verification, partial send, tamper, rollback, master removal passed')

j=call('import',dict(books=(io.BytesIO((t.ROOT/'samples/isle/sample.cbz').read_bytes()),'test-folder.cbz'),loc='local',mode='sfw'))['ids'][0]
assert Path(call('show-file/'+j,dict(name=''))['path'])==t.folder(t.book(j))/'original.cbz'
call('show-file/'+j,dict(name='../other.epub'),409)
call('chapter-title/'+j,dict(start=1,end=4,title='new chapter'))
row=next(x for x in call('books')['books'] if x['id']==j)
assert row['info']['chapterLabels']['1']=='new chapter' and row['title']!='new chapter'
probe=dict(chapters=[dict(id=j,start=1,end=4)],probe=True)
assert call('direct-options',probe)['sourceReady']
path=t.folder(t.book(j))/'original.cbz'
data=path.read_bytes()
path.write_bytes(data[:-1]+bytes([data[-1]^1]))
assert not call('direct-options',probe)['sourceReady']
print('Reveal restricted to plain known assets, single-file title and mismatched source detection passed')
