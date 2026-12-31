"""Apple Metal inference for bloc97 Anime4K v3.2 Upscale CNN x2 VL.
Source (MIT including license in bundled GLSL):
https://github.com/bloc97/Anime4K/blob/master/glsl/Upscale/Anime4K_Upscale_CNN_x2_VL.glsl
"""
import re
from pathlib import Path
from functools import lru_cache
import numpy as np
import cv2 as cv
import sys
if sys.platform == 'darwin':
    import mlx.core as mx
else:
    mx=None

@lru_cache(maxsize=1)
def cpu_weights():
    blocks=Path(__file__).with_name('Anime4K_Upscale_CNN_x2_VL.glsl').read_text().split('//!DESC ')[1:-1]
    assert len(blocks)==17
    layers=[]
    for start in range(0,15,2):
        k=3 if start<14 else 1
        inputs=4 if start==0 else 16 if k==3 else 112
        outputs=8 if k==3 else 12
        kernel=np.zeros((outputs,k,k,inputs),np.float32)
        bias=np.zeros(outputs,np.float32)
        for j,block in enumerate(blocks[start:start+outputs//4]):
            mats=re.findall(r'mat4\(([^)]+)\) \* go?_(\d+)(?:\(([-.\d]+), ([-.\d]+)\))?;',block)
            assert len(mats)==inputs//4*k*k
            for values,slot,dx,dy in mats:
                i=int(slot)*4
                x=int(float(dx or 0))+k//2
                y=int(float(dy or 0))+k//2
                kernel[j*4:j*4+4,y,x,i:i+4]=np.fromstring(values,sep=',').reshape(4,4).T
            bias[j*4:j*4+4]=np.fromstring(re.search(r'result \+= vec4\(([^)]+)\);',block)[1],sep=',')
        layers.append((kernel,bias))
    return layers

@lru_cache(maxsize=1)
def weights():
    return [(mx.array(k),mx.array(b)) for k,b in cpu_weights()]

def cpu_residual(tile):
    # Same shader coefficients, edge padding, split activations and pixel shuffle.
    h,w=tile.shape
    x=np.repeat((tile.astype(np.float32)/255)[:,:,None],4,axis=2)
    features=[]
    layers=cpu_weights()
    for kernel,b in layers[:-1]:
        pad=np.pad(x,((1,1),(1,1),(0,0)),mode='edge')
        y=np.broadcast_to(b,(h,w,len(b))).copy()
        for i in range(3):
            for j in range(3):
                y += pad[i:i+h,j:j+w] @ kernel[:,i,j].T
        x=np.maximum(np.concatenate([y,-y],axis=2),0)
        features.append(x)
    kernel,b=layers[-1]
    z=np.concatenate(features,axis=2) @ kernel[:,0,0].T+b
    y=z.reshape(h,w,3,2,2).transpose(0,3,1,4,2).reshape(h*2,w*2,3)
    return y @ np.array([.299,.587,.114],np.float32)

def residual(tile):
    h,w=tile.shape
    layers=weights()
    x=mx.broadcast_to(mx.array(tile.astype(np.float32)/255)[None,:,:,None],(1,h,w,4))
    features=[]
    for filt,b in layers[:-1]:
        x=mx.conv2d(mx.pad(x,[(0,0),(1,1),(1,1),(0,0)],mode='edge'),filt)+b
        x=mx.maximum(mx.concatenate([x,-x],axis=-1),0)
        features.append(x)
    filt,b=layers[-1]
    z=mx.conv2d(mx.concatenate(features,axis=-1),filt)+b
    y=z.reshape(h,w,3,2,2).transpose(0,3,1,4,2).reshape(h*2,w*2,3)
    return np.array(y @ mx.array([.299,.587,.114]))

def run(src):
    infer=residual if mx is not None and mx.metal.is_available() else cpu_residual
    step=384 if infer is residual else 160
    h,w=src.shape
    result=cv.resize(src.astype(np.float32),(2*w,2*h),interpolation=cv.INTER_LINEAR)
    for y in range(0,h,step):
        for x in range(0,w,step):
            t,l=max(0,y-8),max(0,x-8)
            end,right=min(h,y+step),min(w,x+step)
            d=infer(src[t:end+8,l:right+8])
            result[2*y:2*end,2*x:2*right]+=255*d[2*(y-t):2*(end-t),2*(x-l):2*(right-l)]
    return np.rint(np.clip(result,0,255)).astype(np.uint8)
