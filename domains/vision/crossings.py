from controller.collection_tasks import python


def cases():
    for k in range(28):
        yield [
            k + 1,
            0 if k < 4 else k % 4,
            0 if k < 4 else k % 3,
            0 if k < 4 or k % 12 == 0 else k % 5,
            3 + k % 6,
        ]


def oracle(row):
    x, q, dark, hide, n = row
    result = []
    for f in range(n):
        for i in range(2):
            u = x % 4 + 3 + f * 3 if not i else 24 - x % 4 - 3 * f
            v = 5 if not i else 13
            result.extend([-1, -1] if hide and (f in (2, 3) or f + i == hide + 2) else [4 * u + q, 4 * v])
    return result


SPEC = """
Implement track(frames, backgrounds, valid). Each frame contains up to
two disjoint axis-aligned three-pixel bars, one horizontal (ID 0), one
vertical (ID 1). Subtract the matching background in signed precision.
Each bar adds or subtracts uniform contrast with horizontal quarter-pixel
translation by linear interpolation. Other changes occur only outside
the binary valid mask. No bar is partially occluded. Return a flat list
in frame then ID order, each center in integer quarter pixels [4*x,4*y]
or [-1,-1] when absent. Bars can disappear together and change order.
"""
PROBE = """import cv2
import numpy as np
from engine import track
def solve(row):
    x,q,negative,hide,n=row
    frames=[];base=[];masks=[]
    for f in range(n):
        bg=np.fromfunction(lambda v,u:100+(u*x+v+f*3)%46,(19,30),dtype=int).astype('uint8')
        image=bg.copy()
        mask=np.ones_like(bg)
        mask[:2]=0
        image[:2]=250
        for i in range(2):
            if hide and (f in (2,3) or f+i==hide+2):continue
            u,v=(3+x%4+3*f,5) if not i else (24-x%4-3*f,13)
            for dx,w in ((0,4-q),(1,q)):
                sl=np.s_[v-i:v+i+1,u+dx-1+i:u+dx+2-i]
                change=w*(9+f)
                if negative and (i+f)%2:image[sl]-=change
                else:image[sl]+=change
        frames.append(image)
        base.append(bg)
        masks.append(mask)
    return track(frames,base,masks)
"""
REF = """import cv2
import numpy as np
def track(frames,backgrounds,valid):
    ans=[]
    for f,b,m in zip(frames,backgrounds,valid):
        delta=cv2.absdiff(f,b)*m
        count,labels,stats,_=cv2.connectedComponentsWithStats((delta>0).astype('uint8'))
        ids=[[-1,-1],[-1,-1]]
        for k in range(1,count):
            M=cv2.moments(np.where(labels==k,delta,0).astype('uint8'))
            i=int(stats[k,3]>1)
            ids[i]=[round(4*M[p]/M['m00']) for p in ('m10','m01')]
        ans+=ids[0]+ids[1]
    return ans
"""
ALT = """import numpy as np
def track(frames,backgrounds,valid):
    out=[]
    for f,b,v in zip(frames,backgrounds,valid):
        w=abs(f.astype(int)-b)*v
        u=np.zeros_like(w,dtype=bool)
        u[1:]|=(w[1:]>0)&(w[:-1]>0)
        u[:-1]|=(w[1:]>0)&(w[:-1]>0)
        for mask in (~u,u):
            y,x=np.nonzero(mask&w.astype(bool))
            if len(x):
                out.extend(int(4*np.average(z,weights=w[y,x])) for z in (x,y))
            else:out.extend([-1,-1])
    return out
"""
START = """import cv2
def track(frames,backgrounds,valid):
    out=[]
    for f,b,m in zip(frames,backgrounds,valid):
        centers=cv2.connectedComponentsWithStats((cv2.absdiff(f,b)*m>0).astype('uint8'))[3][1:]
        for x,y in sorted(centers.tolist()):out.extend([round(4*x),round(4*y)])
    return out
"""


def build():
    return python(
        "CV-053",
        "Feature tracks through crossings",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {
            "polarity": ("cv2.absdiff", "cv2.subtract"),
            "centroid": ("labels==k,delta", "labels==k,1"),
            "absence": ("[-1,-1],[-1,-1]", "[0,0],[0,0]"),
        },
        PROBE,
    )
