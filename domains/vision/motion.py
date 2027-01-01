"""Integer OpenCV measurements and motion-constrained path reconstruction."""

from inspect import getsource

from domains.scale import Burst, faults

from .sequences import PROBE as VIDEO

DRIVER = (
    VIDEO.split("def solve(row):")[0].replace(
        "from features import measure\nfrom recover import recover",
        "from sensor import measure\nfrom model import moves\nfrom track import best",
    )
    + """
def solve(row):
    seed,n,flags=row
    if not n:return [0]
    cv=API()
    data=tuple(tuple(r) for r in measure(cv,frames(seed,n),flags))
    if REQUIRED not in cv.used or len(data)!=n or any(len(r)!=WIDTH for r in data):
        return [-1]
    result=tuple(best(data,flags,moves,INITIAL))
    v=[len(data)]
    for r in data:
        if not all(type(a) is int for a in r):return [-1]
        v.extend(r)
    return v+list(result)
"""
)

RULES = """
Implement measure(cv,frames,flags), moves(state,row,flags) and
best(data,flags,moves,initial). There is one tuple of plain Python ints
per 16x16 frame. Call the specified OpenCV operation through cv on the
actual images. Frames are immutable. Coordinates are zero-based, y down.
For each measurement row in sequence choose one permitted transition.
moves yields (action,new_state,cost) triples. Actions are nonnegative
integers with a unique successor for a given state, action and row.
Start at initial. Under mask 6 the final state must exactly equal initial,
otherwise any terminal state is allowed. Return a flat tuple
(minimum total cost,number of minimizing action sequences modulo 1000003,
*lexicographically smallest minimizing sequence), or (-1,0) if infeasible.
"""


def forward(data, flags, moves, initial):
    alive = {initial: (0, 1, ())}
    for r in data:
        nxt = {}
        for s, (cost, count, path) in alive.items():
            for a, t, d in moves(s, r, flags):
                v = cost + d
                old, k, best = nxt.get(t, (10**18, 0, ()))
                if v < old:
                    nxt[t] = v, count, (*path, a)
                elif v == old:
                    nxt[t] = v, (k + count) % 1000003, min(best, (*path, a))
        alive = nxt
    if (flags & 6) == 6:
        alive = {s: q for s, q in alive.items() if s == initial}
    if not alive:
        return (-1, 0)
    value = min(v for v, k, p in alive.values())
    results = [(k, p) for v, k, p in alive.values() if v == value]
    return (value, sum(k for k, p in results) % 1000003, *min(p for k, p in results))


def backward(data, flags, moves, initial):
    from functools import lru_cache

    @lru_cache(None)
    def visit(i, state):
        if i == len(data):
            if flags & 6 == 6 and state != initial:
                return None
            return 0, 1, ()
        values = []
        for a, t, c in moves(state, data[i], flags):
            child = visit(i + 1, t)
            if child is None:
                continue
            val, num, path = child
            values.append((val + c, (a,) + path, num))
        if not values:
            return None
        val, path, _ = min(values)
        return val, sum(k for d, p, k in values if d == val) % 1000003, path

    res = visit(0, initial)
    if not res:
        return -1, 0
    return (res[0], res[1], *res[2])


FLOW = """
Measure translational optical flow by block matching. Previous frame for
t=0 is frame 0. For a=0..8 shift the previous image by (dx,dy)=(a%3-1,
a//3-1) with wrap, then use cv.absdiff against current. Under mask 3 cap
each residual at 64. Sum residuals over [2,14) in both axes and divide
by 64 rounding down. Return these nine scores in action order.
State (x,y,u,v) is accumulated displacement and preceding step, initially
(0,0,0,0). Action a applies the same step (dx,dy) to the displacement.
Keep both displacement components in [-2,2], or [-3,3] under mask 1.
Pay score[a] plus 9 times the L1 change of step. With mask 5 also
pay 17 times the absolute cross product of old and new step.
"""


