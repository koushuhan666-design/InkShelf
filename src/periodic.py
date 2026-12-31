"""Local paired-frequency suppression on screened regions of monochrome scans."""
import cv2 as cv
import numpy as np

def suppress(src,clean,stats=None):
    a=src.astype(np.float32)
    # Local pedestal excludes black outlines and paper, so transitions don't ring.
    base=cv.bilateralFilter(a,0,20,4.5)
    mask=np.clip((a-24)/20,0,1)*np.clip((238-a)/18,0,1)*np.clip((30-abs(a-base))/12,0,1)
    detail=(a-base)*mask
    h,w=a.shape
    acc=np.zeros_like(a); den=np.zeros_like(a)
    tile=96
    yy,xx=np.mgrid[:tile,:tile].astype('f')
    window=np.outer(np.hanning(tile),np.hanning(tile)).astype('f')
    sy,sx=np.mgrid[-96:96,0:97]
    rad=np.hypot(sy,sx)
    band=(rad>=11)&(rad<=46)
    regions=0
    for y in range(-48,h,48):
        for x in range(-48,w,48):
            r=np.s_[max(0,y):y+tile,max(0,x):x+tile]
            part=np.s_[max(0,-y):min(tile,h-y),max(0,-x):min(tile,w-x)]
            win=window[part]; den[r]+=win
            weight=mask[r]*win
            mass=weight.sum()
            if mass<120:continue
            d=detail[r]*win
            ft=np.abs(np.fft.fftshift(np.fft.rfft2(d,s=(192,192),axes=(0,1)),axes=0))/mass
            energy=ft*band
            j,i=np.unravel_index(energy.argmax(),energy.shape)
            v,u=j-96,i
            peak=energy[j,i]
            if peak<1.35 or peak<6*np.median(ft[band]):continue
            pair=(abs(sx*u+sy*v)<.26*rad*rad[j,i])&(abs(rad-rad[j,i])<.24*rad[j,i])
            j2,i2=np.unravel_index((energy*pair).argmax(),energy.shape)
            if energy[j2,i2]<max(1.,peak*.26):continue
            regions+=1
            waves=[]
            for f,g in ((i,j-96),(i2,j2-96)):
                phase=(xx[part]*f+yy[part]*g)*(2*np.pi/192)
                waves.extend([np.sin(phase),np.cos(phase)])
            X=np.stack(waves,axis=0).reshape(4,-1)
            gram=(X*weight.ravel())@X.T
            coeff=np.linalg.solve(gram+np.eye(4)*mass*.025,X@d.ravel())
            # Track local phase drift only inside already detected periodic patches.
            def lowpass(z):return cv.GaussianBlur(z,(0,0),5.5)
            norm=lowpass(mask[r])+.055
            local=sum(wave*lowpass(wave*detail[r]) for wave in waves)*2/norm
            fitted=(coeff@X).reshape(d.shape)
            acc[r]+=np.clip(.18*fitted+.82*local,-22,22)*win
    if stats is not None:stats['regions']=regions
    # Cancel only the portion of that same periodic signal left by the V4 step.
    corr=acc/np.maximum(den,.001)
    b=clean.astype('f')
    residual=b-cv.bilateralFilter(b,0,20,4.5)
    def mean(z):return cv.GaussianBlur(z,(0,0),6)
    gain=np.clip(mean(residual*corr*mask)/(mean(corr*corr*mask)+.6),0,1.12)
    delta=mask*gain*corr
    return tuple(np.rint(np.clip(f-delta,0,255)).astype('uint8') for f in (a,b))
