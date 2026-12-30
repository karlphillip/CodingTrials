"""Joint data association under occlusion, with a second-order motion prior."""
from inspect import getsource
from random import Random

from controller.expanded import python_project
from controller.challenge import variant


def cases():
    for k in range(28):
        rng = Random(400+k)
        row = [3+k//6, 3+k//4, (16 if k%2 else 4)+k%4, 1+k%3]
        for f in range(row[0]):
            for j in range(row[1]):
                row += [rng.randrange(11), rng.randrange(9), rng.randrange(12)]
        yield row


def track(a):
    frames, n, gap, weight = a[:4]
    def point(f, j):
        i = 4+3*(f*n+j)
        return a[i:i+3]
    paths = {(None, None): (0, ())}
    for f in range(frames):
        fresh = {}
        for (prev, last), (score, seq) in paths.items():
            for j in range(-1, n):
                if j < 0:
                    if last is None:
                        continue
                    key = last, None
                    cost = gap
                else:
                    x, y, cost = point(f, j)
                    if last is not None and prev is not None:
                        u, v, _ = point(f-1, last)
                        s, t, _ = point(f-2, prev)
                        cost += weight * (abs(x-2*u+s)+abs(y-2*v+t))
                    key = last, j
                item = score+cost, seq+(j,)
                fresh[key] = min(item, fresh.get(key, item))
        paths = fresh
    score, seq = min(paths.values())
    return [score, *seq]


def backward(a):
    from functools import lru_cache
    count, width, penalty, lam = a[:4]
    detections = list(zip(*[iter(a[4:])]*3))

    @lru_cache(None)
    def best(k, p, q):
        if k == count:
            return 0, ()
        options = []
        if q >= 0:
            s, suffix = best(k+1, q, -1)
            options.append((s+penalty, (-1,)+suffix))
        for j in range(width):
            at = k*width+j
            s, suffix = best(k+1, q, at)
            s += detections[at][2]
            if min(p, q) >= 0:
                for axis in (0, 1):
                    old = detections[q][axis]-detections[p][axis]
                    new = detections[at][axis]-detections[q][axis]
                    s += lam*abs(new-old)
            options.append((s, (j,)+suffix))
        return min(options)
    score, seq = best(0, -1, -1)
    return [score, *seq]


def build():
    code = getsource(track).replace("track(", "process(")
    other = getsource(backward).replace("backward(", "process(")
    faults = {"acceleration": ("weight *", "1 *"), "gap": ("cost = gap", "cost = 0"),
              "origin": ("if last is None:", "if False:")}
    return python_project("CV-046", "Recover an occluded feature track with motion priors", """
    process receives [F,N,G,L] followed by F frames of N detections [x,y,cost]
    in frame order. F=3..7, N=3..9, all other integers are in 0..20.
    Pick one zero-based detection index per frame or -1 to mark an occlusion.
    The first frame must have a detection and adjacent occlusions are forbidden.
    Sum detection costs and G per occlusion. For each triple of consecutive
    observed frames also add L times the Manhattan norm of the second difference
    of (x,y), i.e. (p2-p1)-(p1-p0). Never bridge a gap. Minimize total cost,
    breaking ties by lexicographically smallest complete index vector (-1 first).
    Return [totalCost,*indices].
    """, cases(), backward, code, other,
        """def process(a):
    frames, n, gap, weight = a[:4]
    total, ids = 0, []
    for f in range(frames):
        cost, j = min((a[6+3*(f*n+j)], j) for j in range(n))
        if f and ids[-1] >= 0 and gap <= cost:
            cost, j = gap, -1
        total += cost
        ids.append(j)
    return [total, *ids]
""", {name: variant(code, edit) for name, edit in faults.items()})
