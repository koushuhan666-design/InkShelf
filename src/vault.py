"""Authenticated, seekable book storage. Unencrypted keys enter through an inherited pipe."""
import os,io,hmac,hashlib,struct,sqlite3,threading,contextlib,uuid,zipfile,shutil,unicodedata
from pathlib import Path
from types import SimpleNamespace
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes
CHUNK=1024*1024
MAGIC=b'INKS3\0'
KEY=None
def setup(key):
    global KEY
    if len(key)!=32:raise RuntimeError('书库密钥不可用')
    KEY=key
def derive(salt,info):
    if KEY is None:raise RuntimeError('书库密钥不可用')
    return HKDF(algorithm=hashes.SHA256(),length=32,salt=salt,info=info).derive(KEY)
def nonce(k):return k.to_bytes(12,'big')
def norm(s):return unicodedata.normalize('NFC',s).encode()
def sync(f):f.flush();os.fsync(f.fileno())
def commit(tmp,target):
    if target.exists():raise FileExistsError()
    tmp.rename(target)
def seal(source,target,context):
    if target.exists() or target.is_symlink():raise FileExistsError()
    tmp=target.parent/('.'+uuid.uuid4().hex+'.part')
    hasher=hashlib.sha256()
    salt=os.urandom(32);cipher=AESGCM(derive(salt,b'InkShelf/file/'+context))
    total=0;index=1
    try:
        with tmp.open('xb') as f:
            f.write(MAGIC+salt)
            while True:
                chunk=source.read(CHUNK)
                if not chunk:break
                while len(chunk)<CHUNK:
                    more=source.read(CHUNK-len(chunk))
                    if not more:break
                    chunk+=more
                total+=len(chunk);hasher.update(chunk)
                f.write(cipher.encrypt(nonce(index),chunk,MAGIC));index+=1
            f.write(cipher.encrypt(nonce(0),struct.pack('>Q',total),MAGIC))
            sync(f)
        with Reader(tmp,context) as check:
            if hashlib.file_digest(check,'sha256').digest()!=hasher.digest():raise OSError('写入校验失败')
        commit(tmp,target)
        return hasher.hexdigest()
    finally:tmp.unlink(missing_ok=True)
