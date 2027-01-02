"""Variable-size optimization and dynamic graph problems."""

from inspect import getsource

from domains.scale import Burst, faults

DRIVER = """
from decode import decode
from engine import engine
from audit import audit

def solve(row):
    seed,n,flags=row
    if not n:return [0]
    def pick(k):
        nonlocal seed
        seed=(seed*1664525+1013904223)&0xffffffff
        return (seed>>8)%k
    width=WIDTH
    records=[(pick(width),pick(width),pick(37),pick(19)) for _ in range(SIZE)]
    stream=tuple(decode(width,records,flags))
    answer=tuple(engine(width,stream,flags))
    check=tuple(audit(answer,flags))
    out=[]
    for group in (stream,answer,check):
        a,b=0,0
        for line in group:
            for v in line:
                if type(v) is not int:raise ValueError("use Python ints")
                a=(a*65537+v)%1000000007
                b=(b*193+v)%1000000009
        out.extend((len(group),a,b))
    return out
"""
COMMON = """
Complete the three modules. The locked driver provides width W and records
(a,b,c,d). The decoded stream, answer and audit are sequences of integer
tuples. Outputs are checked at each stage. All intervals below include
both endpoints. The audit processes the answer as follows. Give each tuple
a score equal to the sum of its entries multiplied by their one-based
column numbers, reduced modulo 997. For each nonempty prefix emit a
pair (lower median score, sum of absolute deviations from that median)
over its last 31 scores. Under mask 6 replace each score v by 996-v and retain the entire prefix instead.
"""


