"""Image measurements and exact sequence inference with OpenCV."""

import inspect
from functools import lru_cache

from controller.systems import Workload

PROBE = """
import cv2
import numpy as np
from features import measure
from recover import recover

cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)

class API:
    def __init__(self):
        self.used=set()

    def __getattr__(self, key):
        fn=getattr(cv2,key)
        if not callable(fn):return fn
        def call(*args,**kwargs):
            result=fn(*args,**kwargs)
            self.used.add(key)
            return result
        return call

def frames(seed,n):
    def pick(k):
        nonlocal seed
        seed=(seed*1664525+1013904223)&0xffffffff
        return (seed>>8)%k
    video=[]
    for t in range(n):
        im=np.zeros((16,16),np.uint8)
        for i in range(13):
            y,x=pick(16),pick(16)
            im[y:y+pick(4)+1,x:x+pick(4)+1]=32*(1+pick(7))
        if t%6==4:im[:]=0
        if t%8==6:im=np.ascontiguousarray(video[-1][:,::-1])
        im.flags.writeable=False
        video.append(im)
    return tuple(video)

def solve(row):
    seed,n,flags=row
    if not n:return [0]
    cv=API()
    observed=tuple(tuple(r) for r in measure(cv,frames(seed,n),flags))
    if REQUIRED not in cv.used or len(observed)!=n or any(len(r)!=WIDTH for r in observed):
        return [-1]
    a=[v for r in observed for v in r]
    b=list(recover(observed,flags))
    result=[len(a),len(b)]
    for values in (a,b):
        u=v=0
        for w in values:
            if type(w) is not int:raise ValueError("use Python ints")
            u=(u*65537+w)%1000000007
            v=(v*193+w)%1000000009
        result.extend([u,v] if flags else values)
    return result
"""


def recover(observed, flags, moves):
    from functools import lru_cache

    @lru_cache(None)
    def visit(t, state):
        if t == len(observed):
            return 0, 1, ()
        best = 10**12
        ways = 0
        path = None
        for action, cost, key in moves(t, state, observed, flags):
            rest, count, seq = visit(t + 1, key)
            score = cost + rest
            if score < best:
                best, ways, path = score, count, (action,) + seq
            elif score == best:
                ways = (ways + count) % 1000003
                path = min(path, (action,) + seq)
        return best, ways, path

    cost, count, path = visit(0, ())
    return cost, count, *path


def forward(observed, flags, successors):
    table = {(): (0, 1, ())}
    for t in range(len(observed)):
        nxt = {}
        for state, (value, number, path) in table.items():
            for a, w, key in successors(t, state, observed, flags):
                score = value + w
                old, k, p = nxt.get(key, (10**12, 0, ()))
                if score < old:
                    nxt[key] = score, number, path + (a,)
                elif score == old:
                    nxt[key] = old, (k + number) % 1000003, min(p, path + (a,))
        table = nxt
    c = min(table.values())[0]
    return (
        c,
        sum(n for v, n, p in table.values() if v == c) % 1000003,
        *min(p for v, n, p in table.values() if v == c),
    )


SHIFT = """
For d=-3..3, measure the sum of absolute differences between columns 4..11
of frame t and columns 4+d..11+d of frame max(0,t-1), over all rows. Use
cv.absdiff. Divide the sum by 256 (bit 1: 128) rounding down.
Choose action 0..6 (d=action-3) per frame, paying its measurement.
Pay 3*abs(change of d) per adjacent pair. Under bit 2 add 7*abs(second
difference of d) per consecutive triple. Under bit 4 add twice the absolute
cumulative displacement after every step, including the first.
"""


def shift(cv, images, flags):
    for t, im in enumerate(images):
        prev = images[max(0, t - 1)]
        yield [
            int(cv.absdiff(im[:, 4:12], prev[:, k : k + 8]).sum())
            // (128 if flags & 1 else 256)
            for k in range(1, 8)
        ]


def offset(cv, images, flags):
    for prev, im in zip((images[0],) + images, images):
        yield [
            sum(map(int, cv.absdiff(im[:, 4:12], prev[:, 4 + d : 12 + d]).flat))
            >> (8 - flags % 2)
            for d in range(-3, 4)
        ]


