"""Image sequences with instrumented OpenCV operations and quantized geometric outputs."""

import inspect
from controller.systems import Workload

PROBE = """
import cv2
import numpy as np
from capture import frames
from features import measure
from reconstruct import project
from trajectory import fit

cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)

class API:
    def __init__(self):
        self.used = set()
    def __getattr__(self, name):
        fn = getattr(cv2, name)
        if not callable(fn):
            return fn
        def call(*args, **kwargs):
            result = fn(*args, **kwargs)
            self.used.add(name)
            return result
        return call

def summarize(rows):
    a = b = 0
    for row in rows:
        if len(row) != 5 or any(type(v) is not int for v in row):
            raise ValueError("use five Python integers")
        for v in row:
            a = (a * 263 + v) % 1000000007
            b = (b * 269 + abs(v)) % 1000000009
    return [len(rows), a, b] + (list(rows[0])+list(rows[-1]) if rows else [])

def solve(row):
    seed,n,flags = row
    if n == 0:
        return [0]
    cv = API()
    images = frames(seed,n)
    for frame in images:
        frame.flags.writeable = False
    points = measure(cv, images, bool(flags & 1))
    first = summarize(points)
    result = project(cv, points, flags)
    if not REQUIRED.issubset(cv.used):
        return [-1]
    if first != summarize(points):
        return [-2]
    return first + summarize(result) + summarize(fit(result, flags))
"""

# Board views are rendered under known pinhole intrinsics and varying poses.
BOARD = """
import cv2
import numpy as np

def frames(seed,n):
    board = np.kron((np.indices((7,9)).sum(0)%2)*255,np.ones((32,32))).astype(np.uint8)
    boundary = np.float32([[0,0],[288,0],[288,224],[0,224]])
    model = np.float64([[-4.5,-3.5,0],[4.5,-3.5,0],[4.5,3.5,0],[-4.5,3.5,0]])
    focal = 320+20*(seed%5)
    K = np.float64([[focal,0,200],[0,focal,160],[0,0,1]])
    result = []
    for t in range(n+5):
        rot = np.float64([0.24*((t%3)-1),0.17*((t%5)-2),0.01*((seed+t)%5)])
        shift = np.float64([0.25*(t%3-1),0.2*(t%4-2),16+t%4])
        target = cv2.projectPoints(model,rot,shift,K,None)[0].reshape(4,2)
        H = cv2.getPerspectiveTransform(boundary,target.astype(np.float32))
        result.append(cv2.warpPerspective(board,H,(400,320),borderValue=255))
    return result
"""


def board(cv, images, policy):
    result = []
    for t, image in enumerate(images):
        ok, pts = cv.findChessboardCorners(
            image, (8, 6), cv.CALIB_CB_ADAPTIVE_THRESH | cv.CALIB_CB_NORMALIZE_IMAGE
        )
        if not ok:
            continue
        coords = pts.reshape(-1, 2)
        if coords[0, 1] > coords[-1, 1]:
            coords = coords[::-1]
        for j, (x, y) in enumerate(coords):
            result.append(
                (t, j, round(float(x) * 4), round(float(y) * 4), int(policy and j % 8 in (0, 7)))
            )
    return result


def corners(cv, images, policy):
    import numpy as np

    out = []
    for i, gray in enumerate(images):
        found, p = cv.findChessboardCorners(gray, (8, 6), flags=3)
        if found:
            q = np.rint(p[:, 0, :] * 4).astype(int).tolist()
            if q[-1][1] < q[0][1]:
                q.reverse()
            out.extend(
                (i, k, u, v, int(policy and (k + 1) % 8 in (0, 1))) for k, (u, v) in enumerate(q)
            )
    return out


