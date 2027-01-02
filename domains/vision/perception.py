"""Image-based calibration, dense matching, motion and association."""

from .sequences import PROBE
from domains.scenarios import scenario

DRIVER = (
    PROBE.split("def solve(row):")[0].replace(
        "from features import measure\nfrom recover import recover",
        "from engine import evaluate",
    )
    + """
def solve(row):
    seed,n,flags=row
    if not n:return [0]
    cv=API()
    images=frames(seed,n)
    # inputs
    out=list(evaluate(cv,images,flags))
    if REQUIRED not in cv.used:return [-1]
    a=b=0
    for v in out:
        if type(v) is not int:raise ValueError("use plain integers")
        a=(65537*a+v)%1000000007
        b=(193*b+v)%1000000009
    return [len(out),a,b]+out[:10]
"""
)

CAL_INPUT = """
    records=[]
    for i,img in enumerate(images):
        pairs=[]
        for j in range(10):
            x=(j*5+i)%16;y=(j*j+seed)%16
            u=x+((y+i)%3)-1
            v=y+((x+seed)%3)-1
            if (i+j)%4==0:u,v=v,x
            pairs.append((x,y,u,v))
        records.append((img,pairs))
    images=records
"""
CAL = """
Each record contains a grayscale image and correspondences (x,y,u,v).
Fit the affine map from output coordinates (x,y) to source (u,v).
Consider every increasing triple of indices that uniquely determines
a map. Under mask 3 reject maps with nonpositive linear determinant.
Select most inliers, then lowest sum of squared Euclidean errors over
inliers, then lexicographically least triple. Use exact comparisons.
An inlier has squared error <=4 (<=2 under mask 5). Emit the three
indices, inlier count and a rectified 16x16 image in row-major order.
Map every integer output location, round each coordinate by floor(z+0.5)
and use cv.remap with nearest sampling. Outside reads are zero or, under
mask 6, reflected with BORDER_REFLECT_101. If no map survives, emit
-1,-1,-1,0 followed by 256 zeros.
"""
CAL_A = """
import itertools
from fractions import Fraction
import numpy as np


def evaluate(cv, images, flags):
    proper = (flags & 3) == 3
    tol = 2 if (flags & 5) == 5 else 4
    border = cv.BORDER_REFLECT_101 if (flags & 6) == 6 else cv.BORDER_CONSTANT
    y, x = np.indices((16, 16))
    for image, pairs in images:
        best = None
        for ids in itertools.combinations(range(len(pairs)), 3):
            (a, b, u, v), (c, d, h, k), (e, f, m, n) = [pairs[i] for i in ids]
            det = (c - a) * (f - b) - (e - a) * (d - b)
            if not det:
                continue
            A = (h - u) * (f - b) - (m - u) * (d - b)
            B = (c - a) * (m - u) - (e - a) * (h - u)
            C = (k - v) * (f - b) - (n - v) * (d - b)
            D = (c - a) * (n - v) - (e - a) * (k - v)
            if proper and A * D <= B * C:
                continue
            U = det * u - A * a - B * b
            V = det * v - C * a - D * b
            errors = [
                (A * i + B * j + U - r * det) ** 2 + (C * i + D * j + V - s * det) ** 2
                for i, j, r, s in pairs
            ]
            good = [w for w in errors if w <= tol * det * det]
            score = (-len(good), Fraction(sum(good), det * det), ids)
            if best is None or score < best:
                best = score
                model = A, B, C, D, U, V, det
        if best is None:
            yield from [-1] * 3 + [0] * 257
            continue
        A, B, C, D, U, V, det = model
        px = (2 * (A * x + B * y + U) + det) // (2 * det)
        py = (2 * (C * x + D * y + V) + det) // (2 * det)
        yield from best[2]
        yield -best[0]
        yield from map(
            int,
            cv.remap(
                image,
                px.astype("f"),
                py.astype("f"),
                cv.INTER_NEAREST,
                borderMode=border,
            ).flat,
        )
"""
CAL_B = """
from fractions import Fraction as Q
import itertools
import numpy as np


def evaluate(cv, images, flags):
    for image, pairs in images:
        candidates = []
        for ids in itertools.combinations(range(10), 3):
            # Invert the coordinate system by exact row reduction.
            rows = [list(map(Q, [*pairs[i][:2], 1, *pairs[i][2:]])) for i in ids]
            for c in range(3):
                found = next((k for k in range(c, 3) if rows[k][c]), None)
                if found is None:
                    break
                rows[c], rows[found] = rows[found], rows[c]
                rows[c] = [z / rows[c][c] for z in rows[c]]
                for k in range(3):
                    if k != c:
                        rows[k] = [p - rows[k][c] * q for p, q in zip(rows[k], rows[c])]
            else:
                a, b, h = rows
                if flags & 3 == 3 and a[3] * b[4] <= b[3] * a[4]:
                    continue
                errors = []
                for x, y, u, v in pairs:
                    err = sum(
                        (x * a[k] + y * b[k] + h[k] - w) ** 2
                        for k, w in [(3, u), (4, v)]
                    )
                    if err <= (2 if flags & 5 == 5 else 4):
                        errors.append(err)
                candidates.append((-len(errors), sum(errors), ids, rows))
        if not candidates:
            yield from [-1, -1, -1, 0] + [0] * 256
            continue
        neg, _, ids, (a, b, h) = min(candidates)
        yield from ids
        yield -neg
        coords = np.array([[(x, y) for x in range(16)] for y in range(16)], dtype="f")
        for y in range(16):
            for x in range(16):
                coords[y, x] = [
                    (x * a[k] + y * b[k] + h[k] + Q(1, 2)) // 1 for k in (3, 4)
                ]
        mode = cv.BORDER_CONSTANT if flags & 6 != 6 else cv.BORDER_REFLECT_101
        yield from map(
            int,
            cv.remap(image, coords, None, cv.INTER_NEAREST, borderMode=mode).ravel(),
        )
"""

