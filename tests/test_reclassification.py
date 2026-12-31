"""Mixed-shelf compilations, interruption, missing members, and stale reader sessions."""
from fixture import *
from unittest.mock import patch
import json
def sample(code,name):
    return call('import',dict(books=(io.BytesIO((t.ROOT/'samples'/code/'sample.cbz').read_bytes()),name+'.cbz'),series='test',mode='sfw',loc=t.active()['id']))['ids'][0]
def edit(i,name,mode='nsfw',expect=200):
    return call('edit/'+i,dict(mode=mode,title=name,series='test'),expect)
def members(i):
    return dict(id=i,label=i,start=1,end=4)
def public(i):
    return next(x for x in call('books')['books'] if x['id']==i)
disk=base/'disk'
disk.mkdir()
call('location',dict(path=str(disk)))
mount=t.active()
a=sample('lake','A')
libA=Path(mount['path'])
call('location',{'id':'local'})
b=sample('peak','B')
lib=Path(t.active()['path'])
call('collection',dict(chapters=[members(a),members(b)],edition='C',target='web',mode='ltr',layout='auto',pair='off',trim=False,fill=True,quality=95,title='test'))
for _ in range(240):
    if t.book(a)['status'] not in ('排队中','制作中'):break
    time.sleep(.15)
assert t.book(a)['status']=='已完成'
name=json.loads(t.book(a)['exports'])[0]['name']
path=libA/a/name
assert path.is_file()
expected=hashlib.sha256(path.read_bytes()).hexdigest()
t.archives.accepted(a,Path(name).stem,'example')
assert public(a)['archives']
offline=base/'offline'
disk.rename(offline)
edit(b,'B',expect=409)
assert t.book(b)['private']==0 and (lib/b/'original.cbz').is_file()
offline.rename(disk)
edit(b,'B')
assert not path.exists() and (libA/a/'original.cbz').is_file()
assert not public(a)['exports'] and not public(a)['archives']
call('read/'+a,dict(output=name),404)
edit(b,'B','sfw')
assert public(a)['exports'][0]['sealed']
call('output/'+a+'/0',expected=409)
assert call('read/'+a,dict(output=name))['pages']==8
assert hashlib.sha256(t.vault.Asset(libA/a,name).read_bytes()).hexdigest()==expected
edit(b,'B')
key=call('unlock/'+b,{})['token']
session=call('read/'+b+'?token='+key,{})['id']
call('lock',{b:key})
call('unlock/'+b,{})
call('leaf/'+session+'/1',expected=403)
call('position/'+session,dict(page=2,settings={},closed=True,stamp=10))
assert t.first('select page from positions where key=?',b)['page']==2
call('forget/'+b,{})
assert not public(a)['exports'] and not public(a)['archives']
print('Cross-disk compilation, offline protection, visibility, session and progress passed')
c=sample('isle','C')
# Simulate an old incomplete migration with a marker, then a second interrupted copy.
t.vault.mark(lib/c)
original=t.vault.Asset.put
def interrupted(item,src):
    if item.name=='blur.jpg':raise OSError('offline')
    return original(item,src)
with patch.object(t.vault.Asset,'put',interrupted):
    edit(c,'C',expect=409)
assert not t.book(c)['private']
edit(c,'C')
assert t.book(c)['private']
assert all(p.name=='.sealed' or p.suffix=='.ink' for p in (lib/c).iterdir())
assert t.reader.info(t.folder(t.book(c))/'original.cbz')[0]==4
d=sample('stars','D')
edit(d,' ',expect=409)
assert not t.vault.sealed(lib/d) and not public(d)['sealed']
assert (lib/d/'original.cbz').is_file()
print('Retry after partial copy, old marker, invalid edit passed')
