from controller.collection_tasks import python


def cases():
    for k in range(28):
        yield [
            k + 4,
            k % 2,
            int(k >= 4 and k % 8 == 0),
            int(k >= 4 and k % 4 == 1),
            int(k >= 4 and k % 4 == 2),
        ]


def oracle(row):
    z, flip, ambiguous, back, outlier = row
    if ambiguous:
        return [-2]
    if outlier:
        return [-1]
    return [1, 0, 0, 0, 0.8, -0.6, 0, 0.6, 0.8, 1, 2, z]


SPEC = """
Implement select(points,poses,observations). points are planar 3D local
coordinates. Each 3x4 candidate pose maps local to world. Each observation
(P,indices,xy) supplies a calibrated world-to-image projection including
intrinsics, point indices and measured pixel coordinates. Accept only if
every observed point has strictly positive projected depth and maximum
Euclidean reprojection error over all frames <=0.01 pixels.
If exactly one candidate fits, return its rotation flattened row-major
followed by translation. Return [-1] if none and [-2] if multiple fit.
"""
PROBE = """import numpy as np
from engine import select
def solve(row):
    z,flip,amb,mirror,noise=row
    points=np.array([[-1.,0,0],[1,0,0],[1,1,0],[-1,1,0]])
    a=np.array([[1.,0,0,1],[0,.8,-.6,2],[0,.6,.8,z]])
    b=a.copy()
    b[1,2],b[2,1]=.6,-.6
    poses=[a,b]
    if mirror:poses.append(a*np.array([-1,-1,1,-1]))
    obs=[]
    for i in range(2):
        K=np.array([[110.,0,9],[0,105,4],[0,0,1]])
        P=K@np.column_stack([np.eye(3),[0 if mirror else -i,0,0]])
        ids=[0,1] if not i or amb else [2,3]
        X=points[ids]@a[:,:3].T+a[:,3]
        q=X@P[:,:3].T+P[:,3]
        uv=q[:,:2]/q[:,2:]
        if i and noise:uv[0,0]+=.05
        obs.append((P,ids,uv))
    return select(points,poses[::-1] if flip else poses,obs)
"""
REF = """import numpy as np
def select(points,poses,observations):
    found=[]
    for pose in poses:
        world=points@pose[:,:3].T+pose[:,3]
        for P,idx,xy in observations:
            q=world[idx]@P[:,:3].T+P[:,3]
            if (q[:,2]<=0).any():break
            error=np.linalg.norm(q[:,:2]/q[:,2:]-xy,axis=1)
            if error.max()>0.01:break
        else:found.append(pose)
    if not found:return [-1]
    if len(found)>1:return [-2]
    return found[0][:,:3].ravel().tolist()+found[0][:,3].tolist()
"""
ALT = """import numpy as np
def select(points,poses,observations):
    def ok(T):
        for P,ids,uv in observations:
            H=P@np.vstack([T,[0,0,0,1]])
            for i,(u,v) in zip(ids,uv):
                x,y,z=H@np.r_[points[i],1]
                if z<=0 or (x/z-u)**2+(y/z-v)**2>0.0001:return False
        return True
    candidates=[np.r_[T[:,:3].flatten(),T[:,3]].tolist() for T in poses if ok(T)]
    return candidates[0] if len(candidates)==1 else [-2] if candidates else [-1]
"""
START = """def select(points,poses,observations):
    p=poses[0]
    return p[:,:3].flatten().tolist()+p[:,3].tolist()
"""


def build():
    return python(
        "CV-058",
        "Pose selection for a planar target",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {
            "ambiguity": ("if len(found)>1", "if False"),
            "visibility": ("q[:,2]<=0", "q[:,2]==0"),
            "tolerance": ("error.max()>0.01", "error.max()>0.1"),
        },
        PROBE,
        floating=True,
    )