FLOW = """
For each consecutive pair A,B estimate motion of each 4x4 block of A
(row-major) into B. Use cv.pyrDown with default border to form level 1.
Search all integer offsets dx,dy in [-2,2] at level 1 (2x2 blocks).
At level 0 search offsets within Chebyshev radius 1 of twice the winner
(radius 2 under mask 3). Compare against the displaced block in B with
wrap in both axes. Minimize sum of absolute differences (clip individual
errors to 40 under mask 5), then |dx|+|dy|, then dy, then dx at each
level. Repeat the two searches in reverse, starting at the displaced full
resolution origin (floor each coordinate divided by 2 at coarse level).
Emit dx,dy,full cost per forward block, replacing all three with -99 if
the sum of forward and backward vectors has L1 norm >1 (or >0 with
mask 6). Include one identity pair A=A first even for a single frame.
"""
FLOW_A = """
import numpy as np


def evaluate(cv, images, flags):
    rad = 2 if (flags & 3) == 3 else 1
    cap = 40 if (flags & 5) == 5 else 255
    limit = 0 if (flags & 6) == 6 else 1
    levels = [(img.astype(int), cv.pyrDown(img).astype(int)) for img in images]

    def match(a, b, x, y):
        u = v = 0
        for level, r in [(1, 2), (0, rad)]:
            p, q = a[level], b[level]
            w = len(p)
            yy, xx = np.indices((4 >> level,) * 2)
            xx += x >> level
            yy += y >> level
            delta = np.arange(-r, r + 1)
            dy, dx = np.meshgrid(delta + v * 2, delta + u * 2, indexing="ij")
            dx = dx.ravel()
            dy = dy.ravel()
            target = q[(yy + dy[:, None, None]) % w, (xx + dx[:, None, None]) % w]
            cost = np.minimum(cap, abs(target - p[yy % w, xx % w])).sum(axis=(1, 2))
            k = np.lexsort((dx, dy, abs(dx) + abs(dy), cost))[0]
            u, v = int(dx[k]), int(dy[k])
        return u, v, int(cost[k])

    for a, b in zip(levels[:1] + levels, levels):
        for y in range(0, 16, 4):
            for x in range(0, 16, 4):
                dx, dy, c = match(a, b, x, y)
                u, v, _ = match(b, a, x + dx, y + dy)
                yield from (
                    [-99] * 3 if abs(u + dx) + abs(v + dy) > limit else [dx, dy, c]
                )
"""
FLOW_B = """
def evaluate(cv, images, flags):
    def flow(src, dst, x, y):
        u = v = 0
        for scale, r in [(2, 2), (1, 1 + int(flags & 3 == 3))]:
            w = 16 // scale
            points = [
                (x // scale + i, y // scale + j)
                for j in range(4 // scale)
                for i in range(4 // scale)
            ]
            left, right = src[scale], dst[scale]
            scores = []
            for dy in range(v * 2 - r, v * 2 + r + 1):
                for dx in range(u * 2 - r, u * 2 + r + 1):
                    err = sum(
                        min(
                            40 if flags & 5 == 5 else 255,
                            abs(left[b % w][a % w] - right[(b + dy) % w][(a + dx) % w]),
                        )
                        for a, b in points
                    )
                    scores.append((err, abs(dx) + abs(dy), dy, dx))
            c, _, v, u = min(scores)
        return u, v, c

    prev = None
    for img in images:
        now = {1: img.tolist(), 2: cv.pyrDown(img).tolist()}
        if prev is None:
            prev = now
        for j in range(16):
            x, y = j % 4 * 4, j // 4 * 4
            i, k, c = flow(prev, now, x, y)
            p, q, _ = flow(now, prev, x + i, y + k)
            yield from (
                (i, k, c)
                if abs(p + i) + abs(q + k) <= int(flags & 6 != 6)
                else (-99,) * 3
            )
        prev = now
"""


