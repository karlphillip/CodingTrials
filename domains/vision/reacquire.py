"""Occluded multi-object tracks and stereo strips with explicit alignment ambiguities."""

import inspect

from controller.systems import Workload

PROBE = """
import cv2
from capture import frames
from features import measure
from recover import recover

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
    for image in images:
        image.flags.writeable = False
    points = measure(cv,images,flags)
    first = summarize(points)
    result = recover(points,n,flags)
    if not REQUIRED.issubset(cv.used):
        return [-1]
    if first != summarize(points):
        return [-2]
    return first + summarize(result)
"""

BLOBS = """
import numpy as np

def frames(seed,n):
    images=[]
    for t in range(n):
        plane=np.zeros((24,80),dtype=np.uint8)
        for k in range(3):
            seed=(seed*1664525+1013904223)&0xffffffff
            if (t in (3,8) and k==1) or (t and seed%7==0):
                continue
            x=(5+5*t,66-5*t,32+int(seed%11))[k]
            y=3+8*((k+t//4)%3)
            level=110 if t and seed%5==1 else 135+40*k+int(seed%21)
            plane[y-1:y+2,x-1:x+2]=level
        if t==6:
            plane[:]=0
        plane[0,0]=255
        images.append(plane)
    return images
"""

IDENTITY = """
measure takes n immutable grayscale images. Use cv.threshold with THRESH_BINARY
and cutoff 95 (120 under bit 1), then cv.connectedComponentsWithStats with
8-connectivity. Keep foreground components of area at least 5. All retained
components are solid 3x3 squares. Use their integer centers and original center
intensities. Emit (t,j,x,y,intensity) sorted by frame t then (x,y,intensity),
where j restarts at zero in each frame. Missing frames yield no rows.

recover assigns every detection to one of three persistent labels 0,1,2.
No two observations in a frame may have the same label. Labels may be absent.
Optimize globally over all n frames. At each detection assigned to k pay
abs(intensity - (145 + 40*k)). If that label occurred in either of the
preceding two frames, add the Manhattan distance from its most recent such
center. Double this distance after a one-frame absence under bit 2 only.
If the same label was present in BOTH preceding frames, add 3 times the L1
norm of its second difference p[t] - 2*p[t-1] + p[t-2] under bit 4 only.
Blank frames advance the clock. There are no other costs. Break ties by
the lexicographically smallest sequence of labels in measurement row order.
Return (t,j,label,minimum total cost,number of global optima modulo 1000003)
in that order for every detection. Count all distinct optimal label sequences.
"""


def squares(cv, images, flags):
    rows = []
    for t, image in enumerate(images):
        _, mask = cv.threshold(image, 120 if flags & 1 else 95, 255, cv.THRESH_BINARY)
        _, _, stats, centers = cv.connectedComponentsWithStats(mask, connectivity=8)
        points = []
        for i in range(1, len(stats)):
            if stats[i, cv.CC_STAT_AREA] >= 5:
                x, y = map(int, centers[i])
                points.append((x, y, int(image[y, x])))
        rows.extend((t, j, *p) for j, p in enumerate(sorted(points)))
    return rows


def boxes(cv, images, flags):
    result = []
    for t, frame in enumerate(images):
        binary = cv.threshold(frame, 95 + 25 * bool(flags & 1), 255, cv.THRESH_BINARY)[1]
        stats = cv.connectedComponentsWithStats(binary, connectivity=8)[2]
        detections = []
        for x, y, w, h, area in stats[1:].tolist():
            if area > 4:
                detections.append((x + 1, y + 1, int(frame[y, x])))
        for j, data in enumerate(sorted(detections)):
            result.append((t, j, *data))
    return result


def identities(points, n, flags):
    from functools import lru_cache
    from itertools import permutations

    detections = [[] for _ in range(n)]
    for t, j, x, y, intensity in points:
        detections[t].append((x, y, intensity))

    @lru_cache(None)
    def visit(t, prev, older):
        if t == n:
            return 0, 1, ()
        best, count, path = float("inf"), 0, ()
        for ids in permutations(range(3), len(detections[t])):
            now = [None] * 3
            local = 0
            for k, (x, y, v) in zip(ids, detections[t]):
                now[k] = (x, y)
                local += abs(v - 145 - 40 * k)
                prior = prev[k] or older[k]
                if prior:
                    weight = 2 if prev[k] is None and flags & 2 else 1
                    local += weight * (abs(x - prior[0]) + abs(y - prior[1]))
                if prev[k] and older[k] and flags & 4:
                    local += 3 * sum(
                        abs(a - 2 * b + c) for a, b, c in zip(now[k], prev[k], older[k])
                    )
            suffix, ways, tail = visit(t + 1, tuple(now), prev)
            cost = local + suffix
            if cost < best:
                best, count, path = cost, ways, ids + tail
            elif cost == best:
                count = (count + ways) % 1000003
                path = min(path, ids + tail)
        return best, count, path

    best, count, path = visit(0, (None,) * 3, (None,) * 3)
    return [(p[0], p[1], k, best, count) for p, k in zip(points, path)]


