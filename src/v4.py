"""OpenComic Descreen V4 Preview, official Upscayl inference and local cache."""
import desktop,hashlib,subprocess,tempfile,threading
policy=threading.local()
from pathlib import Path
from functools import lru_cache
import numpy as np
import cv2 as cv
base=Path(__file__).resolve().parent
tools=base/'opencomic'
cache=base/'data'/'cache-v4'
@lru_cache(maxsize=2)
def model(t):
    if t not in ('balanced','fast'):raise ValueError('未知的去纹模型')
    name='opencomic-ai-descreen-hard-'+t+'-v4-preview'
    digest=hashlib.sha256()
    for ext in ('.param','.bin'):
        digest.update((tools/'models'/(name+ext)).read_bytes())
    return name,digest.digest()
def run(a,t,log,keep=False):
    name,digest=model(t)
    if keep:digest+=b"keep3-official-1.6.5"
    folder=getattr(policy,'directory',None) or cache
    folder.mkdir(exist_ok=True,mode=0o700)
    key=hashlib.sha256(digest+str(a.shape).encode()+a.tobytes()).hexdigest()
    path=folder/(key+'.png')
    if path.exists():
        v=desktop.load_gray(path)
        if v is not None and v.shape==a.shape:
            log('V4 '+t+' · 复用去网纹缓存');return v
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        src=Path(tmp)/'input.png';dest=Path(tmp)/'out.png'
        desktop.save_png(src,a)
        if keep and not desktop.WINDOWS:
            r=desktop.command(['/opt/homebrew/bin/node',str(tools/'run.mjs'),str(src),str(dest),t],
                              capture_output=True,text=True,timeout=600)
            if r.returncode or not dest.exists():raise RuntimeError('OpenComic V4 处理失败')
        else:
            desktop.upscayl(tools,tools/'models',name,1,1024,src,dest,600)
        v=desktop.load_gray(dest)
        if v is None or v.shape!=a.shape:raise ValueError('V4 输出尺寸异常')
        dest.replace(path)
        log('OpenComic V4 Preview · '+t+' · 去纹完成')
        return v

def suppress_screen(a):
    """Smooth low-contrast periodic tints by range-separated normalized convolution."""
    h,w=a.shape
    scale=np.clip(min(h,w)/706,.85,2.5)
    f=a.astype(np.float32)
    # Re-estimate the local tone twice, preserving distinct ink and paper modes.
    y=f.copy()
    for sigma,band in ((4.4*scale,19),(6.0*scale,15)):
        out=np.zeros_like(f);total=np.zeros_like(f)
        for center in range(0,266,10):
            gate=np.maximum(0,1-np.abs(y-center)/10)
            if not gate.any():continue
            delta=(y-center)/band
            weight=np.exp(-.5*delta**4)
            def blur(x):return cv.GaussianBlur(x,(0,0),sigma)
            estimate=blur(y*weight)/np.maximum(blur(weight),1e-6)
            out+=gate*estimate
            total+=gate
        y=out/np.maximum(total,1e-6)
    # Retain antialiased transitions, especially at lettering and highlights.
    k=cv.getStructuringElement(cv.MORPH_ELLIPSE,(3,3))
    lo=cv.erode(y,k); hi=cv.dilate(y,k)
    edge=np.clip((hi-lo-36)/54,0,1)
    middle=np.clip(np.minimum(f-lo,hi-f)/15,0,1)
    y+=edge*(.24+.76*middle)*(f-y)
    return np.clip(np.rint(y),0,255).astype(np.uint8)

def prepare_scan(a,style,log,model_name=None):
    try:
        filtered=run(a,model_name or ('fast' if style=='periodic' else 'balanced'),log,keep=style=='natural')
    except (RuntimeError, OSError, subprocess.TimeoutExpired, ValueError):
        if not desktop.WINDOWS:raise
        import refine
        log('OpenComic 不可用，已改用 CPU 去网纹')
        filtered=refine.descreen(a)
    if style=='periodic':
        import periodic
        stats={}
        corrected,filtered=periodic.suppress(a,filtered,stats)
        filtered=line_tone(corrected,filtered)
        log(f"V4 Fast · 检出 {stats['regions']} 个交叉网纹窗口 · 已保护褶线")
    if style=='lines':filtered=line_tone(a,filtered)
    if style=='strong':filtered=suppress_screen(filtered)
    return filtered