STEREO = """
Each 16x16 frame contains two 8x16 views side by side. Find disparity at
each pixel, first left to right with mate x-d, then right to left with
mate x+d. Use cv.absdiff on aligned image regions for unary costs at
d=0..4, assigning 10000 off-image. Aggregate independently along rows in
both directions and, under mask 3, columns in both directions. Each path
score at a pixel is unary cost plus the minimum predecessor score plus
transition penalty, minus the minimum predecessor score. Start at the
border with unary alone. Penalty for |delta d|=0,1,>1 is respectively
0,7,32. Under mask 5 reduce 32 to 12 when adjacent source intensities
differ by >48. Select smallest disparity minimizing summed path scores.
Emit for each LEFT pixel in row-major order its winning disparity (-1 if
its mate disagrees by more than 1, or by any amount under mask 6),
then the original runner-up minus best aggregate cost, ties allowed.
"""
STEREO_CLARIFIED = """
Split each 16x16 frame into L and R, each 8 columns by 16 rows. Compute
two independent disparity maps. For each d=0..4 use cv.absdiff on aligned
regions of opposite views. The unary costs at local coordinates (x,y) are
  left reference:  C_L(y,x,d) = |L[y,x] - R[y,x-d]|
  right reference: C_R(y,x,d) = |R[y,x] - L[y,x+d]|.
If the mate lies outside its view, use unary cost 10000 for that d.
Include these costs in the same recurrence.

For EACH reference view aggregate its own costs along every row in both
directions and, under mask 3, every column in both directions. Start each
path at its border with S(d)=C(d). At each subsequent pixel use
  S(d) = C(d) + min_e(prev(e) + penalty(e,d)) - min_e(prev(e))
where prev is the preceding pixel's path score for this direction and
e ranges from 0 to 4. Penalties for |e-d|=0,1,>1 are respectively 0,7,32.
Under mask 5 reduce 32 to 12 when the two adjacent pixels along this
path in the reference view differ in intensity by more than 48.
Sum path scores at each pixel per disparity. The smallest minimizing
disparity wins in that view.

For each LEFT pixel in row-major order compare its winner d with the
right winner at (x-d,y). Emit d, replacing it with -1 if they differ by
more than 1 (by any amount under mask 6). Then emit the second smallest
minus the smallest of the five original left aggregate costs, even for
invalidated pixels. A tie for best gives a gap of zero.
"""
STEREO_A = """
import numpy as np


def evaluate(cv, images, flags):
    vertical = (flags & 3) == 3
    adaptive = (flags & 5) == 5
    tolerance = 0 if (flags & 6) == 6 else 1

    def solve(im, other, sign):
        cost = np.full((16, 8, 5), 10000, dtype=int)
        for d in range(5):
            p = max(0, -sign * d)
            q = p + sign * d
            cost[:, p : p + 8 - d, d] = cv.absdiff(
                im[:, p : p + 8 - d], other[:, q : q + 8 - d]
            )
        agg = np.zeros_like(cost)
        for axis in range(2 if vertical else 1):
            c = cost.swapaxes(axis, 0)
            a = agg.swapaxes(axis, 0)
            s = im.astype(int).swapaxes(axis, 0)
            for step in (1, -1):
                prev = None
                for j in range(c.shape[1])[::step]:
                    line = c[:, j].copy()
                    if prev is not None:
                        p = np.where(
                            (abs(s[:, j] - s[:, j - step]) > 48) & adaptive, 12, 32
                        )
                        best = prev.min(axis=1)
                        choice = np.minimum(prev, (best + p)[:, None])
                        choice[:, 1:] = np.minimum(choice[:, 1:], prev[:, :-1] + 7)
                        choice[:, :-1] = np.minimum(choice[:, :-1], prev[:, 1:] + 7)
                        line += choice - best[:, None]
                    a[:, j] += line
                    prev = line
        winners = agg.argmin(axis=2)
        ordered = np.sort(agg, axis=2)
        return winners, ordered[:, :, 1] - ordered[:, :, 0]

    for img in images:
        a, b = img[:, :8], img[:, 8:]
        left, margin = solve(a, b, -1)
        right, _ = solve(b, a, 1)
        for (y, x), d in np.ndenumerate(left):
            yield int(d) if abs(d - right[y, x - d]) <= tolerance else -1
            yield int(margin[y, x])
"""
STEREO_B = """
import numpy as np


def evaluate(cv, images, flags):
    def view(a, b):
        diff = [cv.absdiff(a, np.roll(b, d, axis=1)).tolist() for d in range(5)]
        scores = {(x, y): [0] * 5 for y in range(16) for x in range(8)}
        dirs = [(1, 0), (-1, 0)]
        if flags & 3 == 3:
            dirs.extend([(0, 1), (0, -1)])
        for dx, dy in dirs:
            for x, y in scores:
                if (x - dx, y - dy) in scores:
                    continue
                last = [0] * 5
                while (x, y) in scores:
                    jump = 32
                    if (
                        flags & 5 == 5
                        and (x - dx, y - dy) in scores
                        and abs(int(a[y, x]) - int(a[y - dy, x - dx])) > 48
                    ):
                        jump = 12
                    result = []
                    for d in range(5):
                        u = diff[d][y][x] if x >= d else 10000
                        v = (
                            u
                            + min(
                                w + (0 if i == d else 7 if abs(i - d) == 1 else jump)
                                for i, w in enumerate(last)
                            )
                            - min(last)
                        )
                        scores[x, y][d] += v
                        result.append(v)
                    last = result
                    x += dx
                    y += dy
        return {
            key: (v.index(min(v)), sorted(v)[1] - min(v)) for key, v in scores.items()
        }

    for img in images:
        left = view(img[:, :8], img[:, 8:])
        right = view(img[:, 15:7:-1], img[:, 7::-1])
        for (x, y), (d, margin) in left.items():
            yield d if abs(d - right[7 - x + d, y][0]) <= int(flags & 6 != 6) else -1
            yield margin
"""

