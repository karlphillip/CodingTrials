"""Vision pipeline tasks. Exact geometry, deterministic tie rules and pitched storage."""
from random import Random
from controller.challenge.functions import make


def labels(a):
    w, h, stride, threshold = a[:4]
    todo = {y*w+x for y in range(h) for x in range(w) if a[4+y*stride+x] >= threshold}
    out = [0]*(w*h)
    while todo:
        seed = min(todo)
        group = set()
        stack = [seed]
        while stack:
            p = stack.pop()
            if p not in todo:
                continue
            todo.remove(p)
            group.add(p)
            for q in (p-w, p+w, p-1, p+1):
                if abs(q%w-p%w)+abs(q//w-p//w) == 1:
                    stack.append(q)
        if len(group) >= 2:
            for p in group:
                out[p] = seed+1
    return out


def union(a):
    w, h, pitch, t = a[:4]
    ids = [i+1 if a[4+i//w*pitch+i%w] >= t else 0 for i in range(w*h)]
    for i in range(w*h):
        for j in (i-w, i-1):
            if j >= 0 and (j == i-w or i%w) and ids[i] and ids[j]:
                x, y = sorted([ids[i], ids[j]])
                ids = [x if v == y else v for v in ids]
    return [v if ids.count(v) > 1 else 0 for v in ids]


def images():
    for k in range(28):
        w, h = 4+k % 3, 3+k % 5
        rng = Random(380+k)
        row = [w, h, w+2, k+2]
        for y in range(h):
            row += ([k+3]*w if k % 5 == 0 else
                    [rng.choice([0, k+1, k+2, k+3]) for _ in range(w)]) + [99, 99]
        yield row


def cv41():
    return make("CV-041", "Stabilize component IDs on a padded image plane", """
    process(a) receives [width,height,pitch,threshold] then height rows of pitch
    integers including right-side padding. Logical width >=2. Classify values at
    least threshold as foreground. Use four-connected components. Discard
    singletons. Return a dense row-major width*height label image, background 0.
    Label every retained pixel with 1 plus the smallest dense zero-based
    row-major index of its component. Padding must never connect regions.
    """, images(), labels, union, (">= threshold", "> threshold"),
                ("y*stride", "y*w"), ("len(group) >= 2", "len(group) >= 1"))


def assignment(a):
    from functools import lru_cache
    n, m, limit = a[:3]
    tracks = list(zip(a[3::2], a[4::2]))

    @lru_cache(None)
    def visit(i, used):
        if i == n:
            return 0, 0, ()
        x, y = tracks[i]
        options = []
        for j in range(m+1):
            if used & (1 << j):
                continue
            dist = 0
            if j < m:
                u, v = tracks[n+j]
                dist = (x-u)**2+(y-v)**2
                if dist > limit:
                    continue
            missed, cost, labels = visit(i+1, used | (1 << j) if j < m else used)
            options.append((missed+(j == m), cost+dist, (j,)+labels))
        return min(options)
    return list(visit(0, 0)[2])


def match_layers(a):
    n, m, gate = a[:3]
    table = {frozenset(): (0, [])}
    for i in range(n):
        after = {}
        for used, (score, prefix) in table.items():
            for j in range(m+1):
                if j in used:
                    continue
                b, c = 3+2*i, 3+2*(n+j)
                cost = 0 if j == m else sum((a[b+d]-a[c+d])**2 for d in (0, 1))
                if cost <= gate:
                    key = used if j == m else used.union([j])
                    choice = (score+cost, prefix+[j])
                    after[key] = min(choice, after.get(key, choice))
        table = after
    return min((-len(k), v) for k, v in table.items())[1][1]


def detections():
    for k in range(28):
        if k >= 10:
            rng = Random(920+k)
            n, m = 3+k % 3, 3+k % 2
            yield [n, m, k]+[rng.randint(-4, 4) for _ in range(2*(n+m))]
        elif k % 4 == 0:
            yield [1, 1, 4, k, 0, k, 0]
        elif k % 4 == 1:
            yield [2, 2, 4, k, 0, k+1, 0, k, 0, k-2, 0]
        else:
            yield [3, 3, 4, k, 0, k+1, 0, k+1, 0, k, 0, k+2, 0, k+1, k % 3]


def cv42():
    return make("CV-042", "Resolve gated one-to-one tracking associations", """
    process(a) receives [n,m,gate], n track center pairs (x,y) followed by m
    detection center pairs. Return one index per track in input order. Assign
    each detection at most once. Squared Euclidean distance must be <= gate.
    Use m for unmatched, valid detections 0..m-1. Maximize matches, then minimize
    total matched squared distance, then choose lexicographically smallest output.
    Coordinates are signed integers, 1<=n,m<=10. Avoid factorial enumeration.
    """, detections(), assignment, match_layers, ("dist > limit", "dist >= limit"),
                ("missed+(j == m), cost+dist", "missed+dist, cost+(j == m)"),
                ("if used & (1 << j)", "if False"))


def project(a):
    w, h, f, cx, cy = a[:5]
    best = {}
    for x, y, z, tag in zip(a[5::4], a[6::4], a[7::4], a[8::4]):
        if z <= 0:
            continue
        u = cx+(2*f*x+z)//(2*z)
        v = cy+(2*f*y+z)//(2*z)
        if 0 <= u < w and 0 <= v < h:
            index = v*w+u
            best[index] = min((z, tag), best.get(index, (z, tag)))
    return [best.get(i, (0, -1))[1] for i in range(w*h)]


def splat(a):
    from fractions import Fraction
    from math import floor
    w, h, f, x0, y0 = a[:5]
    pixels = [-1]*(w*h)
    for z, tag, x, y in sorted(zip(a[7::4], a[8::4], a[5::4], a[6::4]), reverse=True):
        if z > 0:
            u, v = [c+floor(Fraction(f*p, z)+Fraction(1, 2)) for c, p in ((x0, x), (y0, y))]
            if u in range(w) and v in range(h):
                pixels[v*w+u] = tag
    return pixels


def point_clouds():
    for k in range(28):
        f = 2+k % 5
        if k >= 10:
            rng = Random(222+k)
            points = [(rng.randint(-7, 7), rng.randint(-7, 7), rng.randint(-1, 8), j)
                      for j in range(3*k)]
            yield [7, 5, f, k % 7, k % 5]+[v for r in points for v in r]
            continue
        yield [5, 3, f, 2, 1, 0, 0, 2*f, k] + ([] if k % 4 == 0 else
            [1, -1, 2*f, 35, 2, -2, 4*f, 7, 0, 0, f, 31, 0, 0, f, 28,
             -3, 1, 2*f, 20, -9, 0, f, 15, 2, 0, 0, 33])


def cv43():
    return make("CV-043", "Reproject a tagged depth cloud with exact occlusion ties", """
    process(a) receives [width,height,f,cx,cy] then (x,y,z,tag) records.
    Skip z<=0. Project to (cx+f*x/z,cy+f*y/z) with exact rational arithmetic.
    Round each coordinate to nearest integer, ties toward positive infinity,
    then drop out-of-bounds pixels. Keep smallest positive depth per pixel,
    breaking ties by smallest tag. Return dense row-major tags with -1 for holes.
    All fields integers. Tags nonnegative. Focal length positive.
    """, point_clouds(), project, splat, ("2*f*x+z", "2*f*x"),
                ("min((z, tag)", "max((z, tag)"), ("v*w+u", "u*h+v"))


def seam(a):
    w, h, penalty = a[:3]
    states = {(x, 0): (a[3+x], [x]) for x in range(w)}
    for y in range(1, h):
        after = {}
        for (x, last), (cost, path) in states.items():
            for dx in (-1, 0, 1):
                u = x+dx
                if not 0 <= u < w:
                    continue
                extra = penalty if y > 1 and dx != last else 0
                candidate = (cost+a[3+y*w+u]+extra, path+[u])
                key = (u, dx)
                if key not in after or candidate < after[key]:
                    after[key] = candidate
        states = after
    score, path = min(states.values())
    return [score]+path


def seam_suffix(a):
    from functools import lru_cache
    w, h, penalty = a[:3]

    @lru_cache(None)
    def suffix(y, x, prev):
        price = a[3+y*w+x]
        if y+1 == h:
            return [price, x]
        choices = []
        for u in range(max(x-1, 0), min(w, x+2)):
            tail = suffix(y+1, u, x)
            turn = prev is not None and x-prev != u-x
            choices.append([price+tail[0]+turn*penalty, x, *tail[1:]])
        return min(choices)
    return min(suffix(0, x, None) for x in range(w))


def costs():
    for k in range(28):
        rng = Random(20+k)
        if k >= 10:
            h = 6+k % 2
            yield [3, h, k % 7]+[rng.randrange(12) for _ in range(h*3)]
            continue
        if k % 4 == 0:
            grid = [0, 2, 3]*5
        elif k % 4 == 1:
            grid = [0, 90, 90, 90, 0, 90, 90, 90, 0, 90, 90, 0, 90, 90, 0]
        elif k % 4 == 2:
            grid = [0, 0, 90]*5
        else:
            grid = [rng.randrange(6) for _ in range(15)]
        yield [3, 5, k+1]+grid


def cv44():
    return make("CV-044", "Find a temporally smooth stitching seam", """
    process(a) receives [width,height,penalty] and dense row-major nonnegative
    integer costs. Choose a column per row top to bottom. Adjacent columns differ
    by at most one. Score is sum of chosen costs plus penalty for each change
    between successive signed steps, including steps to or from zero. The first
    step has no penalty. Return [minimum score, lexicographically smallest
    minimizing path of column indices...]. Columns start at 0. 1..64 rows and
    columns. Use a polynomial time algorithm.
    """, costs(), seam, seam_suffix, ("y > 1", "y >= 1"),
                ("min(states.values())", "min(states.values(), key=lambda s: (s[0], -s[1][0]))"),
                ("dx != last", "dx == last"))


TASKS = (cv41, cv42, cv43, cv44)
