"""Optional local Real-CUGAN SE noise 3, scale 2. Upstream release 20220728."""
from pathlib import Path
import os, hashlib, tempfile, subprocess, threading
import cv2 as cv
import numpy as np
import sys
guard=threading.Lock()
class ModelError(Exception):pass

def scratch(home):
    """The optional CLI may only see our local application scratch, never a library path."""
    root=Path(home)/'.scratch'
    try:
        if root.is_symlink() or not root.is_dir() or Path(home).is_symlink():
            raise OSError()
        if os.name=='nt':
            import ctypes
            if root.is_junction() or Path(home).is_junction():
                raise OSError()
            drive=root.resolve(strict=True).anchor
            if not drive or ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(drive))!=3:
                raise OSError()
        else:
            st=root.stat()
            if st.st_uid!=os.geteuid() or st.st_mode&0o077:raise OSError()
            if sys.platform=='darwin' and st.st_dev!=os.stat('/private/var').st_dev:
                raise OSError()
        return root.resolve(strict=True)
    except (OSError,RuntimeError):
        raise ModelError('本机临时目录不可用。请检查应用数据目录和访问权限。')

def check(home):
    scratch(home)
    win=os.name=='nt'
    directory=Path(home)/'realcugan'
    exe=directory/('realcugan-ncnn-vulkan.exe' if win else 'realcugan-ncnn-vulkan')
    model=directory/'models-se/up2x-denoise3x'
    files={
        exe:'af5a36b124c993c77d0e69e42f640cdc108060874ed060d34ceef66d52c77a9d' if win else 'a59aa9acd89115e33d7d71d7e413b405237833f331bdc87d4e20099af0e5e819',
        model.with_suffix('.bin'):'610ebae63f388fe6f39615cc5f4eaeb038d5aa6ba8b299ba3b989f7f7a1a280a',
        model.with_suffix('.param'):'91efac7489bf249f092faa3764e3a3d1d31ef290051e39f2afd2138c98ccce30' if win else '4b3b5c5710ad1d00503c8243417aa75f13fe497723e8b4952e8b1abfc08f9b84'}
    try:
        for f,h in files.items():
            if directory.is_symlink() or f.parent.is_symlink() or f.is_symlink() or not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest()!=h:raise OSError()
    except OSError:raise ModelError('请安装指定的 Real-CUGAN 20220728 和 SE 模型，或切回 Anime4K。')
    return exe

def upscale(src,n):
    import sr_store,reader
    home=sr_store.root.parent
    exe=check(home)
    im=reader.render(src,n)
    if im.width*im.height>4500000 or max(im.size)>6500:
        factor=min((4500000/(im.width*im.height))**.5,6500/max(im.size))
        im.thumbnail(tuple(max(1,round(d*factor)) for d in im.size))
    with guard,tempfile.TemporaryDirectory(prefix='ink-se-',dir=scratch(home)) as tmp:
        path=Path(tmp)
        # Neither the file names nor the command line include any book metadata.
        image=im.convert('RGB')
        image.info.clear()
        with (path/'input.png').open('xb') as f:image.save(f,format='PNG')
        if os.name!='nt':(path/'input.png').chmod(0o600)
        args=[str(exe),'-i','input.png','-o','output.png','-m',str(exe.parent/'models-se'),'-s','2','-n','3','-t','256','-j','1:1:1']
        try:
            subprocess.run(args,cwd=tmp,check=True,timeout=180,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                           creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            (path/'input.png').unlink()
            output=path/'output.png'
            if output.is_symlink() or not output.is_file():raise OSError()
            raw=output.read_bytes()
            output.unlink()
            a=cv.imdecode(np.frombuffer(raw,np.uint8),cv.IMREAD_COLOR)
            if a is None or a.shape[:2]!=(im.height*2,im.width*2):raise OSError()
            return raw
        except (OSError,subprocess.SubprocessError):
            raise ModelError('Real-CUGAN 运行失败，请检查显存和模型，或切回 Anime4K。')
