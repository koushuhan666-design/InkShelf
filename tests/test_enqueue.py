from fixture import *
import json,zipfile
from unittest.mock import patch
import vault
from cryptography.exceptions import InvalidTag
mount=base/'TestDisk';mount.mkdir()
call('location',{'path':str(mount)})
root=t.active();lib=Path(root['path'])
sample=(t.ROOT/'samples/isle/sample.cbz').read_bytes()
def upload(file,title,mode='nsfw'):
 d=call('import',dict(books=(io.BytesIO(file),title),mode=mode,loc=root['id']))
 assert d['ids'],d
 return d['ids'][0]
i=upload(sample,'private.zip')
assert not (t.HOME/'catalog.sqlite').exists()
assert b'private.zip' not in (t.HOME/'catalog.ink').read_bytes()
assert not list(lib.rglob('*.zip'))
src=t.folder(t.book(i))/'original.zip'
assert src.read_bytes()==sample
assert call('cover/'+i)[:2]==b'\xff\xd8'
k=call('unlock/'+i,{})['token']
uri='?token='+k
r=call('read/'+i+uri,{})
assert call('leaf/'+r['id']+'/1')[:2]==b'\xff\xd8'
args=dict(autoArchive=True,archiveName='测试作品',chapters=[dict(id=i,label='选集',start=1,end=4)],tokens={i:k},edition='C',target='mail',mode='ltr',layout='auto',pair='off',trim=False,fill=True,quality=95,title='书名',send=True,recipient='test@example.invalid')
def wait():
 for _ in range(240):
  if t.book(i)['status'] not in ('制作中','排队中'):break
  time.sleep(.2)
 b=t.book(i);print('job',b['status'],b['progress']);assert b['status']=='已完成';return json.loads(b['exports'])[0]
with patch.object(t.kindle_mail,'settings',return_value={'recipient':args['recipient']}),patch.object(t.kindle_mail,'deliver') as deliver:
 def sent(p,*_):
  assert not p.is_relative_to(mount) and zipfile.is_zipfile(p)
  return '发件服务器已接受邮件'
 deliver.side_effect=sent
 call('collection',args,409);deliver.assert_not_called()
 args.pop('autoArchive');args.pop('archiveName')
 call('collection',args);f=wait()
 assert deliver.call_count==1
 assert not hasattr(t,'archives')
 assert call('read/'+i+uri,{'output':f['name']})['pages']==4
 assert not list(mount.rglob('*.epub'))
 assert not list(mount.rglob('*.jpg'))
 call('output/'+i+'/0'+uri,expected=409)
 assert all(x.suffix=='.ink' or x.name in ('.inkshelf-id','.sealed') for x in lib.rglob('*') if x.is_file())
call('build/'+i+uri,dict(edition='C',mode='rtl',pair='off',layout='auto',quality=95,target='web',trim=True,fill=True));wait()
assert not list(mount.rglob('*.epub'))
print('Private ZIP and EPUB in app, mock delivery, both production paths passed')
b=base/'sample.ink';source=os.urandom(vault.CHUNK*2+51);vault.seal(io.BytesIO(source),b,b'test')
with vault.Reader(b,b'test') as r:
 r.seek(vault.CHUNK-1);assert r.read(6)==source[vault.CHUNK-1:vault.CHUNK+5]
with b.open('r+b') as f:
 f.seek(63);d=f.read(1);f.seek(63);f.write(bytes([d[0]^1]))
try:
 with vault.Reader(b,b'test') as r:r.read()
except InvalidTag:pass
else:raise AssertionError
assert vault.Index(t.HOME).db.execute('select title from books where id=?',(i,)).fetchone()[0]=='private'
secret=vault.KEY
vault.setup(os.urandom(32))
try:vault.Index(t.HOME)
except InvalidTag:pass
else:raise AssertionError
vault.setup(secret)
print('Seek, tamper, reopen, wrong key passed')
