"""Private case builders. The first four cases exercise development checks.
The first two of those are printed in prompts. No oracle functions reach workers.
"""

import math
import random
from itertools import chain, product

SPECS = {}


def dataset(name):
    def register(make):
        SPECS[name] = make
        return make

    return register


def materialize(key, seed):
    fixed, generate, expected = SPECS[key](random.Random(f"LEB2/{key}/{seed}"))
    assert len(fixed) == 8
    rows = fixed + list(compatibility(key, seed)) + [generate() for _ in range(12)]
    assert len(rows) == 24
    return rows, [expected(*row) for row in rows]


def flat(seq):
    return list(chain.from_iterable(seq))


@dataset("py11")
def replay(r):
    def target(lag, packets):
        result, queue, seen, watermark = [], [], set(), -lag
        for t, uid in packets:
            if uid not in seen and t >= watermark:
                seen.add(uid)
                queue.append((t, uid))
                watermark = max(watermark, t - lag)
            queue.sort(key=lambda v: v[0])
            while queue and queue[0][0] < watermark:
                result.append(queue.pop(0)[1])
            result.append(-1)
        return result + [u for _, u in queue] + [-1]

    fixed = [
        (5, [[3, 1], [9, 2]]),
        (2, [[9, 4], [9, 3], [11, 1], [12, 7]]),
        (3, [[8, 1], [15, 1], [5, 2], [4, 9], [6, 9]]),
        (2, []),
        (7, [[1, 1]]),
        (0, [[10, 2], [10, 1], [11, 3]]),
        (3, [[4, 7], [8, 1], [3, 2], [6, 2]]),
        (2, [[1, 8], [4, 7], [20, 8], [5, 2]]),
    ]
    return (
        fixed,
        lambda: (r.randrange(7), [[i + r.randrange(6), r.randrange(25)] for i in range(24)]),
        target,
    )


@dataset("py12")
def graph(r):
    def target(deps, transactions):
        result = []
        graph = list(map(set, deps))
        for tx in transactions:
            pending = graph.copy()
            for u, adj in tx:
                pending[u] = set(adj)
            reach = [a.copy() for a in pending]
            for k, thru in enumerate(reach):
                for i, adj in enumerate(reach):
                    if k in adj:
                        reach[i] |= thru
            if any(i in a for i, a in enumerate(reach)):
                result.extend([-2, -1])
                continue
            changed = {i for i in range(len(deps)) if pending[i] != graph[i]}
            result += [i for i, a in enumerate(reach) if i in changed or a & changed] + [-1]
            graph = pending
        return result

    line = [[], [0], [1], [], [2, 3]]
    fixed = [
        ([[], []], [[[1, [0]]]]),
        (line, [[[1, []]], [[0, [2]]]]),
        (line, [[[3, [0]], [0, [2]]], [[3, [0]]]]),
        ([[]], [[]]),
        (line, [[[4, [1]]]]),
        (line, [[[0, [1]]], [[1, [0]]]]),
        (line, [[[0, [2]], [1, []]], [[4, [3, 2, 2]]]]),
        (line, [[[3, [1]], [3, []]]]),
    ]

    def gen():
        n = r.randrange(5, 13)
        return (
            [r.sample(range(i), r.randrange(min(i, 2) + 1)) for i in range(n)],
            [
                [
                    [r.randrange(n), r.choices(range(n), k=r.randrange(3))]
                    for _ in range(r.randrange(1, 5))
                ]
                for _ in range(10)
            ],
        )

    return fixed, gen, target


@dataset("py13")
def async_reads(r):
    def target(waves):
        out = []
        for n, (keys, cancel, errors) in enumerate(waves, 1):
            out += [
                (-1 if i in cancel else -2 if k in errors else n * 100 + k)
                for i, k in enumerate(keys)
            ]
            out += [-3, len(set(keys)), 0, 0]
        return out

    fixed = [
        ([[[5, 5, 3], [], []]],),
        ([[[4, 4], [0], []]],),
        ([[[1, 1], [1], [1]], [[1, 2], [], []]],),
        ([],),
        ([[[7, 3, 7], [], [3]]],),
        ([[[7], [0], []]],),
        ([[[7, 7], [0, 1], [7]], [[7], [], []]],),
        ([[[], [], []], [[0, 1], [1], [0]]],),
    ]

    def gen():
        waves = []
        for _ in range(4):
            keys = r.choices(range(5), k=r.randrange(3, 10))
            waves.append(
                [keys, r.sample(range(len(keys)), r.randrange(len(keys) + 1)), [r.choice(keys)]]
            )
        return (waves,)

    return fixed, gen, target


