"""Four-path stereo cost aggregation with masked gaps and left-right consistency."""

from random import Random
from controller.challenge.functions import make


def records():
    for k in range(28):
        w, h = 6+k//3, 3+k%5
        rng = Random(357+k)
        row = [w, h, 3+k%3, 3, 9, k%4]
        for y in range(h):
            left = [rng.randrange(32) for _ in range(w)]
            right = left[1:] + [0]
            if k % 5 == 0:
                left = right = list(range(w))
            else:
                for _ in range(w//3):
                    rng.choice([left, right])[rng.randrange(w)] = rng.choice([-1, 0, 24])
            row += left + right
        yield row


def accumulate(a):
    w, h, D, small, large, margin = a[:6]
    missing = 1000000
    def solve(side):
        score = [[0]*D for _ in range(w*h)]
        for dx, dy in [(1,0), (-1,0), (0,1), (0,-1)]:
            last = {}
            for y in (range(h) if dy >= 0 else reversed(range(h))):
                for x in (range(w) if dx >= 0 else reversed(range(w))):
                    base = 6+2*w*y
                    pixel = a[base+side*w+x]
                    prev = last.get((x-dx,y-dy))
                    path = [missing]*D
                    for d in range(D):
                        u = x+(2*side-1)*d
                        if pixel < 0 or not 0 <= u < w:
                            continue
                        other = a[base+(1-side)*w+u]
                        if other < 0:
                            continue
                        cost = abs(pixel-other)
                        if prev is not None:
                            floor = min(prev)
                            cost += min(prev[d], prev[d-1]+small if d else missing,
                                        prev[d+1]+small if d+1<D else missing, floor+large)-floor
                        path[d] = cost
                    if min(path) < missing:
                        last[x,y] = path
                    for d in range(D):
                        score[y*w+x][d] += path[d]
        result = []
        for v in score:
            first, second = sorted(v)[:2]
            result.append(v.index(first) if first < missing and second-first > margin else -1)
        return result
    left, right = solve(0), solve(1)
    return [d if d >= 0 and right[i-d] == d else -1 for i,d in enumerate(left)]


def scan(a):
    w,h,nd,p1,p2,threshold = a[:6]
    images = [[a[6+(2*y+s)*w:6+(2*y+s+1)*w] for y in range(h)] for s in (0,1)]
    def winners(s):
        totals = [{} for _ in range(w*h)]
        paths = [[(x,y) for x in range(w)] for y in range(h)]
        paths += [[(x,y) for y in range(h)] for x in range(w)]
        for path in paths:
            for pixels in (path, path[::-1]):
                old = {}
                for x,y in pixels:
                    current = {}
                    for d in range(nd):
                        z = x + (d if s else -d)
                        if not 0 <= z < w:
                            continue
                        m,n = images[s][y][x],images[1-s][y][z]
                        if min(m,n) < 0:
                            continue
                        value = abs(m-n)
                        if old:
                            value += min(c+(0 if j==d else p1 if abs(j-d)==1 else p2)
                                         for j,c in old.items())
                        current[d] = value
                        t = totals[y*w+x]
                        t[d] = t.get(d,0)+value
                    old = current
        out = []
        for costs in totals:
            candidates = sorted((v,d) for d,v in costs.items())
            if not candidates or len(candidates)>1 and candidates[1][0]<=candidates[0][0]+threshold:
                out.append(-1)
            else:
                out.append(candidates[0][1])
        return out
    l,r = winners(0),winners(1)
    return [d if d!=-1 and d==r[i-d] else -1 for i,d in enumerate(l)]


def build():
    task = make("CV-045", "Reconstruct stereo depth across masked epipolar gaps", """
    process(a) takes [width,height,D,P1,P2,margin] then for each row the entire left row
    followed by the entire right row. Intensities 0..31, -1 masked. For EACH view compute
    disparity d=0..D-1 by matching (x,y) to (x-d,y) from left or (x+d,y) from right.
    Exclude masked and out-of-bounds pairs. Unary cost is absolute intensity difference.
    Aggregate four independent paths along the rows and columns in both directions.
    A path cost for d is unary plus the minimum predecessor cost over valid disparities j
    with transition penalty 0 if j=d, P1 for unit change and P2 for larger changes.
    Reset at boundaries or after a pixel without valid matches. Summing the four path
    costs counts unary four times. In each view accept a minimum only if the next
    cheapest valid disparity costs strictly more than best+margin. Accept sole candidates.
    Return dense left disparities in row-major order. Use -1 for missing, ambiguous or
    inconsistent matches (right winner at the matched pixel must equal the left winner).
    Dimensions <=32, 2<=D<=8, 0<P1<P2<=32, margin 0..8.
    """, records(), accumulate, scan,
                ("second-first > margin", "second-first >= margin"),
                ("(0,1), (0,-1)", "(1,0), (-1,0)"), (" and right[i-d] == d", ""))
    task.base["engine.py"] = """def process(a):
    w, h, levels, p1, p2, margin = a[:6]
    out = []
    for y in range(h):
        row = a[6+2*w*y:6+2*w*(y+1)]
        for x in range(w):
            candidates = [(abs(row[x]-row[w+x-d]),d) for d in range(min(levels,x+1))
                          if min(row[x],row[w+x-d])>=0]
            out.append(min(candidates)[1] if candidates else -1)
    return out
"""
    return task