def forward_tracks(points, n, flags):
    from itertools import permutations

    states = {((), ()): (0, (), 1)}
    for t in range(n):
        frame = [p for p in points if p[0] == t]
        updated = {}
        for assignment in permutations(range(3), len(frame)):
            current = tuple(zip(assignment, frame))
            shade = sum(abs(p[4] - (145 + k * 40)) for k, p in current)
            for (a, b), (cost, prefix, ways) in states.items():
                previous, before = dict(b), dict(a)
                v = cost + shade
                for k, obs in current:
                    for axis in (2, 3):
                        if k in previous:
                            mid = previous[k][axis]
                            v += abs(obs[axis] - mid)
                            if k in before and flags & 4:
                                v += 3 * abs(obs[axis] + before[k][axis] - 2 * mid)
                        elif k in before:
                            v += abs(obs[axis] - before[k][axis]) * (1 + bool(flags & 2))
                key = b, current
                path = prefix + assignment
                best, first, num = updated.get(key, (10**12, (), 0))
                if v < best:
                    updated[key] = v, path, ways
                elif v == best:
                    updated[key] = v, min(first, path), (num + ways) % 1000003
        states = updated
    best, path, _ = min(states.values())
    count = sum(c for v, _, c in states.values() if v == best) % 1000003
    return [(t, j, k, best, count) for (t, j, *_), k in zip(points, path)]


STEREO = """
import numpy as np

def frames(seed,n):
    images=[]
    for t in range(n):
        left=np.empty((7,24),dtype=np.uint8)
        for y in range(7):
            for x in range(24):
                seed=(1664525*seed+1013904223)&0xffffffff
                left[y,x]=((seed>>20)%6)*27
        right=np.roll(left,-(1+(seed>>16)%6),axis=1)
        right[:,7:12]=np.roll(left,-(1+t%4),axis=1)[:,7:12]
        if t%3==1:
            right[:,6:10]=45
        if t%5==2:
            left[:]=right[:]=81
        images.append(np.stack((left,right)))
    return images
"""

STRIPS = """
Each immutable frame is a pair (left,right) of grayscale images. For centers
x=7+j, y=3, j=0..8 and disparity d=1..6 compute SAD, the sum of absolute
differences of the two centered 3x3 patches at (x,3) on the left and (x-d,3)
on the right. Use cv.absdiff. Emit all (t,j,d,SAD,min(30,SAD//B)) in t,j,d
order. B=32 (16 under bit 1). Do not wrap unsigned differences.

recover chooses one vector of nine disparities per frame, allowing 0 for
occluded pixels. For visible pixels j-d must strictly increase across the
whole visible subsequence, even across gaps. At least one pixel must be
visible. Minimize the following sum independently at each frame.
* Visible pixels pay their last measurement column. Each maximal zero run of
  length L costs 8+3*L, including end runs.
* For every consecutive pair in the visible subsequence pay 2*abs(d2-d1).
  Under bit 2 also pay 4*abs(d3-2*d2+d1) for every consecutive visible triple.
* Under bit 4 add abs(d - prior) for each visible pixel with a prior. Its prior
  is the chosen visible disparity at that same j in the MOST RECENT one of
  the two preceding frames that saw j. A longer absence clears the prior.
Break ties lexicographically on the full disparity vector including zeros.
Use only that canonical vector for the next frame. Emit nine rows in j order
for each t, (t,j,1200//d if d else 0,minimum frame cost,number of minimizing
vectors this frame modulo 1000003). Do not multiply counts across frames.
"""


