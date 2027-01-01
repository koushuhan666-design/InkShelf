from fixture import *
import vault
def ids():
    return {r['id'] for r in call('books')['books']}
def trash(code,members,status=200):
    return call('remove-work/'+code,dict(members=members),status)
def restore(row,mode='sfw',status=200,merge=False):
    return call('restore-work',dict(mode=mode,batch=row['batch'],merge=merge),status)
def undo():
    row=call('books')['removed'][0]
    assert restore(row)['ok']
old=ids()
args=dict(start=1,end=4,hide=True,members=['stars'])
call('chapter-title/stars',dict(start=1,end=4,title='月夜'))
call('chapter-visibility/stars',args)
assert next(x for x in call('books')['books'] if x['id']=='stars')['hiddenRanges']==[[1,4]]
call('chapter-visibility/stars',dict(args,hide=False))
trash('lake',['lake'],409)
trash('lake',['lake','peak','stars'],409)
s=call('read/lake',{})['id']
trash('lake',['lake','peak'])
assert old-ids()=={'lake','peak'}
assert call('books')['removed'][0]['count']==2
assert not call('books?mode=nsfw')['removed']
call('read/lake',{},404)
call('leaf/'+s+'/1',expected=404)
call('prefs',dict(demos=False))
assert not call('books')['removed']
call('prefs',dict(demos=True));undo()
assert ids()==old and (t.ROOT/'samples/lake/sample.cbz').exists()
def import_book(code,private=False):
    return call('import',dict(books=(io.BytesIO((t.ROOT/'samples'/code/'sample.cbz').read_bytes()),code+'.cbz'),series='同名',loc='local',mode='nsfw' if private else 'sfw'))['ids'][0]
a=import_book('stars');b=import_book('peak');p=import_book('lake',True)
paths=[t.folder(t.book(i))/t.book(i)['source'] for i in [a,b,p]]
t.job_state([a],'排队中','pending')
trash(a,[a,b],409)
t.job_state([a],'已完成','')
trash(a,[a,b])
assert not ids()&{a,b} and all(x.is_file() for x in paths)
assert not call('books?mode=nsfw')['removed']
trash(p,[p],403)
grant=call('unlock/'+p,{})['token']
trash(p+'?token='+grant,[p])
sec=call('books?mode=nsfw')['removed'][0]
restore(sec,'sfw',404)
assert restore(sec,'nsfw')['ok']
call('read/'+p+'?token='+grant,{},403)
c=import_book('isle')
row=call('books')['removed'][0]
assert restore(row)['merge'] and not ids()&{a,b}
assert restore(row,merge=True)['ok'] and ids()>={a,b,c}
assert not call('books')['removed']
print('Demo and private works, stale selection, busy jobs, history invalidation, same-name merge and reversible removal passed')