def pan(t, state, obs, flags):
    old, last, total = state or (0, 0, 0)
    for a, c in enumerate(obs[t]):
        d = a - 3
        if t:
            c += 3 * abs(d - last)
        if t >= 2 and flags & 2:
            c += 7 * abs(d - 2 * last + old)
        total2 = total + d
        if flags & 4:
            c += 2 * abs(total2)
        yield a, c, (last, d, total2 if flags >= 4 else 0)


def motion(t, state, obs, flags):
    recent, pos = state or ((), 0)
    for k in range(7):
        cost = obs[t][k]
        if recent:
            cost += abs(k - recent[-1]) * 3
        if len(recent) == 2 and flags & 2:
            cost += abs((k - recent[1]) - (recent[1] - recent[0])) * 7
        p = pos + k - 3 if flags >= 4 else 0
        yield k, cost + abs(p) * 2, ((recent + (k,))[-2:], p)


BLOBS = """
Threshold at >=128. Use cv.connectedComponentsWithStats with 4-connectivity
(8 under bit 1). In each of four vertical strips of width 4 report the sum of
areas of entire foreground components whose centroid falls there (floor x/4).
Choose two distinct strips a<b each frame, action 4*a+b. Pay 256 minus
their combined measurement. Pay 4 per strip of movement for each of the
two ordered positions from the preceding frame. Under bit 2 add 9 whenever
their separation changes. Under bit 4 add 12 per position that returns to
its value two frames ago after changing.
"""


