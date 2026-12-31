"""Final tone curve for the black edition. All decisions use the resized page."""
import cv2 as cv
import numpy as np

def adaptive_ink(frame):
    hist=cv.calcHist([frame],[0],None,[256],[0,256]).ravel().astype(float)
    # Exclude paper from the ink distribution so a large margin alone cannot trigger a lift.
    mass=hist[:241].sum()
    if mass < .012*frame.size:
        return frame,0.
    cdf=np.cumsum(hist)/mass
    floor=np.searchsorted(cdf,.10)
    def smooth(x):
        t=min(1.,max(0.,float(x)))
        return t*t*(3.-2.*t)
    pale=smooth((floor-27)/40)*smooth((.16-cdf[47])/.14)
    # Taper toward white and keep the deepest shadows unchanged.
    axis=[0,16,32,48,68,96,128,160,192,216,232,246,252,255]
    target=[0,16,24,30,39,60,89,125,161,192,215,240,252,255]
    x=np.arange(256)
    lut=np.rint(x+pale*(np.interp(x,axis,target)-x)).astype('uint8')
    return cv.LUT(frame,lut),pale
