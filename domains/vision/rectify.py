"""Synchronize sparse stereo targets after cropping and Brown-Conrady distortion."""
from random import Random

from controller.challenge import variant
from controller.pilot import python_case


def cases():
    for k in range(28):
        rng = Random(520+k)
        simple = k % 5 == 0
        # The static calibration target remains fixed over each sequence.
        row = [k+1, 0 if simple else rng.randrange(3, 21), 0 if simple else k % 7+2,
               0 if simple else 1, 100 + k, 3]
        times = [10, 14, 30, 60]
        right = times if simple else [32, 12, 9, 28]
        if k % 3 == 2 and not simple:
            right = [12, 7, 33, 27]
        elif k % 3 == 1 and not simple:
            right = [12, 12, 33, 27]
        for j, t in enumerate(times + right):
            mask = 15 if simple else rng.randint(8, 15)
            row += [t, mask, (1 if j % 2 else 2) if not simple and j >= 4 else 0]
        yield row + rng.sample(range(1250, 2950), 4)


def oracle(row):
    # Compare against original target distances, never against a second
    # projection with the candidate's intrinsics.
    tol = row[5]
    records = list(zip(*[iter(row[6:-4])]*3))
    available = set(range(4, 8))
    out = []
    for t, mask, _ in records[:4]:
        candidates = [(abs(records[j][0]-t), records[j][0], j) for j in available
                      if abs(records[j][0]-t) <= tol]
        if not candidates:
            out += [-1, 0, 0, 0, 0]
            continue
        _, _, j = min(candidates)
        available.remove(j)
        common = mask & records[j][1]
        out += [j-4]
        for i in range(4):
            bad = records[j][2]
            visible = common >> i & 1 and (i, bad) not in ((3, 1), (2, 2))
            out.append(row[-4+i] if visible else 0)
    return out


SPEC = """
Implement fuse(left,right,K,dist,crops,baseline,tolerance). Sensors have
parallel axes and the right center is baseline millimeters to the right.
Each list holds frames (integer timestamp, 4x2 float64 image coordinates,
visibility bit mask). Tag i occupies row i, bit i. Coordinates are distorted
and measured in each cropped image. K is the common full-frame intrinsic
matrix, dist is OpenCV [k1,k2,p1,p2,k3]. crops gives left and right (x,y)
top-left offsets. For each left frame in order select the closest unused
right frame within the inclusive tolerance, then earlier timestamp, then
lower original index. A match consumes the frame even without visible tags.
Return a flat list of [rightIndex, depth0, depth1, depth2, depth3] per left
frame. Use -1 and four zeros for no match. For matched visible tags rectify
to normalized camera coordinates. Reject vertical residual above 0.001
or nonpositive horizontal disparity. Otherwise round metric Z to nearest
integer millimeter. Invalid or occluded tags have depth zero. Use measured
correspondences only, never infer distances from the synthetic generator.
"""

CONSUMER = """import cv2
import numpy as np
from engine import fuse

cv2.setNumThreads(1)

def solve(row):
    _,dx,dy,distorted,baseline,limit = row[:6]
    K = np.array([[480.,0,320],[0,495.,240],[0,0,1.]])
    D = np.array([-.14,.03,.001,-.002,0.])*distorted
    crops = [(0,0),(dx,dy)] if not distorted else [(dx,dy),(dy,dx+8)]
    left,right = [],[]
    for j in range(8):
        t,mask,bad = row[6+3*j:9+3*j]
        side = int(j>=4)
        points = np.array([[-310.+180*i,(-1.)**i*140,row[-4+i]]
                           for i in range(4)])
        pixels = cv2.projectPoints(points,np.zeros(3),np.array([-baseline*side,0.,0.]),K,D)[0]
        xy = pixels.reshape(4,2) - crops[side]
        if bad == 1:
            xy[3,1] += 9
        if bad == 2:
            xy[2,0] += 100
        (right if side else left).append((t,xy,mask))
    return fuse(left,right,K,D,crops,baseline,limit)
"""

REFERENCE = """import cv2

def fuse(left,right,K,dist,crops,baseline,tolerance):
    def rays(frame,side):
        points = frame[1] + crops[side]
        return cv2.undistortPoints(points,K,dist).reshape(-1,2)
    result = []
    free = set(range(len(right)))
    for l in left:
        near = [(abs(l[0]-right[j][0]),right[j][0],j) for j in free]
        if not near or min(near)[0]>tolerance:
            result.extend([-1,0,0,0,0])
            continue
        j = min(near)[2]
        free.remove(j)
        result.append(j)
        r = right[j]
        for i,((x,y),(u,v)) in enumerate(zip(rays(l,0),rays(r,1))):
            good = (l[2]&r[2]&(1<<i)) and abs(y-v)<=.001 and x>u
            result.append(round(float(baseline/(x-u))) if good else 0)
    return result
"""

ALTERNATE = """import cv2
import numpy as np

def fuse(left,right,K,dist,crops,baseline,tolerance):
    def rectify(pair):
        result = []
        for side,frame in enumerate(pair):
            camera = K.copy()
            camera[:2,2] -= crops[side]
            result.append(cv2.undistortPoints(frame[1],camera,dist).reshape(4,2))
        return result
    ordered = sorted(enumerate(right), key=lambda item:item[1][0])
    out = []
    for a in left:
        item = min(ordered,key=lambda it:abs(it[1][0]-a[0]),default=None)
        if item is None or abs(item[1][0]-a[0])>tolerance:
            out.extend([-1,0,0,0,0])
            continue
        j,b = item
        ordered = [v for v in ordered if v[0]!=j]
        delta = np.subtract(*rectify((a,b)))
        valid = (delta[:,0]>0) & (np.abs(delta[:,1])<=.001)
        valid &= [bool(a[2] & b[2] & (1<<i)) for i in range(4)]
        out.append(j)
        out.extend(np.rint(np.divide(baseline,delta[:,0],out=np.zeros(4),where=valid)).astype(int).tolist())
    return out
"""

STARTER = """def fuse(left,right,K,dist,crops,baseline,tolerance):
    out=[]
    for j,(a,b) in enumerate(zip(left,right)):
        out.append(j)
        for u,v in zip(a[1],b[1]):
            d = u[0]-v[0]
            out.append(round(float(K[0,0]*baseline/d)) if d>0 else 0)
    return out
"""


def build():
    edits = {"crop": ("frame[1] + crops[side]", "frame[1]"),
             "sync": ("free.remove(j)", "pass"),
             "epipolar": ("abs(y-v)<=.001", "True")}
    return python_case("CV-052", "Rectify and fuse two camera streams", SPEC, cases(), oracle,
                       CONSUMER, REFERENCE, ALTERNATE, STARTER,
                       {k: variant(REFERENCE, v) for k, v in edits.items()})
