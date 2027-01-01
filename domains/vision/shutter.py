from controller.collection_tasks import python


import math


def cases():
    for k in range(28):
        z = 3 + k % 4
        yield [
            k + 1,
            z,
            int(k >= 4 and k % 2),
            k % 3,
            0 if k < 4 or k % 9 == 0 else k % 5,
            0 if k < 4 or k % 9 == 0 else k % 4,
        ]


def oracle(row):
    x, z, reverse, a, b, c = row
    result = []
    for y in range(9):
        t = 8 - y if reverse else y
        dx = a + t * b / 4 if t <= 4 else a + b - (t - 4) * b / 2
        dz = t * c / 8
        for u in range(11):
            sx = 5 + ((u - 5) * (z - dz) + 6 * dx) / z
            sy = 4 + (y - 4) * (z - dz) / z
            i, j = math.floor(sx + 0.5), math.floor(sy + 0.5)
            if 0 <= i < 11 and 0 <= j < 9:
                result.extend([(x * i + 19 * j) % 256, 1])
            else:
                result.extend([0, 0])
    return result


SPEC = """
Implement warp(image,K,Z,samples,reverse). A rolling-shutter destination
camera with fixed axes moves over a fronto-parallel plane at world z=Z.
The reference grayscale image was acquired at the origin with the same K.
Destination row y exposes at time y (height-1-y if reversed). Interpolate
world-space camera centers linearly between (tick,center) samples. For
each integer destination pixel intersect its ray with the plane, project
into the reference image, round each coordinate using floor(v+0.5),
and return row-major [value,1] pairs for in-bounds indices, [0,0] outside.
Centers are strictly in front of the plane. No distortion.
"""
PROBE = """import numpy as np
from engine import warp
def solve(row):
    x,z,rev,a,b,c=row
    image=np.fromfunction(lambda v,u:(x*u+19*v)%256,(9,11),dtype=int).astype('uint8')
    K=np.array([[6.,0,5],[0,6.,4],[0,0,1.]])
    centers=[(0,[a,0,0]),(4,[a+b,0,c/2]),(8,[a-b,0,c])]
    return warp(image,K,z,centers,bool(rev))
"""
REF = """import numpy as np
import cv2
def warp(image,K,Z,samples,reverse):
    h,w=image.shape
    times,poses=zip(*samples)
    y,x=np.indices((h,w))
    t=h-1-y if reverse else y
    C=np.stack([np.interp(t,times,a) for a in zip(*poses)],axis=-1)
    rays=np.stack([(x-K[0,2])/K[0,0],(y-K[1,2])/K[1,1],np.ones_like(x)],axis=-1)
    p=C+rays*(Z-C[:,:,2:])
    uv=p@K.T
    m=np.floor(uv[:,:,:2]/Z+0.5000000001).astype('float32')
    values=cv2.remap(image,m,None,cv2.INTER_NEAREST)
    mask=cv2.remap(np.ones_like(image),m,None,cv2.INTER_NEAREST)
    return np.stack((values,mask),axis=-1).flatten().tolist()
"""
ALT = """import math
def warp(image,K,Z,samples,reverse):
    result=[]
    h,w=image.shape
    for v in range(h):
        t=h-1-v if reverse else v
        for (i,p),(j,q) in zip(samples,samples[1:]):
            if i<=t<=j:
                cx,cy,cz=[(a*(j-t)+b*(t-i))/(j-i) for a,b in zip(p,q)]
                break
        for u in range(w):
            x=math.floor(u+(K[0,0]*cx-(u-K[0,2])*cz)/Z+0.5)
            y=math.floor(v+(K[1,1]*cy-(v-K[1,2])*cz)/Z+0.5)
            result.extend([int(image[y,x]),1] if 0<=x<w and 0<=y<h else [0,0])
    return result
"""
START = """def warp(image,K,Z,samples,reverse):
    return [v for x in image.flat for v in (int(x),1)]
"""


def build():
    return python(
        "CV-056",
        "Rolling-shutter correction",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {
            "reverse": ("h-1-y if reverse else y", "y"),
            "interval": ("zip(*samples)", "zip(*samples[::2])"),
            "depth": ("Z-C[:,:,2:]", "Z"),
        },
        PROBE,
    )
