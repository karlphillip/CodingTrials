from controller.collection_tasks import python


def cases():
    for k in range(28):
        yield [
            k + 1,
            1 + k % 3,
            int(k >= 4 and k % 3 > 0),
            int(k >= 4 and k % 4 == 1),
            int(k >= 4 and k % 5 == 1),
        ]


def oracle(row):
    x, n, fg, line, drop = row
    if line or drop:
        return [0]
    points = [(1, 2), (4, 7), (9, 3)]
    for j in range(n):
        points = [
            ((a + 0.125 * b + x) / (1 + j * a / 128), (b - a / 8 + j) / (1 + j * a / 128))
            for a, b in points
        ]
    return [1, *[z for p in points for z in p]]


SPEC = """
Implement project(matches,points). Each successive frame pair gives
(source_xy,destination_xy,background_mask) arrays. Map the initial Nx2
points through ALL transforms in order. Only marked matches belong to
the fixed plane and are exact up to double precision. Reject a missing
link, collinear support or any link whose homography is not uniquely
determined. The bottom-right element can be normalized to 1 and projected
points are finite. Return [1,x0,y0,...] or [0] on rejection.
"""
PROBE = """import numpy as np
from engine import project
def solve(row):
    x,n,fg,line,drop=row
    matches=[]
    for j in range(n):
        a=np.array([[0,0],[8,0],[8,8],[0,8],[2,5],[6,1]],np.float64)
        if line and j==n-1:a=np.column_stack([np.arange(6.),np.zeros(6)])
        if drop and j==0:a=a[:0]
        H=np.array([[1,.125,x],[-.125,1,j],[j/128,0.,1]])
        b=np.column_stack([a,np.ones(len(a))])@H.T
        b=b[:,:2]/b[:,2:]
        m=np.ones(len(a),bool)
        if fg:
            extra=np.arange(24.).reshape(12,2)%7
            a=np.vstack([extra,a])
            b=np.vstack([extra-5,b])
            m=np.r_[np.zeros(len(extra),bool),m]
        matches.append((a,b,m))
    return project(matches,np.array([[1.,2.],[4.,7.],[9.,3.]]))
"""
REF = """import numpy as np
def project(matches,points):
    q=np.column_stack((points,np.ones(len(points))))
    for a,b,m in matches:
        a,b=a[m],b[m]
        if len(a)==0:return [0]
        A=[]
        for (u,v),(x,y) in zip(a,b):
            A.extend([[u,v,1,0,0,0,-u*x,-v*x],[0,0,0,u,v,1,-u*y,-v*y]])
        coeff,_,rank,_=np.linalg.lstsq(A,b.ravel(),rcond=None)
        if rank<8:return [0]
        q=q@np.append(coeff,1).reshape(3,3).T
    return [1]+(q[:,:2]/q[:,2:]).ravel().tolist()
"""
ALT = """import cv2
import numpy as np
def project(matches,points):
    H=np.eye(3)
    for src,dst,ok in matches:
        if sum(ok)<4:return [0]
        x=np.column_stack([src[ok],np.ones(sum(ok))])
        rows=[]
        for v,(a,b) in zip(x,dst[ok]):
            rows.extend([np.r_[v,0*v,-a*v],np.r_[0*v,v,-b*v]])
        if np.linalg.matrix_rank(rows)<8:return [0]
        h=np.linalg.svd(rows)[2][-1].reshape(3,3)
        H=h@H
    return [1]+cv2.perspectiveTransform(points[None],H).flatten().tolist()
"""
START = """import cv2
def project(matches,points):
    a,b,m=matches[0]
    if sum(m)<4:return [0]
    h,_=cv2.findHomography(a[m],b[m],0)
    if h is None:return [0]
    return [1]+cv2.perspectiveTransform(points[None],h).flatten().tolist()
"""


def build():
    return python(
        "CV-055",
        "Planar stabilization with parallax",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {
            "foreground": ("a[m],b[m]", "a,b"),
            "rank": ("if rank<8", "if rank==0"),
            "missing": ("if len(a)==0:return [0]", "if len(a)==0:continue"),
        },
        PROBE,
        floating=True,
    )