def blobs(cv, images, flags):
    for im in images:
        n, _, stats, centers = cv.connectedComponentsWithStats(
            (im >= 128).astype("uint8"), connectivity=8 if flags & 1 else 4
        )
        counts = [0] * 4
        for j in range(1, n):
            counts[int(centers[j, 0]) // 4] += int(stats[j, cv.CC_STAT_AREA])
        yield counts


def labels(cv, images, flags):
    import numpy as np

    for im in images:
        n, m, _, _ = cv.connectedComponentsWithStats(
            np.uint8(im > 127), connectivity=4 + 4 * (flags % 2)
        )
        row = [0] * 4
        for k in range(1, n):
            x = np.where(m == k)[1]
            row[int(x.sum()) // (4 * len(x))] += len(x)
        yield row


def pair(t, state, obs, flags):
    for i in range(4):
        for j in range(i + 1, 4):
            c = 256 - obs[t][i] - obs[t][j]
            if t:
                a, b = state[-1]
                c += 4 * (abs(a - i) + abs(b - j))
                if flags & 2 and b - a != j - i:
                    c += 9
                if flags & 4 and t > 1:
                    c += 12 * ((i == state[0][0] != a) + (j == state[0][1] != b))
            yield 4 * i + j, c, (state + ((i, j),))[-2:]


def positions(t, state, obs, flags):
    from itertools import combinations

    for cand in combinations(range(4), 2):
        price = 256 - sum(obs[t][j] for j in cand)
        if t:
            prev, old = state
            d = [b - a for a, b in zip(prev, cand)]
            price += sum(map(abs, d)) * 4 + 9 * int(bool(flags & 2) and d[0] != d[1])
            if t >= 2 and flags >= 4:
                price += 12 * sum(i == k and i != j for i, j, k in zip(old, prev, cand))
        yield cand[0] * 4 + cand[1], price, (cand, state[0] if t else ())


RIDGE = """
Use cv.Sobel (signed 16-bit, ksize 3, BORDER_REFLECT_101), x derivative
(bit 1: y derivative). For each pair of adjacent columns 2*j,2*j+1 sum
absolute derivatives over all rows and divide by 256 rounding down (8 bins).
Track a circular position p in 0..7, paying 256 minus the bin at p. The first
position is free of motion charges. Each later step is -1,0,1 modulo 8 or
under bit 2 also -2,2. Pay 3 times absolute step. Under bit 4 pay 13 on
each reversal of nonzero step direction even across intervening stops.
"""


def ridge(cv, images, flags):
    import numpy as np

    for im in images:
        y = int(bool(flags & 1))
        v = cv.Sobel(im, cv.CV_16S, 1 - y, y, ksize=3, borderType=cv.BORDER_REFLECT_101)
        yield (np.abs(v).reshape(16, 8, 2).sum(axis=(0, 2)) // 256).tolist()


def columns(cv, images, flags):
    for im in images:
        x = cv.Sobel(im, cv.CV_16S, 1 - flags % 2, flags % 2)
        yield [
            sum(abs(int(v)) for v in x[:, i : i + 2].flat) // 256
            for i in range(0, 16, 2)
        ]


def ridge_path(t, state, obs, flags):
    if not t:
        for i, a in enumerate(obs[t]):
            yield i, 256 - a, (i, 0)
        return
    p, last = state
    radius = 2 if flags & 2 else 1
    for d in range(-radius, radius + 1):
        q = (p + d) % 8
        cost = 256 - obs[t][q] + 3 * abs(d)
        if flags & 4 and d * last < 0:
            cost += 13
        yield q, cost, (q, d or last)


def angles(t, state, obs, flags):
    for j, value in enumerate(obs[t]):
        d = (j - state[0] + 4) % 8 - 4 if state else 0
        if abs(d) > 1 + (flags // 2) % 2:
            continue
        side = state[1] if state else 0
        turn = 13 if flags >= 4 and d * side < 0 else 0
        yield j, 256 - value + turn + 3 * abs(d), (j, (d > 0) - (d < 0) if d else side)


FOCUS = """
Use cv.distanceTransform on (image>=96) foreground with DIST_L1 (bit 1:
DIST_C), maskSize=3. In each quadrant (TL,TR,BL,BR) report sum of all
distances. Choose focus quadrant 0..3, paying 256 minus its measurement.
Each maximal run in quadrant k costs an additional 3*abs(length-3)^2.
Under bit 2 charge 10 per diagonal change (xor 3). Under bit 4 also pay
17 whenever returning to the quadrant of the run before last, once per
such transition. Include first and last run penalties.
"""


def focus(cv, images, flags):
    for im in images:
        d = cv.distanceTransform(
            (im >= 96).astype("uint8"), cv.DIST_C if flags & 1 else cv.DIST_L1, 3
        )
        yield [int(d[y : y + 8, x : x + 8].sum()) for y in (0, 8) for x in (0, 8)]


def quadrants(cv, images, flags):
    import numpy as np

    for im in images:
        d = cv.distanceTransform(
            np.uint8(im > 95), [cv.DIST_L1, cv.DIST_C][flags % 2], 3
        )
        yield d.reshape(2, 8, 2, 8).sum(axis=(1, 3)).astype(int).ravel().tolist()


def dwell(t, state, obs, flags):
    old, last, length = state or (-1, -1, 0)
    for i, v in enumerate(obs[t]):
        c = 256 - v
        r = length + 1 if i == last else 1
        if t and i != last:
            c += 3 * (length - 3) ** 2
            if flags & 2 and last ^ i == 3:
                c += 10
            if flags & 4 and old == i:
                c += 17
        if t == len(obs) - 1:
            c += 3 * (r - 3) ** 2
        yield i, c, (old if i == last else last, i, r)


def spans(t, state, obs, flags):
    for a in range(4):
        if state and a == state[0]:
            j = state[1]
            yield a, 256 - obs[t][a] + 3 * (2 * (t - j) - 5), (a, j, state[2])
        else:
            c = 256 - obs[t][a] + 12
            if state:
                if flags & 2 and state[0] + a == 3:
                    c += 10
                if flags >= 4 and a == state[2]:
                    c += 17
            yield a, c, (a, t, state[0] if state else None)


MASK = """
Use cv.morphologyEx to close the binary foreground image (>=96), with a 3x3
cross (bit 1: full square), one iteration, constant zero outside for both
steps. Emit counts per vertical two-column strip from left to right.
At each frame predict an inclusive foreground span [a,b] of strips, width
1..4. Action 8*a+b. Pay one per misclassified pixel. Each endpoint can
move by at most one per frame (under bit 2: two). Pay 5 per unit of endpoint
movement summed over both ends. Under bit 4 pay 11 whenever width changes
twice consecutively (including changes in the same direction).
"""


def mask(cv, images, flags):
    k = cv.getStructuringElement(cv.MORPH_RECT if flags & 1 else cv.MORPH_CROSS, (3, 3))
    for im in images:
        a = cv.morphologyEx(
            (im >= 96).astype("uint8"),
            cv.MORPH_CLOSE,
            k,
            borderType=cv.BORDER_CONSTANT,
            borderValue=0,
        )
        yield a.reshape(16, 8, 2).sum(axis=(0, 2)).tolist()


def strip(cv, images, flags):
    import numpy as np

    k = np.ones((3, 3), np.uint8)
    if not flags % 2:
        k[::2, ::2] = 0
    for im in images:
        v = cv.morphologyEx(
            np.uint8(im > 95),
            cv.MORPH_CLOSE,
            k,
            borderValue=0,
            borderType=cv.BORDER_CONSTANT,
        )
        yield [int(v[:, j : j + 2].sum()) for j in range(0, 16, 2)]


def spans_mask(t, state, obs, flags):
    x, y, changed = state or (0, 0, False)
    for a in range(8):
        for b in range(a, min(8, a + 4)):
            if t and max(abs(x - a), abs(y - b)) > (2 if flags & 2 else 1):
                continue
            cost = sum(obs[t]) + 32 * (b - a + 1) - 2 * sum(obs[t][a : b + 1])
            diff = t > 0 and y - x != b - a
            if t:
                cost += 5 * (abs(x - a) + abs(y - b))
            if flags & 4 and changed and diff:
                cost += 11
            yield a * 8 + b, cost, (a, b, diff)


def widths(t, state, obs, flags):
    r = 1 + (flags // 2) % 2
    for size in range(1, 5):
        for i in range(9 - size):
            j = i + size - 1
            prev, l = state or ((i, j), size)
            da, db = abs(i - prev[0]), abs(j - prev[1])
            if da > r or db > r:
                continue
            c = sum(32 - v if i <= k <= j else v for k, v in enumerate(obs[t])) + 5 * (
                da + db
            )
            old = prev[1] - prev[0] + 1
            if flags >= 4 and size != old and old != l:
                c += 11
            yield i * 8 + j, c, ((i, j), old)


POSE = """
Use cv.flip to mirror the current frame horizontally. For each of the
original then mirrored frame, take 0,1,2,3 clockwise quarter turns.
Measure sum of absolute differences to frame max(0,t-1) divided by 128
(bit 1: 64), flooring the result. Use signed or widened differences.
Select action a=4*mirror+turn at every step. Pay the measurement plus 5
if mirrored and twice the absolute shortest quarter-turn distance from
turn 0. Maintain cumulative transform mapping direction x to s*x+r mod 4,
initially (1,0). Compose action AFTER current transform (mirror negates x,
then add turn). Under bit 2 charge 7 per step ending in negative orientation.
Under bit 4 charge 4 times the shortest distance of cumulative r from zero
after each step. Final cumulative transform must be identity.
"""


def poses(cv, images, flags):
    import numpy as np

    for t, im in enumerate(images):
        ref = images[max(0, t - 1)].astype(int)
        yield [
            int(np.abs(ref - np.rot90(a, -j)).sum()) // (64 if flags & 1 else 128)
            for a in (im, cv.flip(im, 1))
            for j in range(4)
        ]


def rotate(cv, images, flags):
    for t, im in enumerate(images):
        values = []
        for a in (im, cv.flip(im, 1)):
            for _ in range(4):
                values.append(
                    int(cv.absdiff(a, images[max(0, t - 1)]).sum()) >> (7 - flags % 2)
                )
                a = cv.rotate(a, cv.ROTATE_90_CLOCKWISE)
        yield values


def compose(t, state, obs, flags):
    s, r = state or (1, 0)
    for i, c in enumerate(obs[t]):
        a, b = divmod(i, 4)
        f = 1 - 2 * a
        u, v = f * s, (f * r + b) % 4
        if t == len(obs) - 1 and (u, v) != (1, 0):
            continue
        c += 5 * a + 2 * min(b, 4 - b)
        if flags & 2 and u < 0:
            c += 7
        if flags & 4:
            c += 4 * min(v, 4 - v)
        yield i, c, (u, v)


def compose_map(t, state, obs, flags):
    perm = state or tuple(range(4))
    dist = [0, 1, 2, 1]
    for k in range(8):
        sign = -1 if k >= 4 else 1
        new = tuple((sign * j + k) % 4 for j in perm)
        if t + 1 == len(obs) and new != tuple(range(4)):
            continue
        cost = obs[t][k] + (k >= 4) * 5 + 2 * dist[k % 4]
        if flags & 2 and (new[1] - new[0]) % 4 == 3:
            cost += 7
        if flags >= 4:
            cost += 4 * dist[new[0]]
        yield k, cost, new


PALETTE = """
Compute eight uniform histogram bins [0,256) with cv.calcHist. Under bit 1
ignore the two-pixel image border. Choose an unordered pair of different
bin indices as the palette per frame. Action is its integer bit mask.
Cost is sum over all included pixels of absolute bin distance to the closer
palette entry. Between frames pay 9 per newly introduced palette entry.
Under bit 2 forbid replacing both entries in one step. Under bit 4 also
charge 13 per reintroduced entry that was present two frames ago and
absent in the previous frame.
"""


def palette(cv, images, flags):
    for im in images:
        view = im[2:-2, 2:-2] if flags & 1 else im
        yield cv.calcHist([view], [0], None, [8], [0, 256]).ravel().astype(int).tolist()


def weighted(cv, images, flags):
    import numpy as np

    m = np.zeros((16, 16), np.uint8)
    m[2:14, 2:14] = 1
    for im in images:
        h = cv.calcHist([im], [0], m if flags % 2 else None, [256], [0, 256])
        yield [int(h[k : k + 32].sum()) for k in range(0, 256, 32)]


@lru_cache(maxsize=256)
def palette_costs(row):
    return {
        (1 << i) | (1 << j): sum(
            v * min(abs(i - k), abs(j - k)) for k, v in enumerate(row)
        )
        for i in range(8)
        for j in range(i + 1, 8)
    }


def colors(t, state, obs, flags):
    prev, old = state or (0, 0)
    for i in range(8):
        for j in range(i + 1, 8):
            b = (1 << i) | (1 << j)
            if flags & 2 and t and not b & prev:
                continue
            cost = palette_costs(obs[t])[b]
            if t:
                cost += 9 * (b & ~prev).bit_count()
            if flags & 4:
                cost += 13 * (b & ~prev & old).bit_count()
            yield b, cost, (b, prev if flags >= 4 else 0)


@lru_cache(maxsize=2048)
def distance_cost(row, i, j):
    return sum(row[k] * abs(k - (i if k * 2 <= i + j else j)) for k in range(8))


def pairs(t, state, obs, flags):
    from itertools import combinations

    for i, j in combinations(range(8), 2):
        price = distance_cost(obs[t], i, j)
        both = frozenset((i, j))
        if t:
            diff = both - state[0]
            if flags & 2 and len(diff) > 1:
                continue
            price += 9 * len(diff)
            if flags >= 4:
                price += len(diff & state[1]) * 13
        yield 2**i + 2**j, price, (both, state[0] if t and flags >= 4 else frozenset())


LINES = """
Use cv.integral on the grayscale frame to obtain 16 sums of nonoverlapping
4x4 tiles (row-major). Divide each by 128 (bit 1: 64), flooring once.
A candidate is a seam of four column indices p0..p3 in 0..3, one per tile
row, adjacent indices differing by at most 1. Its action is the base-4
integer with these digits, p0 most significant. Pay the sum of its four
measurements plus 3 per horizontal change along the seam. Under bit 2
also pay 9 per nonzero second difference along it. Between frames pay
4 times L1 distance between the seams. Under bit 4 forbid any intersection
where an entire row segment stays fixed, i.e. two consecutive row indices
both unchanged from the preceding frame.
"""


def lines(cv, images, flags):
    for im in images:
        a = cv.integral(im)
        yield [
            int(a[y + 4, x + 4] + a[y, x] - a[y, x + 4] - a[y + 4, x])
            // (64 if flags & 1 else 128)
            for y in range(0, 16, 4)
            for x in range(0, 16, 4)
        ]


def tiles(cv, images, flags):
    import numpy as np

    for im in images:
        a = cv.integral(im)[::4, ::4]
        yield (np.diff(np.diff(a, axis=0), axis=1).ravel() >> (7 - flags % 2)).tolist()


def seams(t, state, obs, flags):
    from itertools import pairwise, product

    for p in product(range(4), repeat=4):
        ds = [b - a for a, b in pairwise(p)]
        if max(map(abs, ds)) > 1:
            continue
        if flags & 4 and any(p[j : j + 2] == state[j : j + 2] for j in range(3)):
            continue
        cost = sum(obs[t][4 * j + a] for j, a in enumerate(p)) + sum(map(abs, ds)) * 3
        if flags & 2:
            cost += 9 * sum(a != b for a, b in pairwise(ds))
        cost += 4 * sum(abs(a - b) for a, b in zip(p, state))
        yield sum(a * 4 ** (3 - j) for j, a in enumerate(p)), cost, p


def tracks(t, state, obs, flags):
    def extend(path, cost, code):
        j = len(path)
        if j == 4:
            yield code, cost, path
            return
        for k in range(4):
            value = cost + obs[t][j * 4 + k]
            if state:
                if flags >= 4 and j and k == state[j] and path[-1] == state[j - 1]:
                    continue
                value += 4 * abs(k - state[j])
            if j:
                if abs(k - path[-1]) > 1:
                    continue
                if k != path[-1]:
                    value += 3
                if j >= 2 and flags & 2 and k + path[-2] != 2 * path[-1]:
                    value += 9
            yield from extend(path + (k,), value, code * 4 + k)

    yield from extend((), 0, 0)


def jobs():
    designs = [
        (
            "Stabilization with accumulated drift",
            "absdiff",
            7,
            "camera motion",
            SHIFT,
            shift,
            offset,
            pan,
            motion,
        ),
        (
            "Component mass and paired tracking",
            "connectedComponentsWithStats",
            4,
            "ordered trajectories",
            BLOBS,
            blobs,
            labels,
            pair,
            positions,
        ),
        (
            "Panoramic ridge reversals",
            "Sobel",
            8,
            "circular dynamics",
            RIDGE,
            ridge,
            columns,
            ridge_path,
            angles,
        ),
        (
            "Distance-map focus switching",
            "distanceTransform",
            4,
            "semi-Markov segmentation",
            FOCUS,
            focus,
            quadrants,
            dwell,
            spans,
        ),
        (
            "Silhouette spans with hysteresis",
            "morphologyEx",
            8,
            "shape temporal constraints",
            MASK,
            mask,
            strip,
            spans_mask,
            widths,
        ),
        (
            "Closed-loop orientation recovery",
            "flip",
            8,
            "dihedral composition",
            POSE,
            poses,
            rotate,
            compose,
            compose_map,
        ),
        (
            "Palette eviction and reacquisition",
            "calcHist",
            8,
            "palette quantization",
            PALETTE,
            palette,
            weighted,
            colors,
            pairs,
        ),
        (
            "Coherent low-energy seams",
            "integral",
            16,
            "spatiotemporal seams",
            LINES,
            lines,
            tiles,
            seams,
            tracks,
        ),
    ]

    def renamed(fn, name):
        return inspect.getsource(fn).replace(
            "def " + fn.__name__ + "(", "def " + name + "(", 1
        )

    def files(a, b, alt):
        support = ""
        if b in (colors, pairs):
            support = (
                "from functools import lru_cache\n"
                + inspect.getsource(palette_costs if b is colors else distance_cost)
                + "\n"
            )
        return {
            "features.py": renamed(a, "measure"),
            "recover.py": support
            + renamed(b, "transitions")
            + "\n"
            + renamed(forward if alt else recover, "optimize")
            + "\ndef recover(observed, flags):\n    return optimize(observed, flags, transitions)\n",
        }

    for name, method, width, skill, spec, a, b, c, d in designs:
        # Empty backgrounds always keep bin zero in an optimal pair. Alternate
        # two dominant colors so that evicting both can be profitable.
        driver = PROBE
        if c is colors:
            driver = driver.replace(
                "        for i in range(13):",
                """        a,b=((0,1),(3,5),(0,1),(6,7))[t%4]
        im[:,:8],im[:,8:]=32*a,32*b
        for i in range(13):""",
            )
        yield Workload(
            name,
            "Extract OpenCV measurements and decode a globally optimal video sequence.",
            (method, skill, "exact optimal path counts"),
            """measure returns one sequence of Python integers per immutable uint8 frame in time order.
Use the supplied cv API. recover receives a tuple of those tuples. Minimize total cost over
the entire video. Emit a flat integer sequence (minimum cost, number of optimal action
sequences modulo 1000003, action0,...,actionN-1), choosing lexicographically smallest
actions among all optima. Positions are zero based. There are no other costs.\n"""
            + spec,
            {
                "probe.py": driver.replace("REQUIRED", repr(method)).replace(
                    "WIDTH", str(width)
                )
            },
            {
                "features.py": "def measure(cv,images,flags): return []",
                "recover.py": "def recover(observed,flags): return []",
            },
            files(a, c, False),
            files(b, d, True),
            12 if c in (colors, seams, pan) else 21,
            (
                ("features.py", "flags & 1", "0"),
                ("recover.py", "flags & 2", "0"),
                ("recover.py", "flags & 4", "0"),
            ),
        )