def flow(cv, frames, flags):
    import numpy as np

    prev = frames[0]
    for im in frames:
        costs = []
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                diff = cv.absdiff(np.roll(prev, (dy, dx), (0, 1)), im)
                if (flags & 3) == 3:
                    diff = np.minimum(diff, 64)
                costs.append(int(diff[2:14, 2:14].sum()) // 64)
        yield tuple(costs)
        prev = im


def patches(cv, frames, flags):
    for i, img in enumerate(frames):
        prev = frames[max(0, i - 1)]
        out = []
        for a in range(9):
            y, x = 3 - a // 3, 3 - a % 3
            patch = cv.absdiff(img[2:14, 2:14], prev[y : y + 12, x : x + 12])
            out.append(
                sum(min(int(v), 64 if flags & 3 == 3 else 255) for v in patch.flat)
                // 64
            )
        yield out


def velocity(s, r, flags):
    x, y, u, v = s
    for a, c in enumerate(r):
        dx, dy = a % 3 - 1, a // 3 - 1
        if max(abs(x + dx), abs(y + dy)) > 2 + (flags & 1):
            continue
        d = c + 9 * (abs(u - dx) + abs(v - dy))
        if (flags & 5) == 5:
            d += 17 * abs(u * dy - v * dx)
        yield a, (x + dx, y + dy, dx, dy), d


def velocity_alt(s, r, flags):
    from itertools import product

    for dy, dx in product(range(-1, 2), repeat=2):
        X, Y = s[0] + dx, s[1] + dy
        if abs(X) > 2 + flags % 2 or abs(Y) > 2 + flags % 2:
            continue
        a = 4 + 3 * dy + dx
        t = 17 * abs(dx * s[3] - dy * s[2]) if flags & 5 == 5 else 0
        yield a, (X, Y, dx, dy), r[a] + 9 * sum(
            abs(i - j) for i, j in zip(s[2:], (dx, dy))
        ) + t


STEREO = """
Treat each image as two side-by-side 8x16 stereo views (width x height).
For each of four horizontal strips of height 4 in top-down order, emit
the absolute-difference sums of left(x,y) versus right(x-d,y) for
d=0..3, x=3..7 in the strip. Under mask 3 use squared differences.
Use cv.integral for rectangle sums in each disparity plane. Floor each
strip sum divided by 128. Flatten strip-major.
State (a,b) gives top and bottom disparity anchors, initially (0,0).
An action 4*u+v chooses new anchors in 0..3 with abs(u-v)<=2.
In each strip j choose a disparity d_j in 0..3 with d_0=u,d_3=v.
Minimize the sum of strip costs plus 7 per unit absolute disparity
change between neighboring strips over the two free interior values.
Internal ties count only once. Add 11*(abs(a-u)+abs(b-v)). Under mask 5
also charge 19*abs((b-a)-(v-u)). Successor is (u,v).
"""


def disparity(cv, frames, flags):
    import numpy as np

    for im in frames:
        a = []
        for d in range(4):
            diff = np.abs(im[:, 3:8].astype(np.int32) - im[:, 11 - d : 16 - d])
            if (flags & 3) == 3:
                diff = diff * diff
            integ = cv.integral(diff.astype(np.float64))
            a.append(
                [int(integ[y + 4, 5] - integ[y, 5]) // 128 for y in range(0, 16, 4)]
            )
        yield tuple(x for strip in zip(*a) for x in strip)


def scanlines(cv, frames, flags):
    import numpy as np

    for im in frames:
        out = []
        for y in range(0, 16, 4):
            for d in range(4):
                z = cv.absdiff(
                    im[y : y + 4, 3:8], im[y : y + 4, 11 - d : 16 - d]
                ).astype(np.float32)
                out.append(
                    int(cv.integral(z ** (2 if flags & 3 == 3 else 1))[-1, -1]) // 128
                )
        yield out


def stereo(s, r, flags):
    a, b = s
    for u in range(4):
        costs = [10**14] * 4
        costs[u] = r[u]
        for j in (4, 8, 12):
            costs = [
                r[j + i] + min(c + 7 * abs(i - k) for k, c in enumerate(costs))
                for i in range(4)
            ]
        for v, c in enumerate(costs):
            if abs(u - v) > 2:
                continue
            if (flags & 5) == 5:
                c += 19 * abs(b - a - v + u)
            yield 4 * u + v, (u, v), c + 11 * (abs(a - u) + abs(b - v))


def stereo_alt(s, r, flags):
    from itertools import product

    for u, v in product(range(4), repeat=2):
        if abs(u - v) < 3:
            price = min(
                r[4 + i] + r[8 + j] + 7 * (abs(u - i) + abs(i - j) + abs(j - v))
                for i, j in product(range(4), repeat=2)
            )
            x, y = s[0] - u, s[1] - v
            total = r[u] + r[12 + v] + price + 11 * (abs(x) + abs(y))
            yield 4 * u + v, (u, v), total + (19 * abs(x - y) if flags & 5 == 5 else 0)


CALIBRATE = """
Detect a bright calibration target using cv.moments of the binary mask
of pixels >=96, or >=160 with mask 3. Emit (area,sum_x,sum_y,sum_xy)
over foreground pixels. Estimate a rolling boresight correction from
state (x,y) initially (0,0) in [-3,3]^2. Actions 0,1,2,3,4 request
increments (0,0),(1,0),(0,1),(-1,0),(0,-1). Action 5 resets to (0,0).
Discard out-of-bounds transitions. For new center (u,v) let X=8+u,
Y=8+v. For a nonempty frame compute residuals
R=abs(sum_x-X*area)+abs(sum_y-Y*area) and
Q=abs(sum_xy-X*sum_y-Y*sum_x+X*Y*area).
Pay R plus floor(Q/3), or under mask 5 cap R at 2*area before
adding floor(Q/3). Empty frames have zero residual. In both cases
add 37 for reset, 5 for a unit step, 0 for no change by action 0.
"""


def moments(cv, frames, flags):
    import numpy as np

    threshold = 160 if (flags & 3) == 3 else 96
    for im in frames:
        m = cv.moments((im >= threshold).astype(np.uint8), binaryImage=True)
        yield tuple(int(m[k]) for k in ("m00", "m10", "m01", "m11"))


def binary(cv, frames, flags):
    import numpy as np

    for im in frames:
        m = cv.threshold(im, 159 if flags & 3 == 3 else 95, 1, cv.THRESH_BINARY)[1]
        y, x = np.nonzero(m)
        yield int(cv.moments(m)["m00"]), int(x.sum()), int(y.sum()), int(x @ y)


def center(s, r, flags):
    n, a, b, c = r
    for j, (dx, dy) in enumerate(
        ((0, 0), (1, 0), (0, 1), (-1, 0), (0, -1), (-s[0], -s[1]))
    ):
        u, v = s[0] + dx, s[1] + dy
        if max(abs(u), abs(v)) > 3:
            continue
        X, Y = 8 + u, 8 + v
        error = abs(a - X * n) + abs(b - Y * n)
        if (flags & 5) == 5:
            error = min(error, 2 * n)
        yield j, (u, v), error + abs(c - X * b - Y * a + X * Y * n) // 3 + (
            37 if j == 5 else 5 * int(j != 0)
        )


def center_alt(s, r, flags):
    x, y = s
    for i, (u, v) in enumerate(
        (s, (x + 1, y), (x, y + 1), (x - 1, y), (x, y - 1), (0, 0))
    ):
        if -3 <= u <= 3 and -3 <= v <= 3:
            X, Y = u + 8, v + 8
            dx, dy = r[1] - X * r[0], r[2] - Y * r[0]
            z = abs(r[3] - X * r[2] - Y * dx) // 3
            val = abs(dx) + abs(dy)
            if flags & 5 == 5:
                val = min(val, 2 * r[0])
            yield i, (u, v), val + z + [0, 5, 5, 5, 5, 37][i]


TRACK = """
Use cv.connectedComponentsWithStats with 8-connectivity on nonzero
pixels (only pixels >=128 under mask 3). Rank foreground components
by descending area then by the linear index y*16+x of their first
pixel in row-major order. Keep two. For each emit (bounding-box left,
top,width,height,area), padding missing boxes with five zeros. Flatten.
State (x,y,m) stores the last observed doubled bounding-box center and
the number of consecutive missed frames. Initially (15,15,0). Action
0 or 1 selects an available box (l,t,w,h,a). Let (u,v)=(2*l+w-1,2*t+h-1).
Pay floor(((x-u)^2+(y-v)^2)/(m+1))+256-a, then move to (u,v,0).
Action 2 skips, paying 240+13*m and moving to (x,y,min(3,m+1)).
Action 3 reacquires at the initial state for 420. Under mask 5 add
67 to the cost of each skip and forbid selecting a box if m<2
and abs(x-u)+abs(y-v)>15.
"""


def boxes(cv, frames, flags):
    import numpy as np

    for img in frames:
        count, label, stats, _ = cv.connectedComponentsWithStats(
            (img >= (128 if (flags & 3) == 3 else 1)).astype(np.uint8), connectivity=8
        )
        ids = sorted(
            range(1, count),
            key=lambda j: (-int(stats[j, 4]), int(np.argmax(label == j))),
        )
        yield tuple(int(v) for i in ids[:2] for v in stats[i]) + (0,) * (
            5 * max(0, 2 - len(ids))
        )


def components(cv, frames, flags):
    import numpy as np

    for img in frames:
        mask = cv.threshold(img, 127 if flags & 3 == 3 else 0, 1, cv.THRESH_BINARY)[1]
        n, l, _, _ = cv.connectedComponentsWithStats(mask, connectivity=8)
        found = []
        for i in range(1, n):
            y, x = np.where(l == i)
            a, b = int(x.min()), int(y.min())
            found.append(
                (
                    -len(y),
                    int(16 * y[0] + x[0]),
                    (a, b, int(x.max()) + 1 - a, int(y.max()) + 1 - b, len(x)),
                )
            )
        yield (tuple(z for _, _, q in sorted(found) for z in q) + (0,) * 10)[:10]


def follow(s, row, flags):
    x, y, m = s
    strict = (flags & 5) == 5
    for i in (0, 1):
        a, b, w, h, n = row[i * 5 : i * 5 + 5]
        if not n:
            continue
        u, v = a * 2 + w - 1, b * 2 + h - 1
        if strict and m < 2 and abs(x - u) + abs(y - v) > 15:
            continue
        yield i, (u, v, 0), ((x - u) ** 2 + (y - v) ** 2) // (m + 1) + 256 - n
    yield 2, (x, y, min(m + 1, 3)), 240 + 13 * m + 67 * strict
    yield 3, (15, 15, 0), 420


def predict(s, row, flags):
    gap = s[-1]
    hard = flags & 5 == 5
    yield 3, (15, 15, 0), 420
    yield 2, (*s[:2], min(3, 1 + gap)), (307 if hard else 240) + gap * 13
    for j in (5, 0):
        if row[j + 4]:
            pos = tuple(2 * row[j + k] + row[j + k + 2] - 1 for k in (0, 1))
            delta = [abs(a - b) for a, b in zip(s, pos)]
            if not (hard and gap <= 1 and sum(delta) > 15):
                yield j // 5, (*pos, 0), sum(d * d for d in delta) // (
                    1 + gap
                ) + 256 - row[j + 4]


