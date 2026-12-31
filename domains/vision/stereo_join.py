from controller.collection_tasks import python


from itertools import combinations


def cases():
    for k in range(28):
        yield [
            k + 5,
            k % 4,
            -1 if k >= 4 and k % 2 else 1,
            int(k >= 4 and k % 3 > 0),
            -1 if k >= 4 and k % 5 == 1 else 1,
            1 + k % 3,
        ]


def oracle(row):
    x, mode, baseline, crop, sign, tol = row
    l = [1, 4, 8] if mode else [1]
    r = [0, 2, 6, 9] if mode else [1]

    def plans():
        for n in range(len(l) + 1):
            for a in combinations(range(len(l)), n):
                for b in combinations(range(len(r)), n):
                    pairs = list(zip(a, b))
                    e = [abs(l[i] - r[j]) for i, j in pairs]
                    if all(d <= tol for d in e):
                        yield -n, sum(e), pairs

    pairs = min(plans())[2]
    return [len(pairs), *[v for i, j in pairs for v in (i, j, x if sign > 0 else -1)]]


SPEC = """
Implement reconstruct(left,right,P,Q,tolerance). Observations are
(timestamp,xy,crop_origin,scale), sorted by time, viewing the same static
point. xy = (full_sensor_xy - crop_origin)*scale. P,Q are full-sensor
3x4 world projection matrices, with normalized third rows giving camera
depth. Match frames one-to-one in strictly increasing index order within
inclusive absolute timestamp tolerance. Maximize count then minimize total
absolute skew then the list of index pairs lexicographically. Triangulate
each match. Emit [count,i,j,world_z,...] in left order (0-based).
Report z=-1 for any point behind either camera. No distortion or noise.
"""
PROBE = """import numpy as np
from engine import reconstruct
def solve(row):
    x,m,b,crop,s,tol=row
    P=np.array([[90.,0,16,0],[0,90,12,0],[0,0,1,0]])
    R=np.array([[.8,0,.6],[0,1,0],[-.6,0,.8]])
    Q=np.array([[100,0,24],[0,85,10],[0,0,1.]])@R@np.column_stack([np.eye(3),[-b,0,0]])
    def views(K,times):
        point=K@np.array([.5,-1,x*s,1.])
        out=[]
        for i,t in enumerate(times):
            offset=np.array([i+2,1.])*crop
            scale=1.+crop*(1+i%2)
            out.append((t,(point[:2]/point[2]-offset)*scale,offset,scale))
        return out
    return reconstruct(views(P,[1,4,8] if m else [1]),views(Q,[0,2,6,9] if m else [1]),P,Q,tol)
"""
REF = """import cv2
from functools import cache
def reconstruct(left,right,P,Q,tolerance):
    @cache
    def best(i,j):
        if i==len(left) or j==len(right):return (0,0,[])
        opt=min(best(i+1,j),best(i,j+1))
        d=abs(left[i][0]-right[j][0])
        if d<=tolerance:
            n,c,p=best(i+1,j+1)
            opt=min(opt,(n-1,c+d,[(i,j)]+p))
        return opt
    def uv(rec):
        _,xy,off,s=rec
        return (xy/s+off).reshape(2,1)
    pairs=best(0,0)[2]
    ans=[len(pairs)]
    for i,j in pairs:
        h=cv2.triangulatePoints(P,Q,uv(left[i]),uv(right[j])).ravel()
        p=h/h[-1]
        z=p[2] if min(P[2]@p,Q[2]@p)>0 else -1
        ans.extend([i,j,float(z)])
    return ans
"""
ALT = """import numpy as np
def reconstruct(left,right,P,Q,tolerance):
    plans=[(0,0,[])]
    for i,(t,*_) in enumerate(left):
        extra=[]
        for n,w,pairs in plans:
            for j in range(pairs[-1][1]+1 if pairs else 0,len(right)):
                d=abs(t-right[j][0])
                if d<=tolerance:extra.append((n-1,w+d,pairs+[(i,j)]))
        plans+=extra
    pairs=min(plans)[2]
    out=[len(pairs)]
    for i,j in pairs:
        a=[]
        for K,(_,p,o,s) in [(P,left[i]),(Q,right[j])]:
            for k,x in enumerate(o+p/s):a.append(K[k]-x*K[2])
        A=np.array(a)
        xyz=np.linalg.lstsq(A[:,:3],-A[:,3],rcond=None)[0]
        good=all((K@np.r_[xyz,1])[2]>0 for K in (P,Q))
        out.extend([i,j,float(xyz[2]) if good else -1])
    return out
"""
START = REF.replace("pairs=best(0,0)[2]", "pairs=[(0,0)] if left and right else []")


def build():
    return python(
        "CV-057",
        "Asynchronous stereo reconstruction",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {
            "crop": ("xy/s+off", "xy/s"),
            "depth": ("else -1", "else p[2]"),
            "baseline": ("P,Q,uv(left[i])", "P,Q if Q[0,3]<0 else Q*[1.,1.,1.,-1.],uv(left[i])"),
        },
        PROBE,
        floating=True,
    )
