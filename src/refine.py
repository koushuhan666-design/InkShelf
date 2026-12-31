"""Native-size manga resampling, edge-aware descreening, then ink reinforcement."""
import cv2 as cv
import numpy as np

def upscale(a,w,h):
    y,x=a.shape
    # Keep all edges. Oversample low resolution scans before removing their raster.
    scale=min(2.5,max(1.,h/y,w/x))
    if scale<=1:
        if x*y>5000000:
            factor=(5000000/(x*y))**.5
            return cv.resize(a,None,fx=factor,fy=factor,interpolation=cv.INTER_AREA)
        return a
    return cv.resize(a,None,fx=scale,fy=scale,interpolation=cv.INTER_CUBIC)

def descreen(up):
    # An edge-preserving guide suppresses repeating tints without averaging ink
    # across light regions. Restore narrow coherent strokes using local gradients.
    a=up.astype(np.float32)
    guide=cv.medianBlur(up,5)
    base=cv.bilateralFilter(guide,19,32,6).astype(np.float32)
    base=cv.bilateralFilter(base,15,22,5)
    gx=cv.Sobel(a,cv.CV_32F,1,0,scale=.125)
    gy=cv.Sobel(a,cv.CV_32F,0,1,scale=.125)
    def mean(x):return cv.boxFilter(x,-1,(9,9))
    xx,xy,yy=mean(gx*gx),mean(gx*gy),mean(gy*gy)
    coherence=np.sqrt((xx-yy)**2+4*xy*xy)/(xx+yy+2)
    # Only restore contrast at coherent ridges and sharp edges.
    edge=np.clip((coherence-.40)*2.2,0,1)*np.clip((xx+yy)/95,0,1)
    strong=np.clip((np.abs(a-base)-35)/36,0,1)
    mask=np.maximum(strong,edge)
    mask=cv.max(mask,cv.GaussianBlur(mask,(5,5),1.1))
    out=base+(a-base)*mask
    return np.rint(out).astype(np.uint8)

def ink(clean):
    a=clean.astype(np.float32)
    # Increase edge coverage on the light side of a stroke, avoiding white halos.
    near=cv.erode(clean,cv.getStructuringElement(cv.MORPH_ELLIPSE,(3,3))).astype(np.float32)
    pen=np.maximum(cv.GaussianBlur(a,(0,0),1.5)-a,0)
    a=np.clip(a-.32*(a-near)-.52*pen,0,255)
    x=a/255
    result=.14*x+.86*x**1.39
    return np.rint(result*255).astype(np.uint8)

def canvas(a,w,h,fill=False):
    y,x=a.shape
    scale=min(w/x,h/y)
    limit=1.10 if fill else 1.025
    u,v=min(w,round(x*scale*limit)),min(h,round(y*scale*limit))
    b=np.full((h,w),255,np.uint8)
    left,top=(w-u)//2,(h-v)//2
    b[top:top+v,left:left+u]=cv.resize(a,(u,v),interpolation=cv.INTER_AREA if scale<1 else cv.INTER_CUBIC)
    return b

def stages(a,w,h):
    up=upscale(a,w,h)
    clean=descreen(up)
    return up,clean,ink(clean)

def smooth_contours(a):
    """Average along local stroke tangents instead of boosting the raw edge mask."""
    f=a.astype(np.float32)
    sm=cv.GaussianBlur(f,(0,0),1.1)
    gx=cv.Sobel(sm,cv.CV_32F,1,0,scale=.125)
    gy=cv.Sobel(sm,cv.CV_32F,0,1,scale=.125)
    def blur(a):return cv.GaussianBlur(a,(0,0),2.1)
    xx,xy,yy=blur(gx*gx),blur(gx*gy),blur(gy*gy)
    coh=np.hypot(xx-yy,2*xy)/(xx+yy+1)
    angle=.5*cv.phase(xx-yy,2*xy)
    tx,ty=-np.sin(angle),np.cos(angle)
    y,x=np.indices(a.shape,dtype=np.float32)
    out=f.copy()
    den=np.ones_like(f)
    for step in [-3,-2,-1,1,2,3]:
        v=cv.remap(f,x+step*tx,y+step*ty,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
        weight=np.exp(-((f-v)/115)**2-step**2/12)
        out+=v*weight
        den+=weight
    line=out/den
    flat=cv.bilateralFilter(cv.medianBlur(a,5),17,39,5).astype(np.float32)
    flat=cv.bilateralFilter(flat,13,24,4)
    flat=cv.bilateralFilter(flat,21,15,7)
    preserve=np.maximum(np.clip((coh-.23)*1.45,0,1)*np.clip((xx+yy)/90,0,1),np.clip((np.abs(line-flat)-24)/55,0,1))
    preserve=cv.GaussianBlur(preserve,(0,0),.55)
    return np.clip(np.rint(flat+(line-flat)*preserve),0,255).astype(np.uint8)

def super_stages(a,w,h):
    import anime4k
    if a.size>3200000:
        s=min(1.,max(w/a.shape[1],h/a.shape[0]),(3200000/a.size)**.5)
        a=cv.resize(a,None,fx=s,fy=s,interpolation=cv.INTER_AREA)
    up=anime4k.run(a)
    if up.size>4200000:
        factor=(4200000/up.size)**.5
        up=cv.resize(up,None,fx=factor,fy=factor,interpolation=cv.INTER_AREA)
    clean=smooth_contours(up)
    stronger=ink(clean)
    return up,clean,stronger

def numbered(a,n):
    # Prefer the blank gutter. Only comparison copies are numbered.
    h,w=a.shape
    x=w//2
    v=(a[:,x-48:x+48]<215).mean(1)
    cost=np.convolve(v,np.ones(31),'valid')
    y=int(cost.argmin())+15
    if cost.min()>0.2:x,y=w-54,24
    cv.rectangle(a,(x-43,y-15),(x+43,y+15),0,-1)
    cv.putText(a,f'{n} / 4',(x-32,y+8),cv.FONT_HERSHEY_SIMPLEX,.72,255,2,cv.LINE_AA)
    return a
