"""Lossless motion, independently moving features, a transient occluder and edge rejects."""
from random import Random

from controller.challenge import variant
from controller.pilot import python_case


def cases():
    for k in range(28):
        rng = Random(501+k)
        count = 3 + k % 4
        row = [k+1, count, int(k % 5 != 0)]
        for t in range(count):
            for i in range(4):
                x = rng.randint(-3, 3) if k % 5 else 0
                y = rng.randint(-3, 3) if k % 5 else 0
                # Last frame is always visible after at least one hidden observation.
                row += [x, y, int(k % 5 != 0 and t < count-1 and i == (t+k) % 4)]
        yield row


def oracle(row):
    trace = []
    for t in range(row[1]):
        for i in range(4):
            j = 3 + (4*t+i)*3
            dx, dy, hidden = row[j:j+3]
            trace += [-1, -1] if hidden else [32+64*(i % 2)+dx, 32+64*(i//2)+dy]
        if row[2]:
            trace += [-1, -1]
    return trace


SPEC = """
Implement track(frames, masks, points) using OpenCV and NumPy. frames is a
list of grayscale uint8 arrays. points is an N x 2 float32 array of original
(x,y) feature centers in frames[0]. For each LATER frame return N pairs
of integer pixel coordinates in original ID order. Report (-1,-1) for
an initial point within 8 pixels of any border or an invisible feature.
Each textured patch translates independently by up to three pixels in
each axis from the first frame. No rotation or clipping of valid patches.
A zero in the corresponding visibility mask marks an occlusion. Reacquire
the original ID as soon as the patch returns. Never extrapolate during
occlusion. Round recovered subpixel coordinates to the nearest pixel.
The locked consumer flattens the trace. All visible and rejected samples
are required. Use only frames, masks and points, with no global state.
"""

CONSUMER = """import cv2
import numpy as np
from engine import track

cv2.setNumThreads(1)

def solve(row):
    seed, count, border = row[:3]
    rng = np.random.default_rng(seed)
    centers = [(32,32),(96,32),(32,96),(96,96)]
    patches = []
    for _ in centers:
        noise = rng.integers(0,256,(29,29),dtype=np.uint8)
        patches.append(cv2.GaussianBlur(noise,(5,5),1.2))
    frames, masks = [], []
    for t in range(-1,count):
        plane = np.zeros((128,128),np.uint8)
        valid = np.full_like(plane,255)
        for i,(x,y) in enumerate(centers):
            j=3+3*(4*t+i)
            dx,dy,hidden = row[j:j+3] if t>=0 else (0,0,0)
            if hidden:
                valid[y-17:y+18,x-17:x+18]=0
            else:
                plane[y+dy-14:y+dy+15,x+dx-14:x+dx+15]=patches[i]
        frames.append(plane)
        masks.append(valid)
    pts=np.array(centers+([(2,1)] if border else []),np.float32)
    result = np.asarray(track(frames,masks,pts))
    if result.shape != (count,len(pts),2) or not np.isfinite(result).all():
        return [-2]
    return result.flatten().tolist()
"""

REFERENCE = """import cv2
import numpy as np

def track(frames,masks,points):
    output = []
    h,w = frames[0].shape
    for target,mask in zip(frames[1:],masks[1:]):
        nxt,status,_ = cv2.calcOpticalFlowPyrLK(frames[0],target,points,None,
            winSize=(15,15),maxLevel=2,criteria=(3,40,0.001))
        row = []
        for i,(x,y) in enumerate(points.astype(int)):
            interior = 8 <= x < w-8 and 8 <= y < h-8
            if interior and mask[y,x] and status[i,0]:
                row.append(np.rint(nxt[i]).astype(int).tolist())
            else:
                row.append([-1,-1])
        output.append(row)
    return output
"""

OTHER = """import cv2

def track(frames,masks,points):
    ref = frames[0]
    h,w = ref.shape
    rows = []
    for image,mask in zip(frames[1:],masks[1:]):
        positions = []
        for x,y in points.astype(int):
            position = (-1,-1)
            if min(x,y,w-1-x,h-1-y)>=8 and mask[y,x]:
                tile = ref[y-5:y+6,x-5:x+6]
                area = image[y-8:y+9,x-8:x+9]
                scores = cv2.matchTemplate(area,tile,cv2.TM_SQDIFF)
                a,b = cv2.minMaxLoc(scores)[2]
                position = (int(x+a-3),int(y+b-3))
            positions.append(position)
        rows.append(positions)
    return rows
"""

STARTER = """def track(frames,masks,points):
    return [points.astype(int).tolist() for image in frames[1:]]
"""


def build():
    edits = {"border": ("position = (-1,-1)", "position = (int(x),int(y)) if x<8 else (-1,-1)"),
             "visibility": (" and mask[y,x]", ""),
             "reacquisition": ("and mask[y,x]", "and mask[y,x] and all(m[y,x] for m in masks[1:len(rows)+1])")}
    return python_case("CV-051", "Track features past an occluder", SPEC, cases(), oracle,
                       CONSUMER, REFERENCE, OTHER, STARTER,
                       {k: variant(OTHER, v) for k, v in edits.items()})