def stages(a,style,w,h,log,neutral=False):
    import anime4k,refine
    filtered=prepare_scan(a,style,log)
    if filtered.size>3200000:
        s=(3200000/filtered.size)**.5
        filtered=cv.resize(filtered,None,fx=s,fy=s,interpolation=cv.INTER_AREA)
    up=anime4k.run(filtered)
    if neutral:return line_master(up,filtered)
    if style in ('lines','periodic'):return line_variants(up,filtered)
    if style=='strong':
        return up,refine.ink(up),cv.LUT(refine.ink(up),np.rint(255*(np.arange(256)/255)**1.15).astype('uint8'))
    # Reduce the CNN residual gently. No additional sharpening or flat-field pass.
    soft=cv.addWeighted(up,.76,cv.resize(filtered,None,fx=2,fy=2,interpolation=cv.INTER_CUBIC),.24,0)
    def tone(g):return cv.LUT(soft,np.rint(255*(np.arange(256)/255)**g).astype('uint8'))
    return soft,tone(1.12),tone(1.26)

def line_tone(src,filtered):
    """Separate coherent dark ridges from fine halftone fluctuations."""
    s=np.clip(min(src.shape)/706.,.8,2.)
    a=filtered.astype(np.float32)
    # Use a bank of narrow oriented filters. Both flanks must be lighter
    # for a response, so a single paper edge can't masquerade as a crease.
    f=cv.addWeighted(a,.68,src.astype(np.float32),.32,0)
    dark=np.clip(f,0,110)
    ridge=np.zeros_like(f)
    n=int(np.ceil(7*s))
    y,x=np.mgrid[-n:n+1,-n:n+1].astype('f')/s
    for angle in np.arange(16)*np.pi/16:
        u=x*np.cos(angle)+y*np.sin(angle)
        v=y*np.cos(angle)-x*np.sin(angle)
        def kernel(off):
            z=np.exp(-.5*((u/3.25)**2+((v-off)/.64)**2))
            return z/z.sum()
        c=kernel(0)
        left=cv.filter2D(dark,-1,kernel(-2.8)-c)
        right=cv.filter2D(dark,-1,kernel(2.8)-c)
        np.maximum(ridge,np.minimum(left,right),out=ridge)
    # Use the original scan for coherent line centres. No blanket sharpening.
    keep=np.clip((ridge-7)/10,0,1)*np.clip((112-f)/36,0,1)
    keep=cv.GaussianBlur(keep,(0,0),.47*s)
    base=cv.bilateralFilter(a,0,16,3.8*s)
    smoothed=cv.bilateralFilter(base,0,12,3*s)
    # Only suppress low contrast variations; retain fine texture and transitions.
    blend=.91*np.exp(-((a-smoothed)/26)**4)
    flat=a+blend*(smoothed-a)+.27*(a-cv.GaussianBlur(a,(0,0),.7*s))*blend
    line=np.minimum(f,a)-np.minimum(16,np.maximum(0,ridge-3)*.95)
    clean=flat+keep*(line-flat)
    return np.clip(np.rint(clean),0,255).astype(np.uint8)

def line_master(up,filtered):
    # Lift ink-adjacent dark greys on e-paper, keep solid ink black.
    soft=cv.addWeighted(up,.69,cv.resize(filtered,None,fx=2,fy=2,interpolation=cv.INTER_CUBIC),.31,0)
    return soft

def line_variants(up,filtered):
    return line_tones(line_master(up,filtered))

def line_tones(soft):
    def tone(values):
        lut=np.interp(np.arange(256),[0,12,30,60,85,128,192,235,255],values)
        return cv.LUT(soft,np.rint(lut).astype('uint8'))
    return (tone([0,10,35,82,106,143,201,236,255]),
            tone([0,7,30,75,96,130,190,234,255]),
            tone([0,4,24,65,85,117,181,232,255]))