class Reader(io.RawIOBase):
    def __init__(self,path,context):
        super().__init__()
        if path.is_symlink():raise OSError()
        self.f=path.open('rb');self.pos=0;self.last=-1
        try:
            if self.f.read(len(MAGIC))!=MAGIC:raise OSError('书库格式有误')
            self.cipher=AESGCM(derive(self.f.read(32),b'InkShelf/file/'+context))
            self.start=self.f.tell()
            end=self.f.seek(-24,2)
            self.size=struct.unpack('>Q',self.cipher.decrypt(nonce(0),self.f.read(24),MAGIC))[0]
            if end!=self.start+self.size+16*((self.size+CHUNK-1)//CHUNK):raise OSError('文件不完整')
        except BaseException:
            self.close();raise
    def close(self):
        if hasattr(self,'f'):self.f.close()
        super().close()
    def readable(self):return True
    def seekable(self):return True
    def tell(self):return self.pos
    def seek(self,offset,whence=0):
        pos=(0,self.pos,self.size)[whence]+offset
        if pos<0:raise OSError('invalid offset')
        self.pos=pos;return pos
    def readinto(self,b):
        dest=memoryview(b);n=0
        while n<len(dest) and self.pos<self.size:
            idx,off=divmod(self.pos,CHUNK)
            if self.last!=idx:
                self.f.seek(self.start+idx*(CHUNK+16))
                self.block=self.cipher.decrypt(nonce(idx+1),self.f.read(min(CHUNK,self.size-idx*CHUNK)+16),MAGIC)
                self.last=idx
            take=min(len(dest)-n,len(self.block)-off)
            dest[n:n+take]=self.block[off:off+take]
            n+=take;self.pos+=take
        return n
class Asset:
    def __init__(self,base,name):
        if not name or Path(name).name!=name or name in ('.','..'):raise OSError('文件名无效')
        self.name=name;self.suffix=Path(name).suffix;self.stem=Path(name).stem
        self.ctx=norm(base.name+'/'+name)
        self.file=base/(hmac.digest(KEY,b'file-id/'+self.ctx,'sha256').hex()+'.ink')
    def __hash__(self):return hash(self.file)
    def __eq__(self,other):return isinstance(other,Asset) and self.file==other.file
    def put(self,stream):return seal(stream,self.file,self.ctx)
    def read_bytes(self):
        with self.open() as s:return s.read()
    def write_bytes(self,data):self.put(io.BytesIO(data))
    def open(self,mode='rb'):
        if mode!='rb':raise OSError()
        return Reader(self.file,self.ctx)
    def is_file(self):return not self.file.is_symlink() and self.file.is_file()
    def is_symlink(self):return self.file.is_symlink()
    def stat(self):
        with self.open() as f:return SimpleNamespace(st_size=f.size,st_mtime_ns=self.file.stat().st_mtime_ns)
class Locker:
    def __init__(self,base):self.base=base
    def __truediv__(self,name):return Asset(self.base,name)
    def mkdir(self,**kw):self.base.mkdir(**kw)
def sealed(p):return (p/'.sealed').is_file()
def mark(p):
    if not sealed(p):(p/'.sealed').write_bytes(MAGIC)
def protect_file(p,name,expected=None):
    """Resume a copy interrupted after sealing but before removing the original."""
    item=Asset(p,name)
    f=p/name
    if f.is_symlink() or item.is_symlink():raise OSError('文件链接无效')
    if f.is_file():
        with f.open('rb') as original:
            if item.is_file():
                with item.open() as enc:
                    digest=hashlib.file_digest(enc,'sha256').hexdigest()
                if digest!=hashlib.file_digest(original,'sha256').hexdigest():raise OSError('文件冲突')
            else:
                if expected and hashlib.file_digest(original,'sha256').hexdigest()!=expected:
                    raise OSError('文件内容已改变')
                original.seek(0)
                digest=item.put(original)
            if expected and digest!=expected:raise OSError('文件内容已改变')
        f.unlink()
    elif expected:
        with item.open() as enc:
            if hashlib.file_digest(enc,'sha256').hexdigest()!=expected:raise OSError('文件不完整')
    elif not item.is_file():raise OSError('缺少文件')

def migrate(p,assets):
    if p.is_symlink() or not p.is_dir():raise OSError('目录离线')
    for name,digest in assets.items():
        protect_file(p,name,digest)
    mark(p)

def copyin(src,dst):
    if isinstance(dst,Asset):
        with src.open('rb') as f:return dst.put(f)
    with src.open('rb') as fr,dst.open('xb') as fw:shutil.copyfileobj(fr,fw)
    if dst.stat().st_size!=src.stat().st_size:raise OSError('写入失败')
    with src.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
@contextlib.contextmanager
def archive(src):
    with src.open('rb') as f,zipfile.ZipFile(f) as z:yield z
def pdf(fitz,src):
    return fitz.open(stream=src.read_bytes(),filetype=src.suffix[1:]) if isinstance(src,Asset) else fitz.open(src)

class Index:
    def __init__(self,home):
        self.lock=threading.RLock()
        self.path=home/'catalog.ink'
        self.db=sqlite3.connect(':memory:',check_same_thread=False)
        self.db.row_factory=sqlite3.Row
        self.key=AESGCM(derive(None,b'InkShelf/index-v1'))
        if self.path.exists():
            self.db.deserialize(self.decode(self.path.read_bytes()))
        if self.db.execute('pragma integrity_check').fetchone()[0]!='ok':raise OSError('索引损坏')
        self.db.execute('pragma temp_store=MEMORY')
        self.db.execute('pragma secure_delete=on')
    def decode(self,raw):return self.key.decrypt(raw[:12],raw[12:],MAGIC)
    def save(self):
        data=self.db.serialize();iv=os.urandom(12)
        tmp=self.path.with_suffix('.new')
        if tmp.is_symlink():raise OSError()
        with tmp.open('wb') as f:
            f.write(iv+self.key.encrypt(iv,data,MAGIC));sync(f)
        if self.decode(tmp.read_bytes())!=data:raise OSError('写入校验失败')
        os.replace(tmp,self.path)
    @contextlib.contextmanager
    def connect(self):
        with self.lock:
            before=self.db.total_changes
            schema=self.db.execute('pragma schema_version').fetchone()[0]
            nested=self.db.in_transaction
            try:
                yield self.db
                if not nested:
                    self.db.commit()
                    if before!=self.db.total_changes or schema!=self.db.execute('pragma schema_version').fetchone()[0]:
                        try:self.save()
                        except BaseException:
                            if self.path.exists():self.db.deserialize(self.decode(self.path.read_bytes()))
                            raise
            except BaseException:
                if not nested:self.db.rollback()
                raise