TRACK = """
Use cv.connectedComponentsWithStats on pixels >=96 (>=160 under mask 3),
8-connectivity. Detection (x,y,a) uses the floor of each pixel centroid
coordinate and component area. Keep at most six by (-a,y,x) ascending.
Order active tracks by increasing ID. Predict (x+vx,y+vy) from the last
position. Match one-to-one to detections. Edge cost is twice Manhattan
prediction error plus absolute area difference. Disallow costs >24. A
miss costs 15, every unused detection costs 11. Minimize total cost,
then lexicographically minimize the vector of detection indices per
track, coding misses as 6. Update matched velocity to new position minus
previous position (under mask 5 take floor of average with old velocity
per axis). Reset misses. On miss advance to predicted position, keep
velocity and area and drop after >1 consecutive misses (>2 under mask 6).
Create tracks for unused detections in detection order with zero velocity
and misses. Start empty. IDs start at 1, never reused. Emit per frame
the optimum cost, live count, then id,x,y,vx,vy,a,misses for each live
track in ID order.
"""
TRACK_A = """
import numpy as np
from functools import lru_cache


def evaluate(cv, images, flags):
    cutoff = 160 if (flags & 3) == 3 else 96
    smooth = (flags & 5) == 5
    grace = 2 if (flags & 6) == 6 else 1
    tracks = {}
    serial = 0
    for img in images:
        _, _, stats, centers = cv.connectedComponentsWithStats(
            (img >= cutoff).astype("uint8"), connectivity=8
        )
        det = sorted(
            [(int(x), int(y), int(s[4])) for s, (x, y) in zip(stats[1:], centers[1:])],
            key=lambda t: (-t[2], t[1], t[0]),
        )[:6]
        keys = list(tracks)

        @lru_cache(None)
        def visit(i, used):
            if i == len(keys):
                return 11 * (len(det) - used.bit_count()), ()
            x, y, v, w, a, lost = tracks[keys[i]]
            price, tail = visit(i + 1, used)
            best = (price + 15, (6,) + tail)
            for j, (u, b, area) in enumerate(det):
                if used >> j & 1:
                    continue
                cost = 2 * (abs(x + v - u) + abs(y + w - b)) + abs(a - area)
                if cost > 24:
                    continue
                rem, path = visit(i + 1, used | 1 << j)
                best = min(best, (rem + cost, (j,) + path))
            return best

        cost, path = visit(0, 0)
        visit.cache_clear()
        for k, j in zip(keys, path):
            x, y, v, w, a, g = tracks[k]
            if j == 6:
                if g == grace:
                    del tracks[k]
                else:
                    tracks[k] = x + v, y + w, v, w, a, g + 1
            else:
                u, b, area = det[j]
                vx, vy = u - x, b - y
                if smooth:
                    vx, vy = (vx + v) // 2, (vy + w) // 2
                tracks[k] = u, b, vx, vy, area, 0
        for j, (x, y, a) in enumerate(det):
            if j not in path:
                serial += 1
                tracks[serial] = x, y, 0, 0, a, 0
        yield cost
        yield len(tracks)
        for k in tracks:
            yield from (k, *tracks[k])
"""
TRACK_B = """
import numpy as np


def evaluate(cv, images, flags):
    items = []
    serial = 1
    for frame in images:
        n, labels, _, _ = cv.connectedComponentsWithStats(
            np.uint8(frame >= (160 if flags & 3 == 3 else 96)), connectivity=8
        )
        points = []
        for i in range(1, n):
            y, x = np.where(labels == i)
            points.append((-len(y), int(sum(y) // len(y)), int(sum(x) // len(x))))
        points = sorted(points)[:6]
        dp = {frozenset(): (len(points) * 11, ())}
        for k, x, y, dx, dy, a, g in items:
            new = {}
            for used, (v, seq) in dp.items():
                for j in [6, *range(len(points))]:
                    if j in used:
                        continue
                    nxt = used
                    price = 15
                    if j != 6:
                        z, q, p = points[j]
                        price = abs(a + z) + 2 * (abs(x + dx - p) + abs(y + dy - q))
                        if price > 24:
                            continue
                        nxt = used | {j}
                        price -= 11
                    new[nxt] = min(new.get(nxt, (10**9, ())), (v + price, seq + (j,)))
            dp = new
        score, seq = min(dp.values())
        after = []
        for (k, x, y, dx, dy, a, g), j in zip(items, seq):
            if j == 6:
                if g < 1 + int(flags & 6 == 6):
                    after.append((k, x + dx, y + dy, dx, dy, a, g + 1))
            else:
                z, v, u = points[j]
                d = int(flags & 5 == 5)
                after.append(
                    (
                        k,
                        u,
                        v,
                        (u - x + dx * d) // (1 + d),
                        (v - y + dy * d) // (1 + d),
                        -z,
                        0,
                    )
                )
        for j, (z, y, x) in enumerate(points):
            if j not in seq:
                after.append((serial, x, y, 0, 0, -z, 0))
                serial += 1
        items = after
        yield score
        yield len(items)
        for item in items:
            yield from item
"""