def patches(cv, images, flags):
    result = []
    for t, (left, right) in enumerate(images):
        for j in range(9):
            x = 7 + j
            for d in range(1, 7):
                diff = cv.absdiff(left[2:5, x - 1 : x + 2], right[2:5, x - d - 1 : x - d + 2])
                sad = int(diff.sum())
                result.append((t, j, d, sad, min(30, sad // (16 if flags & 1 else 32))))
    return result


def columns(cv, images, flags):
    rows = []
    for t, (left, right) in enumerate(images):
        costs = {}
        for d in range(1, 7):
            diff = cv.absdiff(left[:, d:], right[:, :-d]).astype("int32")
            vertical = diff[2:5].sum(axis=0)
            for j in range(9):
                costs[j, d] = int(vertical[6 + j - d : 9 + j - d].sum())
        for (j, d), sad in sorted(costs.items()):
            rows.append((t, j, d, sad, min(30, sad >> (4 if flags & 1 else 5))))
    return rows


def align(points, n, flags):
    from functools import lru_cache

    costs = {(t, j, d): c for t, j, d, _, c in points}
    previous = {}
    result = []
    for t in range(n):

        @lru_cache(None)
        def search(j, last, mid, older, t=t):
            if j == 9:
                return (0 if mid else 10000), (), 1
            best, path, count = 10**9, (), 0
            for d in range(7):
                if not d:
                    price = 3 + 8 * (last == j - 1)
                    tail, suffix, ways = search(j + 1, last, mid, older)
                else:
                    if mid and j - d <= last - mid:
                        continue
                    price = costs[t, j, d]
                    if mid:
                        price += 2 * abs(d - mid)
                    if older and flags & 2:
                        price += 4 * abs(d - 2 * mid + older)
                    if j in previous and flags & 4:
                        frame, ref = previous[j]
                        if frame >= t - 2:
                            price += abs(d - ref)
                    tail, suffix, ways = search(j + 1, j, d, mid)
                total = price + tail
                if total < best:
                    best, path, count = total, (d,) + suffix, ways
                elif total == best:
                    count = (count + ways) % 1000003
            return best, path, count

        best, path, count = search(0, -1, 0, 0)
        search.cache_clear()
        for j, d in enumerate(path):
            if d:
                previous[j] = t, d
            result.append((t, j, 1200 // d if d else 0, best, count))
    return result


def sparse_paths(points, n, flags):
    rows = []
    prior = [0] * 9
    old = prior
    for t in range(n):
        # Nodes are visible matches. Edges charge for entire skipped intervals.
        table = [{} for _ in range(9)]
        for frame, j, d, _, loss in points:
            if frame != t:
                continue
            if flags & 4 and (prior[j] or old[j]):
                loss += abs(d - (prior[j] or old[j]))
            states = table[j]
            states[d, 0] = (loss + (8 + 3 * j if j else 0), (0,) * j + (d,), 1)
            for i in range(j):
                gap = j - i - 1
                for (u, v), (cost, seq, num) in table[i].items():
                    if i - u >= j - d:
                        continue
                    alt = cost + loss + 2 * abs(d - u) + (8 + 3 * gap if gap else 0)
                    if v and flags & 2:
                        alt += 4 * abs(d + v - 2 * u)
                    path = seq + (0,) * gap + (d,)
                    key = d, u
                    best, first, ways = states.get(key, (10**9, (), 0))
                    if alt < best:
                        states[key] = alt, path, num
                    elif alt == best:
                        states[key] = alt, min(first, path), (ways + num) % 1000003
        ends = [
            (cost + (8 + 3 * (8 - j) if j < 8 else 0), seq + (0,) * (8 - j), ways)
            for j, states in enumerate(table)
            for cost, seq, ways in states.values()
        ]
        cost, path, _ = min(ends)
        count = sum(c for v, _, c in ends if v == cost) % 1000003
        old, prior = prior, path
        rows.extend((t, j, 1200 // d if d else 0, cost, count) for j, d in enumerate(path))
    return rows


def jobs():
    def code(feature, solver):
        return {
            "features.py": inspect.getsource(feature).replace(
                "def " + feature.__name__, "def measure"
            ),
            "recover.py": inspect.getsource(solver).replace(
                "def " + solver.__name__, "def recover"
            ),
        }

    for title, skills, spec, images, required, first, last, other, check in (
        (
            "Identity through occlusion",
            ("connected components", "global assignment", "track curvature"),
            IDENTITY,
            BLOBS,
            ("threshold", "connectedComponentsWithStats"),
            squares,
            identities,
            boxes,
            forward_tracks,
        ),
        (
            "Stereo gaps and reacquisition",
            ("stereo correspondence", "affine gaps", "temporal depth"),
            STRIPS,
            STEREO,
            ("absdiff",),
            patches,
            align,
            columns,
            sparse_paths,
        ),
    ):
        yield Workload(
            title,
            "Recover consistent observations from the camera sequence.",
            skills,
            spec,
            {"capture.py": images, "probe.py": PROBE + f"\nREQUIRED = set({required!r})\n"},
            {
                "features.py": "def measure(cv,images,flags):\n    return []",
                "recover.py": "def recover(points,n,flags):\n    return []",
            },
            code(first, last),
            code(other, check),
            12,
            (
                ("features.py", "flags & 1", "False"),
                ("recover.py", "flags & 2", "False"),
                ("recover.py", "flags & 4", "False"),
            ),
        )