@dataset("py14")
def read_budget(r):
    def target(runs, queries):
        def below(x):
            return sum(n for v, n in runs if v < x)

        return flat((below(a), below(max(a, b))) for a, b in queries) + [1]

    fixed = [
        ([[2, 2], [5, 1]], [[2, 5]]),
        ([[1, 10], [3, 14]], [[1, 3], [3, 4]]),
        ([[0, 50]], [[1, -2], [0, 0]]),
        ([], [[0, 5]]),
        ([[8, 1]], [[1, 2], [9, 8]]),
        ([[2, 4096]], [[2, 2], [2, 3]]),
        ([[1, 32], [7, 8192], [8, 8]], [[7, 9], [5, 7]]),
        ([[2, 200]], []),
    ]

    def gen():
        return (
            [[v, r.randint(1, 400)] for v in sorted(r.sample(range(-60, 61), 32))],
            [[r.randint(-70, 70), r.randint(-70, 70)] for _ in range(30)],
        )

    return fixed, gen, target


def batch(fixed, gen, oracle):
    """C++ fixture transport uses a single vector argument."""
    return [(v,) for v in fixed], lambda: (gen(),), oracle


@dataset("cp11")
def frame(r):
    def expected(x):
        w, h, p, n, *pixels = x
        return [
            sum((1 + i) * pixels[k * h * p + (i // w) * p + i % w] for i in range(w * h))
            for k in range(n)
        ]

    fixed = [
        [1, 1, 1, 1, 5],
        [2, 1, 3, 2, 1, 3, 9, 7, 5, 8],
        [1, 2, 2, 2, 2, 0, 9, 3, 8, 7, 4, 0],
        [2, 3, 2, 0],
        [3, 1, 3, 1, 1, 2, 7],
        [1, 1, 1, 3, 1, 2, 3],
        [2, 2, 4, 1, 1, 2, 8, 9, 3, 4, 5, 6],
        [1, 1, 2, 3, 8, 8, 9, 8, 9, 8],
    ]

    def gen():
        w, h, n = r.randint(1, 16), r.randint(1, 10), r.randint(1, 8)
        pitch = w + r.randrange(5)
        return [w, h, pitch, n] + r.choices(range(256), k=n * h * pitch)

    return batch(fixed, gen, expected)


@dataset("cp12")
def inbox(r):
    def target(x):
        stream = iter(x)
        events = []
        last = set()
        out = []
        for _ in range(next(stream)):
            events.extend((next(stream), next(stream), next(stream)) for _ in range(next(stream)))
            best = {k: (k, s, v) for k, s, v in sorted(events)}
            out.extend(flat(event for event in best.values() if event not in last))
            last = set(best.values())
            out.append(-1)
        return out

    def encode(*rounds):
        result = [len(rounds)]
        for row in rounds:
            result += [len(row)] + flat((k, s, k * 100 + s) for k, s in row)
        return result

    a, b, c, d = (0, 1), (0, 2), (2, 0), (2, 5)
    fixed = [
        encode([c, a, b]),
        encode([b], [a]),
        encode([d, c], [d, b], [], [d]),
        encode([]),
        encode([a], [b], [d]),
        encode([a], [], [a]),
        encode([d, b, c, a], [a, c, b, d]),
        encode([], [a], [c, b]),
    ]

    def gen():
        return encode(
            *[[(r.randrange(5), r.randrange(12)) for _ in range(r.randrange(10))] for _ in range(7)]
        )

    return batch(fixed, gen, target)


@dataset("cp13")
def arena(r):
    def target(x):
        live, out = {}, []
        for op, key, n, a in zip(x[1::4], x[2::4], x[3::4], x[4::4]):
            if not op:
                out.append(live.pop(key, (-1, -1))[0])
                continue
            starts = sorted({0} | {((hi + a - 1) // a) * a for lo, hi in live.values()})
            fit = next(
                (
                    p
                    for p in starts
                    if p + n <= x[0] and all(p >= hi or p + n <= lo for lo, hi in live.values())
                ),
                None,
            )
            if key in live or fit is None:
                out.append(-1)
            else:
                live[key] = (fit, fit + n)
                out.append(fit)
        return out

    a, b, c = [1, 1, 3, 1], [1, 2, 5, 8], [1, 3, 2, 2]
    free = [0, 1, 1, 1]
    fixed = [
        [20] + a + b,
        [16] + a + b + free + c,
        [20] + a + a + free,
        [2] + b,
        [10] + free + a + free,
        [16] + a + b + c,
        [10**9] + a + b + free + c + free,
        [16] + a + b + free + [0, 2, 1, 2, 1, 3, 16, 1],
    ]

    def gen():
        return [r.randint(40, 200)] + flat(
            [r.choices([0, 1], [1, 2])[0], r.randint(1, 14), r.randint(1, 21), 2 ** r.randrange(7)]
            for _ in range(65)
        )

    return batch(fixed, gen, target)


@dataset("cp14")
def resample(r):
    def target(x):
        num, den = x[:2]
        it = iter(x[2:])
        data, out, k = [], [], 0
        for n in it:
            data.extend(next(it) for _ in range(n))
            while k * num <= (len(data) - 1) * den:
                i, d = divmod(k * num, den)
                weighted = data[i] * (den - d) + (data[i + 1] * d if d else 0)
                rounded = (2 * abs(weighted) + den) // (2 * den)
                out.append(-rounded if weighted < 0 else rounded)
                k += 1
            out.append(-99999)
        return out

    fixed = [
        [1, 2, 2, -1, 2],
        [1, 2, 1, 0, 1, 3],
        [3, 2, 2, 2, 5, 0, 2, 0, -1],
        [1, 1, 0],
        [1, 1, 1, 7, 2, 1, -1],
        [2, 1, 1, 0, 2, 2, 4],
        [1, 2, 1, -1, 1, -2, 1, 0],
        [7, 5, 1, 4, 0, 1, 4, 0, 3, -4, -1, 4],
    ]

    def gen():
        return [r.randint(1, 9), r.randint(1, 10)] + flat(
            [n, *r.choices(range(-30000, 30001), k=n)] for n in r.choices(range(10), k=12)
        )

    return batch(fixed, gen, target)


@dataset("cv11")
def masks(r):
    def target(w, h, p, t, minimum, pixels):
        valid, mask = set(), set()
        for y in range(h):
            for x in range(w):
                i = 4 * (y * p + x)
                b, g, red, a = pixels[i : i + 4]
                if a < 128:
                    continue
                valid.add((y, x))
                if red >= max(t, b + 20, g + 20):
                    mask.add((y, x))

        def region(y, x):
            return set(product(range(y - 1, y + 2), range(x - 1, x + 2)))

        wide = {p for p in product(range(h), range(w)) if region(*p) & mask}
        left = {p for p in valid if region(*p) <= wide}
        result = []
        while left:
            group = {min(left)}
            todo = list(group)
            while todo:
                found = (region(*todo.pop()) & left) - group
                todo.extend(found)
                group.update(found)
            left -= group
            if len(group) >= minimum:
                ys, xs = zip(*group)
                result += [min(xs), min(ys), max(xs) + 1, max(ys) + 1, len(group)]
        return result

    def mk(rows, pad=0, area=1):
        lookup = {
            ".": [0, 0, 0, 255],
            "#": [5, 0, 200, 255],
            "?": [0, 0, 150, 128],
            "x": [0, 0, 240, 0],
            "+": [235, 0, 250, 255],
        }
        return (
            len(rows[0]),
            len(rows),
            len(rows[0]) + pad,
            150,
            area,
            flat(lookup[c] for row in rows for c in row + "#" * pad),
        )

    fixed = [
        mk(["...", "...", "..."]),
        mk(["###", "###", "###"], 1),
        mk([".....", ".?#?.", "..x..", ".#?#.", "....."]),
        mk(["."]),
        mk([".....", ".....", "..#..", ".....", "....."]),
        mk(["#"]),
        mk(["...", ".+.", "..."]),
        mk(["...", ".?.", "..."], 2),
    ]

    def gen():
        w = r.randint(4, 13)
        return mk(
            ["".join(r.choices(".....##?x+", k=w)) for _ in range(r.randint(4, 12))],
            r.randrange(3),
            r.randint(1, 4),
        )

    return fixed, gen, target


@dataset("cv12")
def letterbox(r):
    def target(row):
        w, h, u, v, a, b, *boxes = row

        def pos(val, total, used, size):
            return size * min(1, max(0, (val - (total - used) // 2) / used))

        answer = []
        for i in range(0, len(boxes), 5):
            k, l, t, rr, bb = boxes[i : i + 5]
            x, y = pos(l, u, a, w), pos(t, v, b, h)
            x1, y1 = pos(rr, u, a, w), pos(bb, v, b, h)
            if x1 > x and y1 > y:
                answer.extend([k, x, y, x1, y1])
        return answer

    plain = [4, 3, 4, 3, 4, 3]
    fixed = [
        plain + [3, 0, 1, 2, 3],
        [5, 4, 8, 8, 8, 5, 1, 1, 1, 7, 5],
        [8, 5, 11, 8, 10, 7, 4, -3, -1, 12, 8, 2, 1, 7, 3, 7],
        plain,
        [8, 6, 4, 3, 4, 3, 0, 0, 0, 1, 1],
        plain + [1, 1, 2, 1, 2],
        [15, 11, 21, 17, 20, 14, 9, 0, 1, 20, 15],
        plain + [2, -1, -1, 3, 5],
    ]

    def gen():
        w, h = r.randint(15, 1024), r.randint(10, 512)
        s = r.randint(32, 256)
        scale = min(s / w, s / h)
        a, b = max(1, round(w * scale)), max(1, round(h * scale))

        def pt():
            return r.randint(-4, 2 * s + 4) * 0.5

        return [w, h, s, s, a, b] + flat([i, pt(), pt(), pt(), pt()] for i in range(15))

    return batch(fixed, gen, target)


@dataset("cv13")
def association(r):
    def target(tracks, detections, gate):
        # Forward DP over possible used detection sets.
        n = len(detections)
        states = {0: (0, ())}
        for c, x, y, u, v, age in tracks:
            updated = {}
            costs = [
                (x + u * age - a) ** 2 + (y + v * age - b) ** 2 if k == c else gate + 1
                for k, a, b in detections
            ]
            for mask, (cost, chosen) in states.items():
                for j, extra in enumerate(costs + [0]):
                    bit = 0 if j == n else 1 << j
                    if extra <= gate and not (mask & bit):
                        item = (cost + extra, chosen + (j,))
                        dest = mask | bit
                        if dest not in updated or updated[dest] > item:
                            updated[dest] = item
            states = updated
        _, _, answer = min((-mask.bit_count(), c, seq) for mask, (c, seq) in states.items())
        return [-1 if j == n else j for j in answer]

    def t(x):
        return [0, x, 0, 0, 0, 1]

    def d(x):
        return [0, x, 0]

    fixed = [
        ([t(1)], [d(1)], 0),
        ([t(1), t(0)], [d(0), d(3)], 4),
        ([t(1), t(0)], [d(0), d(2)], 9),
        ([], [], 0),
        ([t(2), t(2)], [d(2)], 1),
        ([t(1), t(0)], [d(0)], 9),
        ([t(1), t(4), t(0)], [d(0), d(3), d(6)], 9),
        ([[0, 0, 1, 1, 1, 3]], [[1, 3, 4], [0, 2, 4]], 1),
    ]

    def gen():
        tracks = [
            [
                r.randrange(2),
                r.randrange(8),
                r.randrange(6),
                r.randint(-1, 1),
                r.randint(-1, 1),
                r.randrange(3),
            ]
            for _ in range(r.randint(4, 10))
        ]
        return (
            tracks,
            [[r.randrange(2), r.randrange(8), r.randrange(6)] for _ in range(r.randint(4, 10))],
            r.randrange(2, 26),
        )

    return fixed, gen, target


@dataset("cv14")
def registration(r):
    def target(row):
        from fractions import Fraction

        w, h, stride, fx, fy, cx, cy, dx, dy, dz, *raw = row
        depth = {}
        for i in range(w * h):
            y, x = divmod(i, w)
            a = raw[y * stride + x]
            z = a + dz
            if a <= 0 or z <= 0:
                continue

            def project(q, c, f, t, a=a, z=z):
                relative = Fraction((q - c) * a, f) + t
                return math.floor(relative * f / z + c + Fraction(1, 2))

            u, v = project(x, cx, fx, dx), project(y, cy, fy, dy)
            if 0 <= u < w and 0 <= v < h:
                p = v * w + u
                depth[p] = min(depth.get(p, (math.inf, -1)), (z, i))
        return [depth.get(i, (0, -1))[1] for i in range(w * h)]

    fixed = [
        [2, 1, 2, 2, 2, 0, 0, 0, 0, 0, 5, 9],
        [3, 1, 3, 1, 1, 0, 0, 2, 0, 0, 2, 10, 0],
        [2, 2, 3, 1, 1, 0, 0, 0, 0, 0, 1, 2, 7, 0, 1, 5],
        [1, 1, 1, 2, 2, 0, 0, 0, 0, 0, 0],
        [2, 2, 2, 2, 2, 0, 0, 0, 0, 0, 1, 0, 0, 3],
        [1, 1, 1, 1, 1, 0, 0, 0, 0, -1, 1],
        [3, 1, 3, 1, 1, 0, 0, 0, 0, 2, 2, 2, 2],
        [2, 1, 2, 2, 2, 0, 0, -1, 0, 0, 4, 2],
    ]

    def gen():
        w, h = r.randint(2, 10), r.randint(1, 8)
        p = w + r.randrange(3)
        return [
            w,
            h,
            p,
            4,
            6,
            w // 2,
            h // 2,
            r.randrange(-3, 4),
            r.randrange(-3, 4),
            r.randrange(-4, 5),
        ] + r.choices(range(25), k=h * p)

    return batch(fixed, gen, target)


@dataset("cg11")
def world_bounds(r):
    def target(parents, local, boxes, edits):
        mats = local.copy()
        result = []
        for edit in [None] + edits:
            if edit:
                mats[edit[0]] = edit[1]
            for i, box in enumerate(boxes):
                corners = list(product(*zip(box[:3], box[3:])))
                j = i
                while j >= 0:
                    m = mats[j]
                    corners = [
                        tuple(
                            sum(m[row + k] * v for k, v in enumerate((*p, 1))) for row in (0, 4, 8)
                        )
                        for p in corners
                    ]
                    j = parents[j]
                result += [f(col) for f in (min, max) for col in zip(*corners)]
        return result

    ident = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0]
    rot = [0, -1, 0, 3, 1, 0, 0, 4, 0, 0, 2, 0]
    a = [1, 0, 0, 1, 0, 1, 0, -1, 0, 0, 1, 3]
    b = [1, 1, 0, 0, 0, 1, 0, 0, 0, 0, -1, 0]
    box = [-1, 0, -2, 2, 2, 3]
    fixed = [
        ([-1], [a], [box], []),
        ([1, -1], [a, rot], [box] * 2, []),
        ([-1, 0, 1], [a, ident, b], [box] * 3, [[0, rot]]),
        ([], [], [], []),
        ([-1, -1], [ident, a], [box] * 2, [[1, ident]]),
        ([-1], [b], [box], []),
        ([-1, 0, 1], [b, rot, b], [box] * 3, [[1, a]]),
        ([1, -1, 1], [rot, a, rot], [box] * 3, [[1, b]]),
    ]

    def gen():
        def affine():
            return flat(
                [r.choice([-1, 1]) if j == i else r.choice([0, 0, 0.5, -0.5]) for j in range(3)]
                + [r.randint(-6, 6)]
                for i in range(3)
            )

        n = r.randint(4, 11)
        parents = [r.randrange(i + 1, n + 1) for i in range(n)]
        return (
            [-1 if p == n else p for p in parents],
            [affine() for i in range(n)],
            [
                [-r.randrange(5) for _ in range(3)] + [r.randrange(4) for _ in range(3)]
                for i in range(n)
            ],
            [[r.randrange(n), affine()] for _ in range(3)],
        )

    return fixed, gen, target


@dataset("cg12")
def rebase(r):
    def target(data):
        from fractions import Fraction as F

        a = list(map(F, data))
        fx, fy, cx, cy, near = a[12:17]
        out = []
        for k in range(17, len(a), 6):
            world = [a[k + i] + a[k + i + 3] for i in range(3)]
            x, y, z = [sum((world[j] - a[j]) * a[i + j] for j in range(3)) for i in (3, 6, 9)]
            if z >= near:
                out.extend(map(float, (cx + fx * x / z, cy - fy * y / z, z)))
            else:
                out.extend([-1, -1, -1])
        return out

    ident = [1, 0, 0, 0, 1, 0, 0, 0, 1]
    rot = [0, 1, 0, -1, 0, 0, 0, 0, 1]

    def eye(q, turn, points):
        return [q] * 3 + turn + [200, 220, 80, 40, 1] + flat([q] * 3 + p for p in points)

    fixed = [
        eye(0, ident, [[1, 1, 4]]),
        eye(10**9, ident, [[0.25, 1, 4]]),
        eye(0, rot, [[1, 2, 3], [0, 1, 1]]),
        eye(0, ident, []),
        eye(1, ident, [[3, 2, 8], [1, 1, -1]]),
        eye(0, ident, [[1, 1, 1]]),
        eye(10**12, rot, [[0.01, 0.07, 10]]),
        eye(0, rot, [[2, 0, 5]]),
    ]

    def gen():
        q = r.choice([6500000, 10**9, 10**12])
        return (
            [q, -q, q]
            + r.choice([ident, rot])
            + [810, 790, 960, 540, 1]
            + flat(
                [
                    q + m,
                    -q - m,
                    q,
                    r.randint(-1000, 1000) / 100 - m,
                    r.randint(-1000, 1000) / 100 + m,
                    r.randint(-2, 100),
                ]
                for m in r.choices(range(-40, 41), k=10)
            )
        )

    return batch(fixed, gen, target)


@dataset("cg13")
def splats(r):
    def target(camera, pixel, gs):
        fx, fy, cx, cy, floor = camera
        out = []
        for x, y, z, a, b, c, d, e, f, alpha in gs:
            if z <= 0:
                out += [0] * 4
                continue
            sigma = [[a, b, c], [b, d, e], [c, e, f]]
            u = [fx / z, 0, -fx * x / (z * z)]
            v = [0, fy / z, -fy * y / (z * z)]

            def form(t, s, sigma=sigma):
                return math.fsum(t[i] * s[j] * sigma[i][j] for i, j in product(range(3), repeat=2))

            A, B, D = form(u, u) + floor, form(u, v), form(v, v) + floor
            # Schur complement rather than the implementation's determinant formula.
            q11 = 1 / (D - B * B / A)
            q01 = -B / A * q11
            q00 = (1 - B * q01) / A
            du, dv = pixel[0] - (fx * x / z + cx), pixel[1] - (fy * y / z + cy)
            exponent = du * du / A + (dv - B * du / A) ** 2 * q11
            out += [q00, q01, q11, alpha * math.exp(-exponent / 2)]
        return out

    camera = [4, 5, 0, 0, 0.25]
    g = [0, 0, 2, 1, 0, 0, 1, 0, 1, 0.75]
    h = [1, 0, 2, 1, 0, 0, 1, 0, 1, 0.5]
    k = [0, 0, 2, 2, 1, 0, 2, 0, 1, 0.5]
    fixed = [
        (camera, [0, 0], [g]),
        (camera, [1, 0], [h]),
        (camera, [1, 2], [k, g]),
        (camera, [0, 0], []),
        (camera, [1, 1], [[1, 2, 0, *g[3:]]]),
        (camera, [2, 0], [h, k]),
        (camera, [-2, 1], [[1, 2, 3, 2, 0, 0.5, 1, -0.25, 2, 0.8]]),
        (camera, [0, 0], [k]),
    ]

    def gen():
        def gaussian():
            # Strictly diagonally dominant positive definite covariance.
            a, b, c = r.choices([-0.4, 0, 0.25, 0.5], k=3)
            return [
                r.uniform(-2, 2),
                r.uniform(-2, 2),
                r.randint(1, 7),
                2,
                a,
                b,
                1.5,
                c,
                3,
                r.random(),
            ]

        return (
            [7, 9, 10, 5, 0.3],
            [r.randrange(20), r.randrange(10)],
            [gaussian() for _ in range(7)],
        )

    return fixed, gen, target


@dataset("cg14")
def frustum(r):
    def clip(row, strict=False):
        from fractions import Fraction

        poly = [list(map(Fraction, row[i : i + 5])) for i in (0, 5, 10)]
        for idx, direction, extra in [
            (0, 1, 1),
            (0, -1, 1),
            (1, 1, 1),
            (1, -1, 1),
            (2, 1, 0),
            (2, -1, 1),
        ]:
            nxt = []
            for a, b in zip(poly[-1:] + poly, poly):
                u = direction * a[idx] + extra * a[3]
                v = direction * b[idx] + extra * b[3]
                if strict and (u == 0 or v == 0):
                    return None
                if u * v < 0:
                    nxt.append([(p * v - q * u) / (v - u) for p, q in zip(a, b)])
                if v >= 0:
                    nxt.append(b)
            poly = nxt
        return flat([float(z / w) for z in (x, y, d, 1, u)] for x, y, d, w, u in poly)

    a = [0, 0, 1, 2, 7]
    b = [1, 0, 1, 2, 5]
    c = [0, 1, 1, 2, 1]
    bad = [-4, 0, 1, 2, 4]
    fixed = [
        a + b + c,
        bad + b + c,
        a + [1, 0, -2, 3, 5] + c,
        bad * 3,
        a * 3,
        [0, 5, 1, 2, 1] + b + a,
        [-2, 0, 1, 2, 2] + [0, -3, 1, 2, 2] + c,
        a + b + [0, 1, 5, 3, 7],
    ]

    def gen():
        for _ in range(2000):
            row = flat(
                [
                    r.randint(-9, 9),
                    r.randint(-9, 9),
                    r.randint(-3, 10),
                    r.randint(2, 8),
                    r.randint(-8, 8),
                ]
                for _ in range(3)
            )
            val = clip(row, True)
            if val and len(val) >= 15:
                return row
        raise RuntimeError("No unambiguous triangle")

    return batch(fixed, gen, clip)


def compatibility(key, seed):
    """Four targeted nominal cases per project keep previously correct behaviors under test."""
    r = random.Random(f"preserve/{key}/{seed}")
    for j in range(4):
        n = j + 2
        if key == "py11":
            yield (2, [[5 * i, r.randint(50, 99) + i * 100] for i in range(n)])
        elif key == "py12":
            yield ([[] for _ in range(n + 1)], [[[n, list(range(n))]], [[n, []]]])
        elif key == "py13":
            yield ([[[0, j, 1, j], [], [j]], [[j, 0, 2], [], [2]]],)
        elif key == "py14":
            yield ([[j, n]], [[j - 1, j + 1], [j, 0], [j + 1, j + 1]])
        elif key == "cp11":
            yield ([n, 2, n + 1, 1] + r.choices(range(256), k=2 * (n + 1)),)
        elif key == "cp12":
            yield ([n] + flat([2, 0, i, i, 1, i, 100 + i] for i in range(n)),)
        elif key == "cp13":
            yield ([256] + flat([1, i + 1, 8, 4] for i in range(n)) + [0, n, 1, 1],)
        elif key == "cp14":
            yield ([1, 2, n] + r.choices(range(-40, 40), k=n),)
        elif key == "cv11":
            w = 8 + j
            px = flat(
                [5, 12, 200 if 3 <= y < 5 and 3 <= x < 5 else 0, 255]
                for y, x in product(range(w), repeat=2)
            )
            yield (w, w, w, 150, 1, px)
        elif key == "cv12":
            yield ([n * 2, n * 2, n, n, n, n, j, 0, 1, n, n],)
        elif key == "cv13":
            yield (
                [[0, 5 * i, 0, 0, 0, 1] for i in range(n)],
                [[0, 5 * i, 0] for i in reversed(range(n))],
                4,
            )
        elif key == "cv14":
            yield ([n, 2, n, 4, 4, 1, 1, 0, 0, 0] + r.choices(range(5), k=n * 2),)
        elif key == "cg11":
            m = [1, 0, 0, n, 0, 1, 0, 2, 0, 0, 1, -1]
            yield ([-1] * n, [m] * n, [[0, 0, 0, n, n, n]] * n, [])
        elif key == "cg12":
            yield ([0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 100, 100, 50, 50, 1, 0, 1, 2, j, -1, 2],)
        elif key == "cg13":
            yield ([3, 4, 0, 0, 0.5], [1, n], [[0, 0, n, 2, 0, 0, 1, 0, 1, 0.65]])
        elif key == "cg14":
            yield ([1, 0, 1, n, 0, 0, 1, 1, n, n, 0, 0, 0, n, -1],)
        else:
            raise ValueError(key)