def intrinsics(cv, points, flags):
    import numpy as np

    groups = {}
    for t, j, x, y, edge in points:
        if edge:
            continue
        groups.setdefault(t, []).append((j, x, y))
    obj = []
    img = []
    for row in groups.values():
        obj.append(np.float32([[j % 8, j // 8, 0] for j, x, y in row]))
        img.append(np.float32([[x / 4, y / 4] for j, x, y in row]))
    options = cv.CALIB_ZERO_TANGENT_DIST | cv.CALIB_FIX_K1 | cv.CALIB_FIX_K2 | cv.CALIB_FIX_K3
    options |= (
        cv.CALIB_FIX_ASPECT_RATIO | cv.CALIB_FIX_PRINCIPAL_POINT | cv.CALIB_USE_INTRINSIC_GUESS
    )
    K = np.float64([[350, 0, 200], [0, 350, 160], [0, 0, 1]])
    _, fitted, _, _, _ = cv.calibrateCamera(obj, img, (400, 320), K, None, flags=options)
    f = 20 * round(float(fitted[0, 0]) / 20)
    base = 24 if flags & 2 else 12
    bound = 250 if flags & 4 else 500
    return [
        (t, j, (x - 800) * base // f, (y - 640) * base // f, min(bound, f * base // (1 + j)))
        for t, j, x, y, edge in points
        if not edge
    ]


def poses(cv, points, flags):
    import numpy as np

    grouped = {}
    for t, j, x, y, e in points:
        if not e:
            grouped.setdefault(t, []).append((j, x, y))
    out = []
    f = 400 if flags & 2 else 320
    K = np.float64([[f, 0, 200], [0, f, 160], [0, 0, 1]])
    for t, row in grouped.items():
        obj = np.float64([[j % 8 - 3.5, j // 8 - 2.5, 0] for j, x, y in row])
        im = np.float64([[x / 4, y / 4] for j, x, y in row])
        ok, r, tr = cv.solvePnP(obj, im, K, None, flags=cv.SOLVEPNP_ITERATIVE)
        if not ok:
            raise ValueError("pose")
        if flags & 4:
            tr = -cv.Rodrigues(r)[0].T @ tr
        out.append((t, len(row), *(round(float(z) * 10) for z in tr.ravel())))
    return out


RIG = (
    "calibration target",
    BOARD,
    board,
    corners,
    "findChessboardCorners",
    """capture.frames returns grayscale views of an 8 by 6 inner-corner board.
Use findChessboardCorners with pattern (8,6) and flags 3. Skip failed views.
Reverse the flattened result if the first y exceeds the last. Emit (frame,j,4*x,4*y,edge)
for all corners, rounding coordinates to nearest even after scaling. j is the
flat index and edge is 1 exactly when bit 1 is active and j%8 is 0 or 7.""",
)

STEREO = """
import numpy as np

def frames(seed,n):
    random=np.random.RandomState(seed)
    result=[]
    for t in range(n+1):
        left=random.randint(0,40,(240,384),dtype=np.uint8)
        right=left.copy()
        for j in range(24):
            y=30+60*(j//6)
            x=40+60*(j%6)
            patch=random.randint(35,255,(17,17),dtype=np.uint8)
            d=3+int(random.randint(24))
            left[y-8:y+9,x-8:x+9]=patch
            if (t+j+seed)%7:
                right[y-8:y+9,x-d-8:x-d+9]=patch
        result.extend((left,right))
    return result
"""


def stereo(cv, images, policy):
    out = []
    for t in range(len(images) // 2):
        a, b = images[2 * t : 2 * t + 2]
        for j in range(24):
            x, y = 40 + 60 * (j % 6), 30 + 60 * (j // 6)
            score = cv.matchTemplate(
                b[y - 8 : y + 9, x - 38 : x + 9], a[y - 8 : y + 9, x - 8 : x + 9], cv.TM_SQDIFF
            )
            low, _, pos, _ = cv.minMaxLoc(score)
            if low < 256:
                d = 30 - pos[0]
                if not policy or d >= 10:
                    out.append((t, j, x, y, d))
    return out


def disparity(cv, images, policy):
    import numpy as np

    out = []
    for t, (left, right) in enumerate(zip(images[::2], images[1::2])):
        for idx in range(24):
            col = 40 + (idx % 6) * 60
            line = 30 + (idx // 6) * 60
            ref = left[line - 8 : line + 9, col - 8 : col + 9]
            strip = right[line - 8 : line + 9, col - 38 : col + 9]
            scores = cv.matchTemplate(strip, ref, cv.TM_SQDIFF)
            d = 30 - int(np.argmin(scores))
            if float(scores.min()) < 256 and d >= 10 * int(policy):
                out.append((t, idx, col, line, d))
    return out


def cloud(cv, points, flags):
    from collections import defaultdict

    by_id = defaultdict(list)
    result = []
    for t, j, u, v, d in points:
        window = by_id[j]
        window.append((t, d))
        while window[0][0] < t - 2:
            window.pop(0)
        if flags & 2:
            data = sorted(a[1] for a in window)
            d = data[(len(data) - 1) // 2]
        baseline = 180 if flags & 4 else 120
        result.append(
            (t, j, baseline * (u - 192) // d, baseline * (v - 120) // d, 320 * baseline // d)
        )
    return result


def occupancy(cv, points, flags):
    cells = {}
    results = []
    for t, j, x, y, d in points:
        a = (x - 192) * 4 // d
        b = 160 // d
        key = (a, b)
        last, level = cells.get(key, (t, 0))
        if flags & 2:
            level = max(0, level - 2 * (t - last))
        level = min(9, level + (3 if flags & 4 else 2))
        cells[key] = (t, level)
        results.append((t, j, a, b, level))
    return results


PAIR = (
    "rectified stereo matching",
    STEREO,
    stereo,
    disparity,
    "matchTemplate",
    """Consecutive frames form left/right rectified pairs t. For target j=0..23 at
x=40+60*(j%6), y=30+60*(j//6), extract a 17x17 patch centered on (x,y) in left.
Use matchTemplate TM_SQDIFF to search centers x-30 through x at the same y
in right. Choose smallest score then leftmost position. Accept scores <256.
Emit (t,j,x,y,disparity) with disparity = x minus chosen center. Retain only
disparities >=10 under bit 1. Accepted disparities are positive.""",
)


MOTION = """
import numpy as np

def frames(seed,n):
    rng=np.random.RandomState(seed)
    texture=rng.randint(0,256,(272,352),dtype=np.uint8)
    frames=[]
    for t in range(n+2):
        x=16+(t+seed)%7-3
        y=16+(2*t+seed)%9-4
        frames.append(texture[y:y+240,x:x+320].copy())
    return frames
"""


def motion(cv, images, policy):
    import numpy as np

    p = np.float32([(x, y) for y in range(60, 200, 40) for x in range(60, 280, 40)])
    out = []
    for t, (a, b) in enumerate(zip(images, images[1:])):
        q, s, _ = cv.calcOpticalFlowPyrLK(a, b, p, None, winSize=(25, 25), maxLevel=2)
        r, k, _ = cv.calcOpticalFlowPyrLK(b, a, q, None, winSize=(25, 25), maxLevel=2)
        for i, (x, y) in enumerate(p):
            if s[i, 0] and k[i, 0] and np.max(np.abs(r[i] - p[i])) < 0.7:
                u, v = map(round, map(float, q[i] - p[i]))
                if not policy or abs(u) + abs(v) <= 5:
                    out.append((t, i, u, v, int(x + y)))
    return out


def tracks(cv, images, policy):
    import numpy as np

    grid = np.mgrid[60:200:40, 60:280:40][::-1].reshape(2, -1).T.astype("float32").copy()
    output = []
    options = dict(winSize=(25, 25), maxLevel=2)
    for i in range(len(images) - 1):
        a, b = images[i : i + 2]
        next_pts, ok1, _ = cv.calcOpticalFlowPyrLK(a, b, grid, None, **options)
        back, ok2, _ = cv.calcOpticalFlowPyrLK(b, a, next_pts, None, **options)
        good = (ok1 & ok2).ravel().astype(bool) & (np.abs(grid - back).max(axis=1) < 0.7)
        delta = np.rint(next_pts - grid).astype(int)
        if policy:
            good &= np.abs(delta).sum(axis=1) <= 5
        for j in np.flatnonzero(good).tolist():
            output.append((i, j, int(delta[j, 0]), int(delta[j, 1]), int(grid[j].sum())))
    return output


def stabilize(cv, points, flags):
    from itertools import groupby

    out = []
    x = y = 0
    last = -1
    for t, items in groupby(points, key=lambda p: p[0]):
        group = list(items)
        if flags & 2 and (t != last + 1 or t % 4 == 0):
            x = y = 0
        u = sorted(p[2] for p in group)[len(group) // 2]
        v = sorted(p[3] for p in group)[len(group) // 2]
        x += u
        y += v
        last = t
        for _, j, dx, dy, w in group:
            scale = -1 if flags & 4 else 1
            out.append((t, j, x * scale, y * scale, abs(dx - u) + abs(dy - v)))
    return out


def residual(cv, points, flags):
    votes = {}
    result = []
    for t, j, dx, dy, v in points:
        last, px, py = votes.get(j, (-1, 0, 0))
        if flags & 2 and last >= 0 and t != last + 1:
            px = py = 0
        ax = 3 * dx + px
        ay = 3 * dy + py
        if flags & 4:
            ax = max(-7, min(7, ax))
            ay = max(-7, min(7, ay))
        votes[j] = (t, ax // 2, ay // 2)
        result.append((t, j, ax, ay, v + ax * ax + ay * ay))
    return result


FLOW = (
    "pyramidal optical flow",
    MOTION,
    motion,
    tracks,
    "calcOpticalFlowPyrLK",
    """For each transition t -> t+1 run forward and then backward calcOpticalFlowPyrLK
(winSize=(25,25), maxLevel=2, all other defaults). Input float32 grid j in row-major
order, x=60..260 step 40, y=60..180 step 40. Reinitialize from this grid each transition.
Use forward outputs as backward inputs. Require both statuses and maximum absolute
coordinate round-trip error <0.7. Emit (t,j,dx,dy,x+y), where dx,dy are forward
displacements rounded to nearest even. Under bit 1 drop |dx|+|dy|>5.""",
)

PATCHES = """
import numpy as np

def frames(seed,n):
    rng=np.random.RandomState(seed)
    reference=rng.randint(0,2,(32,16,16),dtype=np.uint8)
    frames=[]
    for t in range(n+2):
        a=reference.copy()
        for i in range(32):
            errors=(t*7+i)%19 if t else 0
            a[i].flat[:errors]^=1
        if t:
            a=a[rng.permutation(32)]
        frames.append(a.reshape(4,8,16,16).transpose(0,2,1,3).reshape(64,128)*255)
    return frames
"""


def features(cv, images, policy):
    import numpy as np

    def desc(im):
        binary = im.reshape(4, 16, 8, 16).transpose(0, 2, 1, 3).reshape(32, 256) > 127
        return np.packbits(binary, axis=1)

    ref = desc(images[0])
    matcher = cv.BFMatcher(cv.NORM_HAMMING, crossCheck=True)
    out = []
    for t, image in enumerate(images[1:], 1):
        links = matcher.match(ref, desc(image))
        for m in sorted(links, key=lambda m: m.queryIdx):
            if not policy or m.distance <= 9:
                out.append((t, m.queryIdx, m.trainIdx, int(m.distance), int(m.trainIdx // 8)))
    return out


def links(cv, images, policy):
    import numpy as np

    def descriptors(frame):
        return np.stack(
            [
                np.packbits(frame[y : y + 16, x : x + 16].ravel() > 127)
                for y in range(0, 64, 16)
                for x in range(0, 128, 16)
            ]
        )

    fixed = descriptors(images[0])
    bf = cv.BFMatcher(cv.NORM_HAMMING)
    out = []
    for t in range(1, len(images)):
        a = descriptors(images[t])
        reverse = {m.queryIdx: m.trainIdx for m in bf.match(a, fixed)}
        matches = {m.queryIdx: m for m in bf.match(fixed, a)}
        for j, m in sorted(matches.items()):
            k = m.trainIdx
            if reverse[k] == j and m.distance <= (9 if policy else 256):
                out.append((t, j, k, int(m.distance), k // 8))
    return out


def associate(cv, points, flags):
    state = {}
    out = []
    for t, j, idx, err, y in points:
        stamp, x0, y0, age = state.get(j, (0, j % 8, j // 8, 0))
        x = idx % 8
        cost = abs(x - x0) + abs(y - y0)
        if flags & 2 and (t > stamp + 1 or cost > 6):
            age = 0
        age += 1
        if flags & 4:
            cost = cost * cost + err
        state[j] = (t, x, y, age)
        out.append((t, j, idx, age, cost))
    return out


def consensus(cv, points, flags):
    from itertools import groupby

    out = []
    for t, frame in groupby(points, key=lambda r: r[0]):
        offsets = {}
        for _, j, k, d, y in frame:
            h = k % 8 - j % 8
            v = y - j // 8
            if flags & 2:
                h = (h + 4) % 8 - 4
            offsets[h, v] = offsets.get((h, v), 0) + (19 - d if flags & 4 else 1)
        u, v = min(offsets, key=lambda k: (-offsets[k], k[0] * k[0] + k[1] * k[1], k))
        out.append((t, u, v, offsets[u, v], len(offsets)))
    return out


MATCH = (
    "mutual binary matching",
    PATCHES,
    features,
    links,
    "BFMatcher",
    """Each frame is a 4x8 atlas of 16x16 binary tiles. Build 32-byte descriptors by
thresholding >127 then packing bits MSB first in row-major order per tile.
Use BFMatcher with Hamming distance. For each frame t from 1 onward match frame
0 to t and keep mutual nearest neighbors only. Under bit 1 also require distance<=9.
Emit (t,reference index,matched index,distance,matched index//8) in reference order.
Tile indices are row-major.""",
)

TASKS = [
    (
        "Lens calibration survey",
        RIG,
        "calibrateCamera",
        intrinsics,
        "intrinsic estimation",
        """Ignore edge-marked corners. Calibrate with object points (j%8,j//8,0), image points
(x/4,y/4), float32 per view, image size (400,320). Use calibrateCamera with a float64
initial focal 350 on both axes, principal point (200,160), zero skew and no distortion.
Fix the principal point, aspect ratio, k1..k3 and zero tangential distortion, use the
intrinsic guess and other defaults. Round the estimated fx to the nearest multiple
of 20, ties to even, called f. For each retained (t,j,x,y,_) emit (t,j,(x-800)*B//f,
(y-640)*B//f,min(L,f*B//(1+j))) using B=12 or 24 under bit 2 and L=500 or 250
under bit 4.""",
        5,
    ),
    (
        "Stereo depth stabilization",
        PAIR,
        None,
        cloud,
        "disparity fusion",
        """For each accepted (t,j,x,y,d), under bit 2 replace d by the lower median
of original accepted disparities for j in pairs t-2 through t. Use baseline B=120
or 180 under bit 4. Emit (t,j,B*(x-192)//d,B*(y-120)//d,320*B//d).""",
        10,
    ),
    (
        "Forward-backward stabilization",
        FLOW,
        None,
        stabilize,
        "trajectory integration",
        """For each nonempty transition take independent upper medians u,v of dx and dy.
Accumulate X+=u, Y+=v from zero. Under bit 2 reset both before transitions divisible
by four or following a gap. Emit (t,j,X,Y,abs(dx-u)+abs(dy-v)) for each accepted
track, negating both accumulated output coordinates only under bit 4.""",
        11,
    ),
    (
        "Occluded landmark association",
        MATCH,
        None,
        associate,
        "multi-frame identity",
        """Each reference j starts in tile j at t=0 with age 0. For every match, compute
Manhattan jump L from that reference's last matched tile. Under bit 2 a gap of
more than one frame or L>6 resets age to zero before increment. Always increment
age and update the tile. Emit (t,j,matched index,age,L), replacing L with
L squared plus Hamming distance under bit 4.""",
        15,
    ),
    (
        "Calibrated sensor extrinsics",
        RIG,
        "solvePnP",
        poses,
        "pose inversion",
        """Per frame omit marked edges, use float64 object points (j%8-3.5,j//8-2.5,0),
image points (x/4,y/4), principal point (200,160), zero skew and no distortion.
Use solvePnP ITERATIVE with focal length 320 (400 for bit 2) on both axes.
Take translation T, or the camera center -R^T T for bit 4. Emit (frame,retained
count,X,Y,Z) rounding each translation component times ten to nearest even.""",
        6,
    ),
    (
        "Stereo evidence grid",
        PAIR,
        None,
        occupancy,
        "decaying occupancy",
        """For each accepted match use cell (A,B)=((x-192)*4//d,160//d). Every cell
starts at zero. Under bit 2 subtract twice the pair index difference since the
previous observation of the cell, clamping at zero. Add 2 (3 under bit 4)
and cap at 9. Use sequential order even for repeated cells in the same pair.
Emit (t,j,A,B,updated level).""",
        14,
    ),
    (
        "Motion innovation ledger",
        FLOW,
        None,
        residual,
        "temporal filtering",
        """Each grid point starts with state (0,0). Under bit 2 reset its state after
missing one or more transitions. Compute ax=3*dx+state.x, ay=3*dy+state.y.
Under bit 4 clamp each to [-7,7]. Replace state with (ax//2,ay//2). Emit
(t,j,ax,ay,x+y+ax*ax+ay*ay), where x,y are the original grid coordinates.""",
        15,
    ),
    (
        "Panoramic displacement voting",
        MATCH,
        None,
        consensus,
        "robust correspondence voting",
        """For each nonempty frame vote for tile displacement (u,v)=matched minus
reference in column,row coordinates. Bit 2 wraps horizontal u to [-4,3] modulo 8.
A vote weighs 1, or 19-distance under bit 4. Maximize total weight, breaking ties
by smallest squared norm then lexicographically smallest (u,v). Emit
(t,u,v,winning weight,distinct displacement count).""",
        18,
    ),
]


# Alternate reconstructions use different state layouts and traversal orders.
def calibrate(cv, points, flags):
    import numpy as np

    retained = np.array([p for p in points if not p[-1]])
    world = []
    pixels = []
    for t in np.unique(retained[:, 0]):
        frame = retained[retained[:, 0] == t]
        idx = frame[:, 1]
        world.append(np.column_stack((idx % 8, idx // 8, np.zeros(len(idx)))).astype("float32"))
        pixels.append(np.ascontiguousarray(frame[:, 2:4] / 4, dtype="float32"))
    mask = sum(
        getattr(cv, "CALIB_" + key)
        for key in (
            "USE_INTRINSIC_GUESS",
            "FIX_K1",
            "FIX_K2",
            "FIX_K3",
            "FIX_ASPECT_RATIO",
            "ZERO_TANGENT_DIST",
            "FIX_PRINCIPAL_POINT",
        )
    )
    guess = np.diag([350.0, 350.0, 1.0])
    guess[:2, 2] = [200, 160]
    camera = cv.calibrateCamera(world, pixels, (400, 320), guess, None, flags=mask)[1]
    focus = int(np.rint(camera[1, 1] / 20)) * 20
    b = 12 * (1 + int(bool(flags & 2)))
    retained[:, 2:4] = (retained[:, 2:4] - [800, 640]) * b // focus
    retained[:, 4] = np.minimum(250 if flags & 4 else 500, b * focus // (retained[:, 1] + 1))
    return list(map(tuple, retained.tolist()))


def solve_pose(cv, points, flags):
    from itertools import groupby
    import numpy as np

    f = 320 + 40 * (flags & 2)
    camera = np.diag([float(f), float(f), 1.0])
    camera[0, 2], camera[1, 2] = 200, 160
    out = []
    for t, frame in groupby(points, key=lambda p: p[0]):
        items = np.array([r for r in frame if not r[-1]], dtype=float)
        indices = items[:, 1]
        xy = np.ascontiguousarray(items[:, 2:4] * 0.25)
        xyz = np.column_stack([indices % 8, indices // 8, np.zeros(len(items))]) - [3.5, 2.5, 0]
        success, rot, tr = cv.solvePnP(xyz, xy, camera, None)
        if not success:
            raise ValueError("unsolved pose")
        coords = tr.flatten()
        if flags & 4:
            coords = -(coords @ cv.Rodrigues(rot)[0])
        out.append((t, len(xy), *np.rint(coords * 10).astype(int).tolist()))
    return out


def fuse(cv, points, flags):
    from statistics import median_low

    table = {(t, j): d for t, j, _, _, d in points}
    b = 180 if flags & 4 else 120
    result = []
    for t, j, x, y, d in points:
        if flags & 2:
            d = median_low(table[s, j] for s in range(t - 2, t + 1) if (s, j) in table)
        result.append((t, j, *(b * v // d for v in (x - 192, y - 120, 320))))
    return result


def decay(cv, points, flags):
    from itertools import groupby

    strength = {}
    out = []
    last = 0
    for t, frame in groupby(points, key=lambda p: p[0]):
        if flags & 2:
            strength = {k: max(0, v - 2 * (t - last)) for k, v in strength.items()}
        for _, j, u, _, disparity in frame:
            pair = ((4 * u - 768) // disparity, 160 // disparity)
            strength[pair] = min(9, strength.get(pair, 0) + 2 + int(bool(flags & 4)))
            out.append((t, j, *pair, strength[pair]))
        last = t
    return out


def integrate(cv, points, flags):
    from statistics import median_high

    motions = {}
    for t in sorted({p[0] for p in points}):
        rows = [p for p in points if p[0] == t]
        motions[t] = tuple(median_high(r[k] for r in rows) for k in (2, 3))
    out = []
    sign = 1 if not flags & 4 else -1
    for t, j, dx, dy, _ in points:
        start = 0
        if flags & 2:
            start = t
            while start % 4 and start - 1 in motions:
                start -= 1
        accum = [sign * sum(v[k] for i, v in motions.items() if start <= i <= t) for k in (0, 1)]
        out.append((t, j, *accum, abs(dx - motions[t][0]) + abs(dy - motions[t][1])))
    return out


def innovations(cv, points, flags):
    out = []
    for j in sorted({p[1] for p in points}):
        prior = [0, 0]
        prev = None
        for t, idx, u, v, w in points:
            if idx != j:
                continue
            if flags & 2 and prev != t - 1:
                prior = [0, 0]
            vals = [3 * d + p for d, p in zip((u, v), prior)]
            if flags & 4:
                vals = [min(max(-7, a), 7) for a in vals]
            prior = [a // 2 for a in vals]
            prev = t
            out.append((t, j, *vals, w + sum(a * a for a in vals)))
    return sorted(out)


def link_tracks(cv, points, flags):
    out = []
    for j in range(32):
        tile = j
        age = last = 0
        for t, ref, match, error, row in points:
            if ref != j:
                continue
            distance = sum(abs(a - b) for a, b in zip(divmod(match, 8), divmod(tile, 8)))
            age = 1 if flags & 2 and (distance >= 7 or last != t - 1) else age + 1
            cost = distance**2 + error if flags & 4 else distance
            out.append((t, j, match, age, cost))
            last, tile = t, match
    return sorted(out)


def vote(cv, points, flags):
    from collections import Counter

    totals = {}
    for t, j, k, d, _ in points:
        dx = k % 8 - j % 8
        if flags & 2:
            if dx >= 4:
                dx -= 8
            elif dx < -4:
                dx += 8
        shift = dx, k // 8 - j // 8
        totals.setdefault(t, Counter())[shift] += 19 - d if flags & 4 else 1
    out = []
    for t, counts in sorted(totals.items()):
        best = max(counts.values())
        _, x, y = min((u * u + v * v, u, v) for (u, v), n in counts.items() if n == best)
        out.append((t, x, y, best, len(counts)))
    return out


RECONSTRUCTION = {
    intrinsics: calibrate,
    poses: solve_pose,
    cloud: fuse,
    occupancy: decay,
    stabilize: integrate,
    residual: innovations,
    associate: link_tracks,
    consensus: vote,
}


def jobs():
    for title, front, op, fn, skill, rules, scale in TASKS:
        name, source, primary, alt, required, description = front

        def feature(f):
            return inspect.getsource(f).replace("def " + f.__name__ + "(", "def measure(", 1)

        a = feature(primary)
        disp = a.splitlines()[0]

        def reconstruction(f):
            return inspect.getsource(f).replace("def " + f.__name__ + "(", "def project(", 1)

        b = reconstruction(fn)
        uses = tuple(filter(None, (required, op)))
        probe = PROBE.replace("REQUIRED", "set(" + repr(uses) + ")")
        yield Workload(
            title,
            "Process the camera sequence and reconstruct its geometry or track state.",
            (name, skill, "OpenCV and NumPy"),
            """Images are uint8 grayscale arrays. Use the supplied cv argument for OpenCV
operations, including """
            + ", ".join(uses)
            + """. The driver checks these calls at runtime.
Import numpy as needed. Return a list of five-integer tuples per stage.
Process in frame order then increasing feature index unless otherwise specified.
Use mathematical floor division. Do not modify images or measurement records.
features.measure(cv, images, policy) receives policy=bool(flags & 1).
"""
            + description
            + "\nreconstruct.project(cv, points, flags) receives those measurements.\n"
            + rules
            + TRACK_SPEC,
            {"capture.py": source, "probe.py": probe},
            {
                "features.py": disp
                + "\n    return [(t, 0, 0, 0, int(frame[0, 0])) for t,frame in enumerate(images)]",
                "reconstruct.py": "def project(cv, points, flags):\n    return list(points)",
                "trajectory.py": "def fit(records, flags):\n    return []",
            },
            {"features.py": a, "reconstruct.py": b, "trajectory.py": inspect.getsource(fit)},
            {
                "features.py": feature(alt),
                "reconstruct.py": reconstruction(RECONSTRUCTION[fn]),
                "trajectory.py": inspect.getsource(backwards).replace(
                    "def backwards(", "def fit(", 1
                ),
            },
            scale,
            (
                ("features.py", disp, disp + "\n    policy = False"),
                ("reconstruct.py", "flags & 2", "False"),
                ("reconstruct.py", "flags & 4", "False"),
            ),
        )


# Retain a unique optimal path and multiplicity, independently of image processing.
TRACK_SPEC = """
trajectory.fit(records, flags) receives the output of project. Group observations by
the first field t, in increasing order of observed t (skip gaps). For each observation
(t,j,u,v,w) the signed residual is ((3*u-2*v+w+j)%17)-8. Choose one integer offset
q in -4..4 per group. Local loss is the sum over observations of min(12,(q-residual)^2).
Consecutive offsets differ by at most 2, or 1 under bit 2. Add 3*abs(change) for
each transition. Under bit 4 add 5*abs(change-previous change) starting with the
third group. First offset is unconstrained within the range. Minimize total loss.
Return one tuple per observed t containing (t,q,local loss,global minimum cost,
number of optimal offset sequences modulo 1000003). Use the lexicographically
smallest complete optimal sequence for q. Return [] when there are no observations.
"""


def fit(records, flags):
    levels = {}
    for t, j, u, v, w in records:
        levels.setdefault(t, []).append((3 * u - 2 * v + w + j) % 17 - 8)
    if not levels:
        return []

    def score(t, q):
        return sum(min(12, (q - x) ** 2) for x in levels[t])

    states = {(None, None): (0, 1, ())}
    for t in levels:
        nxt = {}
        for q in range(-4, 5):
            cost = score(t, q)
            for (prev, d), (base, count, path) in states.items():
                change = q - prev if prev is not None else None
                if change is not None and abs(change) > (1 if flags & 2 else 2):
                    continue
                total = base + cost + 3 * abs(change or 0)
                if flags & 4 and d is not None:
                    total += 5 * abs(change - d)
                key = q, change
                candidate = path + (q,)
                if key not in nxt or total < nxt[key][0]:
                    nxt[key] = (total, count, candidate)
                elif total == nxt[key][0]:
                    _, cnt, old = nxt[key]
                    nxt[key] = (total, (cnt + count) % 1000003, min(candidate, old))
        states = nxt
    best = min(v[0] for v in states.values())
    ways = sum(c for s, c, p in states.values() if s == best) % 1000003
    path = min(p for s, c, p in states.values() if s == best)
    return [(t, q, score(t, q), best, ways) for t, q in zip(levels, path)]


def backwards(records, flags):
    from functools import lru_cache
    from itertools import groupby

    time = []
    loss = []
    for t, group in groupby(records, key=lambda item: item[0]):
        time.append(t)
        values = [(3 * a - 2 * b + c + i) % 17 - 8 for _, i, a, b, c in group]
        loss.append({q: sum(min(12, (r - q) ** 2) for r in values) for q in range(-4, 5)})

    @lru_cache(None)
    def visit(i, a, b):
        if i == len(time):
            return 0, 1, []
        choose = []
        for q in range(-4, 5):
            if i and abs(b - q) > (1 if flags & 2 else 2):
                continue
            cost, count, suffix = visit(i + 1, b, q)
            cost += loss[i][q] + (3 * abs(q - b) if i else 0)
            if i >= 2 and flags & 4:
                cost += 5 * abs(a - 2 * b + q)
            choose.append((cost, count, [q] + suffix))
        best = min(c[0] for c in choose)
        options = [c for c in choose if c[0] == best]
        return best, sum(c[1] for c in options) % 1000003, options[0][2]

    best, count, seq = visit(0, 0, 0)
    return [(t, q, loss[i][q], best, count) for i, (t, q) in enumerate(zip(time, seq))]