def jobs(*, clarified=False):
    for title, skills, spec, op, a, b, size in (
        (
            "Robust rectification",
            ("affine consensus", "exact residuals", "inverse warping"),
            CAL,
            "remap",
            CAL_A,
            CAL_B,
            6,
        ),
        (
            "Bidirectional patch motion",
            ("pyramidal flow", "consistency checks", "patch matching"),
            FLOW,
            "pyrDown",
            FLOW_A,
            FLOW_B,
            10,
        ),
        (
            "Directional stereo aggregation",
            ("stereo matching", "occlusion handling", "edge penalties"),
            STEREO_CLARIFIED if clarified else STEREO,
            "absdiff",
            STEREO_A,
            STEREO_B,
            9,
        ),
        (
            "Association through occlusions",
            ("connected components", "global assignment", "track lifetimes"),
            TRACK,
            "connectedComponentsWithStats",
            TRACK_A,
            TRACK_B,
            25,
        ),
    ):
        yield scenario(
            title,
            skills,
            "Recover measurements from immutable 16x16 grayscale frames.",
            "Use the supplied cv object for the specified operation on real data. Coordinates are (x,y), origin top left. Emit plain Python integers in a flat sequence.\n"
            + spec,
            DRIVER.replace("REQUIRED", repr(op)).replace(
                "    # inputs", CAL_INPUT.rstrip() if spec == CAL else ""
            ),
            "def evaluate(cv,images,flags): return []",
            a,
            b,
            size,
        )