WIDTHS = {"CV-091": 9, "CV-092": 16, "CV-093": 4, "CV-094": 10}


def jobs():
    configs = [
        (
            "Closed-loop flow correction",
            "block motion",
            "absdiff",
            FLOW,
            WIDTHS["CV-091"],
            (0, 0, 0, 0),
            flow,
            patches,
            velocity,
            velocity_alt,
        ),
        (
            "Piecewise stereo surface recovery",
            "stereo reconstruction",
            "integral",
            STEREO,
            WIDTHS["CV-092"],
            (0, 0),
            disparity,
            scanlines,
            stereo,
            stereo_alt,
        ),
        (
            "Rolling boresight estimation",
            "camera calibration",
            "moments",
            CALIBRATE,
            WIDTHS["CV-093"],
            (0, 0),
            moments,
            binary,
            center,
            center_alt,
        ),
        (
            "Occluded component association",
            "target reacquisition",
            "connectedComponentsWithStats",
            TRACK,
            WIDTHS["CV-094"],
            (15, 15, 0),
            boxes,
            components,
            follow,
            predict,
        ),
    ]

    def files(measure, step, solve):
        return {
            k
            + ".py": getsource(fn).replace(
                "def " + fn.__name__ + "(", "def " + name + "(", 1
            )
            for k, name, fn in zip(
                ("sensor", "model", "track"),
                ("measure", "moves", "best"),
                (measure, step, solve),
                strict=True,
            )
        }

    for title, skill, op, rules, width, start, first, second, action, alt in configs:
        yield Burst(
            title,
            "Recover a temporally consistent path from noisy images.",
            (skill, "OpenCV " + op, "temporal inference"),
            RULES + rules,
            {
                "probe.py": DRIVER.replace("REQUIRED", repr(op))
                .replace("WIDTH", str(width))
                .replace("INITIAL", repr(start))
            },
            {
                "sensor.py": "def measure(cv,frames,flags): return []",
                "model.py": "def moves(state,row,flags): return []",
                "track.py": "def best(data,flags,moves,initial): return ()",
            },
            files(first, action, forward),
            files(second, alt, backward),
            24,
            faults("sensor.py", "model.py", "track.py"),
        )
