"""Local, authenticated cache of processed pages. No book names or images in the clear."""
import os, uuid, hashlib, hmac, io, re, shutil, threading
from pathlib import Path
import vault

METHODS=('anime','fast','balanced','cugan')
TONES=('A','B','D','E','color')
def display(data,tone):
    # The encrypted 2x master remains neutral. Tone changes never invoke a model.
    if not data or tone=='color':return data
    if tone not in TONES:raise ValueError('超分画面无效')
    import cv2 as cv,numpy as np,v4,engine
    gray=cv.imdecode(np.frombuffer(data,np.uint8),cv.IMREAD_GRAYSCALE)
    if gray is None:raise ValueError('超分页损坏')
    page=gray if tone=='E' else v4.line_tones(gray)[2 if tone=='A' else 1]
    result,_=engine.finish_tone(page,tone)
    return cv.imencode('.png',result,[cv.IMWRITE_PNG_COMPRESSION,2])[1].tobytes()

lock=threading.RLock()
reserve=2_000_000_000
root=None

def init(home):
    global root
    root=home/'reading-sr'
    if root.is_symlink():raise OSError()
    root.mkdir(mode=0o700,exist_ok=True)
    for path in root.glob('*/.*.part'):
        if not path.parent.is_symlink() and re.fullmatch(r'\.[0-9a-f]{32}\.part',path.name):
            path.unlink(missing_ok=True)

def signature(src):
    p=src.file if isinstance(src,vault.Asset) else src
    if p.is_symlink():raise OSError()
    st=p.stat()
    # Keep source, export, revision and algorithm generations separate.
    msg=f'ink-reader-v1\0{p}\0{st.st_size}\0{st.st_mtime_ns}\0{st.st_ino}'.encode()
    return hmac.digest(vault.KEY,msg,'sha256').hex()

class Store:
    def __init__(self,src):
        self.src=src
        self.version=signature(src)
        self.dir=root/self.version
    def valid(self):
        return not root.is_symlink() and not self.dir.is_symlink() and self.version==signature(self.src)
    def asset(self,n,method):
        if method=='cugan':method='cugan-se2-n3-20220728-v1'
        return vault.Asset(self.dir,f'{n}-{method}.png')
    def available(self,n):
        if self.dir.is_symlink() or root.is_symlink():return []
        found=[]
        for method in METHODS:
            a=self.asset(n,method)
            try:
                if a.is_file():found.append((a.file.stat().st_mtime_ns,method))
            except OSError:pass
        return [m for _,m in sorted(found,reverse=True)]
    def read(self,n,method=None,prefer=False):
        if not self.dir.is_dir() or not self.valid():return
        with lock:
            for m in ([method] if method else self.available(n)):
                a=self.asset(n,m)
                if not a.is_file():continue
                try:
                    data=a.read_bytes()
                    if not data.startswith(b'\x89PNG\r\n\x1a\n'):continue
                    if prefer and len(self.available(n))>1:a.file.touch()
                    return data
                except Exception:continue
    def save(self,n,method,data):
        with lock:
            if not self.valid():raise OSError()
            if shutil.disk_usage(root).free<reserve+len(data):raise BufferError()
            self.dir.mkdir(mode=0o700,exist_ok=True)
            a=self.asset(n,method)
            if a.is_file():a.file.unlink()  # replacement after a failed authenticated read
            a.put(io.BytesIO(data))
    def tone(self,n,method):
        # Older caches have no preference. Use the current default for those.
        pref=vault.Asset(self.dir,f'{n}-{method}.tone')
        if pref.is_file():
            try:
                value=pref.read_bytes().decode('ascii')
                if value in TONES:return value
            except Exception:pass
    def remember(self,n,method,tone):
        with lock:
            if tone not in TONES or not self.valid() or not self.asset(n,method).is_file():raise OSError()
            if self.tone(n,method)==tone:return
            pref=vault.Asset(self.dir,f'{n}-{method}.tone')
            tmp=self.dir/('.'+uuid.uuid4().hex+'.part')
            try:
                vault.seal(io.BytesIO(tone.encode('ascii')),tmp,pref.ctx)
                os.replace(tmp,pref.file)
            finally:tmp.unlink(missing_ok=True)
    def for_reader(self,n,override,default):
        with lock:
            for method in self.available(n):
                data=self.read(n,method)
                if data:
                    tone=override or self.tone(n,method) or default
                    break
            else:return None
        return display(data,tone)
    def gray(self,n,method=None):
        import cv2 as cv,numpy as np
        try:
            data=self.read(n,method)
            if data:return cv.imdecode(np.frombuffer(data,np.uint8),cv.IMREAD_GRAYSCALE)
        except OSError:pass
        return None

def usage(clear=False):
    total=0
    with lock:
        if root.is_symlink():raise OSError()
        for folder in root.iterdir():
            if not re.fullmatch('[0-9a-f]{64}',folder.name) or folder.is_symlink() or not folder.is_dir():continue
            for p in folder.glob('*.ink'):
                if not re.fullmatch(r'[0-9a-f]{64}\.ink',p.name) or p.is_symlink() or not p.is_file():continue
                total+=p.stat().st_size
                if clear:p.unlink()
            if clear and not any(folder.iterdir()):folder.rmdir()
    return total