def medians(rows, flags):
    from heapq import heappop, heappush

    lower = []
    upper = []
    a = b = 0
    history = []
    full = (flags & 6) == 6
    for r in rows:
        v = sum(i * x for i, x in enumerate(r, 1)) % 997
        if not full:
            history.append(v)
            if len(history) > 31:
                history.pop(0)
            m = sorted(history)[(len(history) - 1) // 2]
            yield m, sum(abs(z - m) for z in history)
            continue
        v = 996 - v
        heappush(lower, -v)
        a += v
        u = -heappop(lower)
        a -= u
        heappush(upper, u)
        b += u
        if len(upper) > len(lower):
            u = heappop(upper)
            b -= u
            heappush(lower, -u)
            a += u
        m = -lower[0]
        yield m, b - a + m * (len(lower) - len(upper))


def histograms(rows, flags):
    from bisect import bisect_left, insort

    ordered = []
    window = []
    total = 0
    for row in rows:
        v = sum((i + 1) * x for i, x in enumerate(row)) % 997
        if flags & 6 == 6:
            v = 996 - v
        insort(ordered, v)
        window.append(v)
        total += v
        if flags & 6 != 6 and len(window) > 31:
            x = window.pop(0)
            total -= x
            ordered.pop(bisect_left(ordered, x))
        i = (len(ordered) - 1) // 2
        m = ordered[i]
        yield m, total - 2 * sum(ordered[:i]) + (2 * i - len(ordered)) * m


ORDER = """
Decode each (a,b,c,d) as a preference a before b, weight c+1.
Under mask 1 reverse it when d is odd. Ignore self votes. Under mask 3
a record with d=0 instead removes the most recent remaining vote for
the resulting ordered pair if one exists. Emit (u,v,total weight) for
all nonempty ordered pairs in lexicographic order.
Find a permutation of all W vertices minimizing the sum of weights
of violated preferences. With mask 2 require vertex 0 before W-1.
With mask 5 also charge abs(v-i) for vertex v in slot i. Emit one
tuple (cost, number of optimal orders modulo 1000003, *lexicographically
smallest optimum). W can reach 15.
"""


def votes(w, rows, flags):
    groups = {}
    for u, v, c, d in rows:
        if u == v:
            continue
        if flags & 1 and d % 2:
            u, v = v, u
        g = groups.setdefault((u, v), [])
        if (flags & 3) == 3 and not d:
            if g:
                g.pop()
        else:
            g.append(c + 1)
    return [(u, v, sum(g)) for (u, v), g in sorted(groups.items()) if g]


def reverse_votes(w, rows, flags):
    from collections import Counter

    deleted = Counter()
    weight = Counter()
    for a, b, c, d in reversed(rows):
        if a == b:
            continue
        k = (b, a) if d % 2 and flags % 2 else (a, b)
        if not d and flags & 3 == 3:
            deleted[k] += 1
        elif deleted[k]:
            deleted[k] -= 1
        else:
            weight[k] += 1 + c
    return [(*k, weight[k]) for k in sorted(weight)]


def order(w, rows, flags):
    from functools import lru_cache

    matrix = [[0] * w for _ in range(w)]
    for u, v, c in rows:
        matrix[u][v] = c
    extra = (flags & 5) == 5

    @lru_cache(None)
    def dp(mask):
        if not mask:
            return 0, 1, ()
        best = 10**12
        count = 0
        options = [u for u in range(w) if mask >> u & 1]
        for v in options:
            if flags & 2 and v == w - 1 and mask & 1:
                continue
            val, num, path = dp(mask ^ (1 << v))
            val += sum(matrix[u][v] for u in options)
            if extra:
                val += abs(v - (w - len(options)))
            if val < best:
                best = val
                count = 0
                winner = (v, *path)
            if val == best:
                count = (count + num) % 1000003
        return best, count, winner

    val, num, path = dp((1 << w) - 1)
    return [(val, num, *path)]


def prefix_order(w, rows, flags):
    costs = [[0] * w for _ in range(w)]
    for i, j, c in rows:
        costs[i][j] = c
    states = {0: (0, 1, ())}
    for i in range(w):
        nxt = {}
        for mask, (val, num, seq) in states.items():
            for v in range(w):
                if mask >> v & 1 or (flags & 2 and v == w - 1 and not mask % 2):
                    continue
                key = mask | 1 << v
                value = val + sum(costs[v][j] for j in seq)
                if flags & 5 == 5:
                    value += abs(v - i)
                prev, total, path = nxt.get(key, (10**12, 0, ()))
                if value < prev:
                    nxt[key] = (value, num, seq + (v,))
                if value == prev:
                    nxt[key] = (value, (num + total) % 1000003, min(path, seq + (v,)))
        states = nxt
    return [(v, num, *seq) for v, num, seq in states.values()]


NETWORK = """
Each record at time t starts an undirected connection for 1+c+d
ticks. Under mask 1 multiply this duration by 8. Under mask 3 also
extend it by W ticks if d is even. Ignore loops, preserve duplicates.
Emit (start,end,min(a,b),max(a,b)) in record order, clipping end to
the final tick 4*W-1. For each tick 0 through 4*W-1 emit the pair
(number of connected components including isolated vertices,
sum of squared component sizes). With mask 5 permanently connect
vertex i to i+W//2 for all i<W//2. Up to 16,000 events.
"""


def intervals(w, rows, flags):
    for t, (a, b, c, d) in enumerate(rows):
        if a == b:
            continue
        duration = (1 + c + d) * (8 if flags & 1 else 1)
        if (flags & 3) == 3 and d % 2 == 0:
            duration += w
        yield t, min(4 * w - 1, t + duration - 1), min(a, b), max(a, b)


def edges(w, rows, flags):
    limit = w * 4 - 1
    for t, (u, v, x, y) in enumerate(rows):
        if u != v:
            last = t + x + y
            if flags % 2:
                last += 7 * (1 + x + y)
            if flags & 3 == 3 and y % 2 == 0:
                last += w
            yield t, min(last, limit), *sorted((u, v))


def rollback(w, rows, flags):
    n = 4 * w
    tree = [[] for _ in range(2 * n)]
    for l, r, u, v in rows:
        l += n
        r += n + 1
        while l < r:
            if l % 2:
                tree[l].append((u, v))
                l += 1
            if r % 2:
                r -= 1
                tree[r].append((u, v))
            l //= 2
            r //= 2
    roots = [-1] * w
    history = []
    ans = [None] * n

    def merge(a, b):
        while roots[a] >= 0:
            a = roots[a]
        while roots[b] >= 0:
            b = roots[b]
        if a == b:
            return 0
        if roots[a] > roots[b]:
            a, b = b, a
        history.append((a, b, roots[b]))
        delta = 2 * roots[a] * roots[b]
        roots[a] += roots[b]
        roots[b] = a
        return delta

    base = w
    if (flags & 5) == 5:
        for i in range(w // 2):
            base += merge(i, i + w // 2)

    def walk(k, s):
        old = len(history)
        for u, v in tree[k]:
            s += merge(u, v)
        if k >= n:
            ans[k - n] = (w - len(history), s)
        else:
            walk(2 * k, s)
            walk(2 * k + 1, s)
        while len(history) > old:
            a, b, z = history.pop()
            roots[b] = z
            roots[a] -= z

    walk(1, base)
    return ans


def bisect_time(w, rows, flags):
    parent = list(range(w))
    size = [1] * w

    def root(a):
        while a != parent[a]:
            a = parent[a]
        return a

    def visit(l, r, events, count, total):
        mid = (l + r) // 2
        changes = []
        left = []
        right = []
        for e in events:
            a, b, u, v = e
            if a <= l and b >= r:
                u, v = root(u), root(v)
                if u == v:
                    continue
                if size[u] > size[v]:
                    u, v = v, u
                count -= 1
                total += 2 * size[u] * size[v]
                changes.append((u, v))
                parent[u] = v
                size[v] += size[u]
            else:
                if a <= mid:
                    left.append(e)
                if b > mid:
                    right.append(e)
        if l == r:
            yield count, total
        else:
            yield from visit(l, mid, left, count, total)
            yield from visit(mid + 1, r, right, count, total)
        for a, b in reversed(changes):
            parent[a] = a
            size[b] -= size[a]

    n = 4 * w
    links = list(rows)
    if flags & 5 == 5:
        links.extend((0, n - 1, i, i + w // 2) for i in range(w // 2))
    yield from visit(0, n - 1, links, w, w)


TREES = """
Each record bids for a link between a and b at price c+1.
Drop loops. With mask 1 double prices when d is odd. Group by unordered
pair and keep ALL bids tied for lowest price. With mask 3 instead use
the second DISTINCT price and its multiplicity, dropping pairs with only
one price. Emit (u,v,price,multiplicity) in increasing (u,v), u<v.
Compute the minimum spanning forest of the resulting multigraph over all
W nodes. With mask 5 coalesce prices to 1+(price-1)//8 before computing
the forest. Emit (components,total_cost,number_of_minimum_forests % 1000003).
Parallel edges are distinct choices. Emit a second tuple after deleting
all edges incident on vertex 0, keeping 0 as an isolated vertex.
"""


def bids(w, rows, flags):
    from collections import Counter

    groups = {}
    for u, v, c, d in rows:
        if u != v:
            pair = min(u, v), max(u, v)
            groups.setdefault(pair, Counter())[
                (c + 1) * (1 + ((flags & 1) * (d % 2)))
            ] += 1
    pos = int((flags & 3) == 3)
    for k, g in sorted(groups.items()):
        if len(g) > pos:
            p = sorted(g)[pos]
            yield (*k, p, g[p])


def offers(w, rows, flags):
    from itertools import groupby

    links = sorted(
        (*sorted((a, b)), (c + 1) * (2 if flags % 2 and d % 2 else 1))
        for a, b, c, d in rows
        if a != b
    )
    for pair, g in groupby(links, key=lambda x: x[:2]):
        prices = [v for u, w, v in g]
        if flags & 3 == 3:
            prices = [v for v in prices if v > prices[0]]
        if prices:
            yield *pair, prices[0], prices.count(prices[0])


def kruskal(w, rows, flags):
    from itertools import groupby

    p = 1000003

    def det(mat):
        result = 1
        for i, row in enumerate(mat):
            j = next((k for k in range(i, len(mat)) if mat[k][i] % p), None)
            if j is None:
                return 0
            if i != j:
                mat[i], mat[j] = mat[j], mat[i]
                result = -result
            row = mat[i]
            result = result * row[i] % p
            inv = pow(row[i], -1, p)
            for k in range(i + 1, len(mat)):
                f = mat[k][i] * inv % p
                if f:
                    mat[k] = [(x - f * y) % p for x, y in zip(mat[k], row)]
        return result

    for drop in (False, True):
        parent = list(range(w))
        count = w
        cost = 0
        ways = 1

        def root(i, parent=parent):
            while parent[i] != i:
                i = parent[i]
            return i

        links = sorted(
            ((c - 1) // 8 + 1 if (flags & 5) == 5 else c, u, v, m)
            for u, v, c, m in rows
            if u or not drop
        )
        for price, g in groupby(links, key=lambda r: r[0]):
            edges = [(root(u), root(v), m) for _, u, v, m in g if root(u) != root(v)]
            for a, b, _ in edges:
                if root(a) != root(b):
                    parent[root(b)] = root(a)
                    cost += price
                    count -= 1
            groups = {}
            for a, b, m in edges:
                groups.setdefault(root(a), []).append((a, b, m))
            for sub in groups.values():
                ids = list({i for a, b, m in sub for i in (a, b)})
                index = {v: i for i, v in enumerate(ids)}
                mat = [[0] * len(ids) for _ in ids]
                for a, b, m in sub:
                    u, v = index[a], index[b]
                    mat[u][v] -= m
                    mat[v][u] -= m
                    mat[u][u] += m
                    mat[v][v] += m
                ways = ways * det([row[:-1] for row in mat[:-1]]) % p
        yield count, cost, ways


def contract_forest(w, rows, flags):
    p = 1000003
    for skip in [0, 1]:
        labels = list(range(w))
        total = 0
        modes = 1
        bycost = {}
        for u, v, c, m in rows:
            if u >= skip:
                bycost.setdefault((c + 7) // 8 if flags & 5 == 5 else c, []).append(
                    (u, v, m)
                )
        for cost, edges in sorted(bycost.items()):
            # A single block diagonal cofactor per weight.
            lap = [[0] * w for _ in range(w)]
            parts = labels[:]
            for a, b, m in edges:
                u, v = labels[a], labels[b]
                if u == v:
                    continue
                lap[u][v] -= m
                lap[v][u] -= m
                lap[u][u] += m
                lap[v][v] += m
                x, y = parts[u], parts[v]
                if x != y:
                    parts = [x if j == y else j for j in parts]
                    total += cost
            removed = sorted(set(labels) - set(parts))
            labels = parts
            while removed:
                u = removed.pop()
                j = next((h for h in [u] + removed if lap[h][u] % p), None)
                if j is None:
                    modes = 0
                    break
                if j != u:
                    lap[u], lap[j] = lap[j], lap[u]
                    modes = -modes
                modes = modes * lap[u][u] % p
                for a in removed:
                    if not lap[a][u]:
                        continue
                    f = lap[a][u] * pow(lap[u][u], p - 2, p) % p
                    for b in removed:
                        lap[a][b] = (lap[a][b] - f * lap[u][b]) % p
        yield len(set(labels)), total, modes


BRANCHES = """
At record i decode (a,b,c,d) to (parent,L,R,delta), where parent is
i if d is odd and (a+b+d)%(i+1) otherwise. L=min(a,b), R=max(a,b),
delta=c-18. Under mask 1 negate delta on even d. Under mask 3 replace
parent by i//2 whenever c is even. Create version i+1 by adding delta
to [L,R] in the specified parent version of a W-element array. Version
0 is zero. Emit (sum,weighted_sum) over the updated range in version i+1,
where the weight of index j is j-L+1. With mask 5 query the complement
instead with global weights j+1. Updates always affect [L,R]. Support
branching without copying the entire array for every update.
"""


def decode_log(w, rows, flags):
    for i, (a, b, c, d) in enumerate(rows):
        k = i if d % 2 else (a + b + d) % (i + 1)
        if (flags & 3) == 3 and c % 2 == 0:
            k = i // 2
        yield k, min(a, b), max(a, b), (18 - c if flags & 1 and d % 2 == 0 else c - 18)


def log_rows(w, rows, flags):
    for i, (a, b, c, d) in enumerate(rows):
        k = (a + b + d) % (i + 1)
        if d & 1:
            k = i
        if not c & 1 and flags & 3 == 3:
            k = i >> 1
        yield k, *sorted((a, b)), (c - 18) * (-1 if flags % 2 and not d % 2 else 1)


def versions(w, rows, flags):
    blank = (0, 0, 0, None, None)
    roots = [blank]

    def change(node, a, b):
        s, t, lazy, x, y = node or blank
        if a > right or b < left:
            return node, 0, 0
        if left <= a and b <= right:
            s += (b - a + 1) * delta
            t += (a + b + 2) * (b - a + 1) // 2 * delta
            return (s, t, lazy + delta, x, y), s, t
        mid = (a + b) // 2
        x, h, i = change(x, a, mid)
        y, j, k = change(y, mid + 1, b)
        u = max(a, left)
        v = min(b, right)
        return (
            (
                s + (v - u + 1) * delta,
                t + (v - u + 1) * (u + v + 2) // 2 * delta,
                lazy,
                x,
                y,
            ),
            h + j + lazy * (v - u + 1),
            i + k + lazy * (v - u + 1) * (u + v + 2) // 2,
        )

    for parent, left, right, delta in rows:
        root, s, t = change(roots[parent], 0, w - 1)
        roots.append(root)
        if (flags & 5) == 5:
            yield root[0] - s, root[1] - t
        else:
            yield s, t - left * s


def differences(w, rows, flags):
    # Persistent difference tree stores moments of order 0,1,2.
    roots = [None]

    def update(node, a, b, i, d):
        v, x, y = node or ((0, 0, 0), None, None)
        mid = (a + b) // 2
        if a < b:
            if i <= mid:
                x = update(x, a, mid, i, d)
            else:
                y = update(y, mid + 1, b, i, d)
        return ((v[0] + d, v[1] + i * d, v[2] + i * i * d), x, y)

    def prefix(node, m):
        a, b = 0, w
        v = s = t = 0
        while node and a < m:
            q, x, y = node
            mid = (a + b) // 2
            if b < m:
                q = node[0]
                node = None
            elif mid >= m:
                node = x
                b = mid
                continue
            else:
                q = x[0] if x else (0, 0, 0)
                a = mid + 1
                node = y
            v += q[0]
            s += q[1]
            t += q[2]
        return m * v - s, (m * (m + 1) * v - s - t) // 2

    for par, l, r, d in rows:
        z = update(update(roots[par], 0, w, l, d), 0, w, r + 1, -d)
        roots.append(z)
        a, b = prefix(z, l)
        c, e = prefix(z, r + 1)
        if flags & 5 == 5:
            u, v = prefix(z, w)
            yield u - c + a, v - e + b
        else:
            yield c - a, e - b - l * (c - a)


def jobs():
    configs = [
        (
            "Rank aggregation with retractions",
            "subset optimization",
            ORDER,
            10,
            "n+5",
            "width*width*2",
            votes,
            reverse_votes,
            order,
            prefix_order,
        ),
        (
            "Expiring network connectivity",
            "offline dynamic connectivity",
            NETWORK,
            1600,
            "n+30",
            "width*4",
            intervals,
            edges,
            rollback,
            bisect_time,
        ),
        (
            "Parallel-link procurement",
            "minimum forest multiplicity",
            TREES,
            44,
            "n+9",
            "width*width*4",
            bids,
            offers,
            kruskal,
            contract_forest,
        ),
        (
            "Branching range updates",
            "persistent range moments",
            BRANCHES,
            5200,
            "n*13+1",
            "n+64",
            decode_log,
            log_rows,
            versions,
            differences,
        ),
    ]

    def files(f, g, h):
        return {
            k
            + ".py": getsource(fn).replace(
                "def " + fn.__name__ + "(", "def " + k + "(", 1
            )
            for k, fn in zip(("decode", "engine", "audit"), (f, g, h), strict=True)
        }

    for (
        name,
        skill,
        contract,
        scale,
        width,
        size,
        left,
        right,
        first,
        second,
    ) in configs:
        yield Burst(
            name,
            "Reconstruct the stream, compute exact results and audit every prefix.",
            (skill, "stream reconstruction", "online order statistics"),
            COMMON + contract,
            {"probe.py": DRIVER.replace("WIDTH", width).replace("SIZE", size)},
            {
                "decode.py": "def decode(w,rows,flags): return []",
                "engine.py": "def engine(w,rows,flags): return []",
                "audit.py": "def audit(rows,flags): return []",
            },
            files(left, first, medians),
            files(right, second, histograms),
            scale,
            faults("decode.py", "engine.py", "audit.py"),
        )
