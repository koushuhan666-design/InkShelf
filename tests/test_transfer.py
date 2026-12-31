from fixture import *
import transfer, vault
from cryptography.exceptions import InvalidTag

def blocked(func):
    try:func()
    except (ValueError, InvalidTag, OSError):return
    raise AssertionError('expected import to stop')

source=t.HOME/'本机书库'
book='a'*32
folder=source/book
folder.mkdir()
vault.mark(folder)
sample=(t.ROOT/'samples/peak/sample.cbz').read_bytes()
asset=vault.Asset(folder,'original.cbz')
digest=asset.put(io.BytesIO(sample))
t.sql('insert into books values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',book,'离线测试','',1,'local','original.cbz',4,len(sample),0,'待制作','','[]',1,digest)
data=(t.HOME/'catalog.ink').read_bytes()
key=vault.KEY
password='合成测试 '+os.urandom(16).hex()
bundle=transfer.wrap(key,data,password)
assert key not in bundle and data not in bundle
blocked(lambda:transfer.unwrap(bundle,'wrong'))
blocked(lambda:transfer.unwrap(bundle[:-1]+bytes([bundle[-1]^1]),password))
assert transfer.unwrap(bundle,password)==(key,data)
target=base/'迁入'
target.mkdir()
new=base/'移动书库'
import shutil
shutil.copytree(source,new)
other=base/'别的书库'
other.mkdir()
(other/'.inkshelf-id').write_text('unrelated')
saved=[]
def restore(k=key,p=new):
    transfer.restore(target,k,data,lambda row:p,saved.append)
blocked(lambda:restore(os.urandom(32)))
blocked(lambda:restore(p=other))
copied=vault.Asset(new/book,'original.cbz').file
raw=copied.read_bytes()
copied.write_bytes(raw[:-8])
blocked(restore)
assert not saved and not (target/'catalog.ink').exists()
copied.write_bytes(raw)
restore()
assert saved==[key]
blocked(restore)
db=vault.Index(target)
assert db.db.execute('select path from locations').fetchone()[0]==str(new.resolve())
assert vault.Asset(new/book,'original.cbz').read_bytes()==sample
assert (t.HOME/'catalog.ink').read_bytes()==data
db.db.close()
print('PASS: transfer, key & passphrase failures, wrong disk, damaged source, no overwrite')
