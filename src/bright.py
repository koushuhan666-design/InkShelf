"""Optional higher contrast rendering using the second InkShelf profile."""
import numpy as np
import cv2 as cv
def high_contrast(src):
    x=[0,8,20,40,65,80,100,128,160,190,214,233,246,255]
    y=[0,2,8,24,55,76,97,139,182,215,236,247,253,255]
    return cv.LUT(src,np.rint(np.interp(np.arange(256),x,y)).astype('uint8'))
