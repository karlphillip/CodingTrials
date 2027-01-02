"""Independent exact oracles for offline algorithms and constrained optimization."""

from domains.scenarios import scenario

DRIVER = """
from engine import evaluate
def solve(row):
    seed,n,flags=row
    if not n:return [0]
    def pick(m):
        nonlocal seed
        seed=(seed*1664525+1013904223)&0xffffffff
        return (seed>>8)%m
    # input
    values=list(evaluate(size,data,flags))
    a=b=0
    for v in values:
        if type(v) is not int:raise ValueError("use plain integers")
        a=(65537*a+v)%1000000007
        b=(193*b+v)%1000000009
    return [len(values),a,b]+values[:6]
"""

PARITY = """
For each time t=0..size-1 maintain constraints color[u] XOR color[v]=p
on size binary vertices. Each data entry (u,v,p,l,r) is active on [l,r).
Mask 3 makes r inclusive. Mask 5 flips p when u>v. Emit three integers
per time in order: component count (including isolated vertices), number
of vertices in inconsistent components, and sum of squared component
sizes. Under mask 6 exclude inconsistent components from that sum only.
Repeated constraints and self loops are allowed. The input is offline.
"""
PARITY_INPUT = """
    size=n
    data=[]
    for i in range(2*n):
        l=pick(n)
        data.append((pick(n),pick(n),pick(2),l,l+1+pick(n-l)))
"""
PARITY_A = """
def evaluate(size, data, flags):
    closed = (flags & 3) == 3
    flip = (flags & 5) == 5
    exclude = (flags & 6) == 6
    m = 1 << (size - 1).bit_length()
    tree = [[] for _ in range(2 * m)]
    for u, v, p, l, r in data:
        edge = (u, v, p ^ (flip and u > v))
        l += m
        r = min(size, r + closed) + m
        while l < r:
            if l & 1:
                tree[l].append(edge)
                l += 1
            if r & 1:
                r -= 1
                tree[r].append(edge)
            l //= 2
            r //= 2
    parent = list(range(size))
    weight = [1] * size
    bad = [False] * size
    xor = [0] * size

    def find(i):
        d = 0
        while parent[i] != i:
            d ^= xor[i]
            i = parent[i]
        return i, d

    def visit(k, count, broken, square):
        changes = []
        for i, j, z in tree[k]:
            a, x = find(i)
            b, y = find(j)
            if a == b:
                if x ^ y != z and not bad[a]:
                    changes.append((a, None, weight[a], False))
                    bad[a] = True
                    broken += weight[a]
                    if exclude:
                        square -= weight[a] ** 2
                continue
            if weight[a] < weight[b]:
                a, b = b, a
            changes.append((a, b, weight[a], bad[a]))
            for root in (a, b):
                if bad[root]:
                    broken -= weight[root]
                if not (exclude and bad[root]):
                    square -= weight[root] ** 2
            count -= 1
            parent[b] = a
            xor[b] = x ^ y ^ z
            weight[a] += weight[b]
            bad[a] |= bad[b]
            if bad[a]:
                broken += weight[a]
            if not (exclude and bad[a]):
                square += weight[a] ** 2
        if k >= m:
            if k - m < size:
                yield from (count, broken, square)
        else:
            yield from visit(k * 2, count, broken, square)
            yield from visit(k * 2 + 1, count, broken, square)
        for a, b, w, e in reversed(changes):
            weight[a] = w
            bad[a] = e
            if b is not None:
                parent[b] = b
                xor[b] = 0

    yield from visit(1, size, 0, size)
"""
PARITY_B = """
def evaluate(size, data, flags):
    # Divide the timeline while contracting constraints common to both children.
    edges = [
        (u, v, p ^ int((flags & 5) == 5 and u > v), l, r + ((flags & 3) == 3))
        for u, v, p, l, r in data
    ]

    def visit(lo, hi, nodes, edges, base):
        groups = {}
        active = []
        for a, b, p, l, r in edges:
            if l <= lo and hi <= r:
                groups.setdefault(a, []).append((b, p))
                groups.setdefault(b, []).append((a, p))
            else:
                active.append((a, b, p, l, r))
        link = {}
        components = {}
        for start in nodes:
            if start in link:
                continue
            stack = [start]
            link[start] = (start, 0)
            w = 0
            bad = False
            while stack:
                a = stack.pop()
                w += nodes[a][0]
                bad |= nodes[a][1]
                for b, p in groups.get(a, ()):
                    value = link[a][1] ^ p
                    if b in link:
                        bad |= link[b][1] != value
                    else:
                        link[b] = (start, value)
                        stack.append(b)
            components[start] = (w, bad)
        rest = []
        needed = set()
        for u, v, p, l, r in active:
            a, x = link[u]
            b, y = link[v]
            rest.append((a, b, x ^ y ^ p, l, r))
            needed.update((a, b))
        count, total, score = base
        for a, (w, bad) in components.items():
            if a in needed:
                continue
            count += 1
            total += w * bad
            if not bad or flags & 6 != 6:
                score += w * w
        if not rest:
            for _ in range(hi - lo):
                yield from (count, total, score)
            return
        mid = (lo + hi) // 2
        keep = {k: components[k] for k in needed}
        for i, j in ((lo, mid), (mid, hi)):
            yield from visit(
                i,
                j,
                keep,
                [e for e in rest if e[3] < j and e[4] > i],
                (count, total, score),
            )

    yield from visit(0, size, {i: (1, False) for i in range(size)}, edges, (0, 0, 0))
"""

TOUR = """
Plan a permutation of size stops, starting at depot index size. Data is
(cost,ban). Directed cost[i][j] is the travel cost. At zero-based slot t
stop i is forbidden if ban[i]==t. Under mask 3 stop i must follow i-1
whenever i%3==1 (not necessarily immediately). Mask 5 adds 2*abs(t-i)
per placement. Mask 6 adds return travel to the depot. Emit the minimum
total cost, number of optimal permutations modulo 1000003 and the entire
lexicographically least optimal permutation. Emit only -1,0 if impossible.
"""
TOUR_INPUT = """
    size=n+3
    data=([[pick(7) for _ in range(size+1)] for _ in range(size+1)],
          [pick(size) for _ in range(size)])
"""
TOUR_A = """
from functools import lru_cache


def evaluate(size, data, flags):
    cost, ban = data
    ordered = (flags & 3) == 3
    penalty = (flags & 5) == 5
    close = (flags & 6) == 6

    @lru_cache(None)
    def visit(left, prev):
        if not left:
            return (cost[prev][size] if close else 0, 1, -1)
        slot = size - left.bit_count()
        best = 10**9
        count = 0
        choice = -1
        bits = left
        while bits:
            bit = bits & -bits
            bits -= bit
            i = bit.bit_length() - 1
            if ban[i] == slot or (ordered and i % 3 == 1 and left & (bit >> 1)):
                continue
            sub, n, _ = visit(left ^ bit, i)
            v = sub + cost[prev][i] + 2 * penalty * abs(i - slot)
            if v < best:
                best = v
                count = n
                choice = i
            elif v == best:
                count = (count + n) % 1000003
        return best, count, choice

    mask = (1 << size) - 1
    best, c, i = visit(mask, size)
    if i < 0:
        return [-1, 0]
    answer = [best, c]
    while mask:
        answer.append(i)
        mask ^= 1 << i
        i = visit(mask, i)[2]
    visit.cache_clear()
    return answer
"""
TOUR_B = """
def evaluate(size, data, flags):
    cost, bans = data
    paths = {(0, size): (0, 1, ())}
    for t in range(size):
        after = {}
        for (used, last), (value, num, path) in paths.items():
            for i, ban in enumerate(bans):
                if used >> i & 1 or t == ban:
                    continue
                if flags & 3 == 3 and i % 3 == 1 and not (used >> (i - 1) & 1):
                    continue
                v = value + cost[last][i]
                if flags & 5 == 5:
                    v += abs(t - i) * 2
                if t + 1 == size and flags & 6 == 6:
                    v += cost[i][size]
                key = (used | 1 << i, i if t + 1 < size else -1)
                old = after.get(key)
                if old is None or v < old[0]:
                    after[key] = (v, num, path + (i,))
                elif v == old[0]:
                    after[key] = (v, (old[1] + num) % 1000003, min(old[2], path + (i,)))
        paths = after
    if not paths:
        return [-1, 0]
    v, n, p = next(iter(paths.values()))
    return [v, n, *p]
"""


VERSIONS = """
Version 0 is an empty multiset. Entry i (1-based) is (parent,x,m,k);
version i adds m copies of x to that parent. Mask 3 instead inserts
65535-x, mask 5 doubles m for odd i. Select rank 1+(k mod count) in
ascending order including duplicates, descending with mask 6. Emit the
selected value and the sum of absolute deviations from that value in
the entire new multiset. Emit in version order. Avoid copying prefixes.
"""
VERSIONS_INPUT = """
    size=n
    data=[(i-1 if i%11 else pick(i),pick(65536),1+pick(4),pick(10**7)) for i in range(1,n+1)]
"""
VERSIONS_A = """
def evaluate(size, data, flags):
    flip = (flags & 3) == 3
    double = (flags & 5) == 5
    desc = (flags & 6) == 6
    roots = [0]
    nodes = [(0, 0, 0, 0)]

    def add(idx, b, x, m):
        l, r, num, total = nodes[idx]
        if b >= 0:
            if x >> b & 1:
                r = add(r, b - 1, x, m)
            else:
                l = add(l, b - 1, x, m)
        nodes.append((l, r, num + m, total + x * m))
        return len(nodes) - 1

    for i, (p, x, m, k) in enumerate(data, 1):
        if flip:
            x ^= 65535
        if double and i & 1:
            m *= 2
        q = add(roots[p], 15, x, m)
        roots.append(q)
        count, total = nodes[q][2:]
        rank = k % count
        if desc:
            rank = count - rank - 1
        left = low = v = 0
        for bit in reversed(range(16)):
            l, r = nodes[q][:2]
            if rank < nodes[l][2]:
                q = l
            else:
                rank -= nodes[l][2]
                left += nodes[l][2]
                low += nodes[l][3]
                q = r
                v |= 1 << bit
        yield v
        yield total - 2 * low + v * (2 * left - count)
"""
VERSIONS_B = """
def evaluate(size, data, flags):
    children = [[] for _ in range(size + 1)]
    for i, (p, *_) in enumerate(data, 1):
        children[p].append(i)
    nums = [0] * 65537
    sums = [0] * 65537
    result = [0] * (2 * size)
    stack = children[0].copy()
    total = count = 0
    while stack:
        cur = stack.pop()
        i = abs(cur)
        _, x, m, k = data[i - 1]
        if flags & 3 == 3:
            x = 65535 - x
        if flags & 5 == 5 and i % 2:
            m += m
        if cur < 0:
            m = -m
        count += m
        total += m * x
        j = x + 1
        while j <= 65536:
            nums[j] += m
            sums[j] += m * x
            j += j & -j
        if cur < 0:
            continue
        pos = below = mass = 0
        rank = count - k % count if flags & 6 == 6 else 1 + k % count
        step = 32768
        while step:
            j = pos + step
            if below + nums[j] < rank:
                pos = j
                below += nums[j]
                mass += sums[j]
            step //= 2
        result[i * 2 - 2 : i * 2] = pos, (pos * below - mass) + (
            total - mass - pos * (count - below)
        )
        stack.append(-i)
        stack.extend(children[i])
    return result
"""

FLEET = """
A square matrix data[i][j] quotes a cost for assigning crew i to job j.
For every prefix of crews 0..t, emit the minimum total cost of assigning
each crew in the prefix to one distinct job from the FULL set. Reassignment
is allowed. Quote -1 forbids the pair. Mask 3 also forbids i==j.
Mask 5 adds abs(i-j) to allowed prices. Mask 6 permits each crew to remain
unassigned for cost 9. Emit -1 for an infeasible prefix. Prices can tie.
"""
FLEET_INPUT = """
    size=n+4
    data=[[pick(16)-1 if pick(5) else -1 for _ in range(size)] for _ in range(size)]
"""
FLEET_A = """
def evaluate(size, data, flags):
    # Maintain a minimum cost matching with dual potentials.
    avoid = (flags & 3) == 3
    distance = (flags & 5) == 5
    optional = (flags & 6) == 6
    matrix = [
        [
            10**6 if w < 0 or (avoid and i == j) else w + distance * abs(i - j)
            for j, w in enumerate(row)
        ]
        + [9] * size * optional
        for i, row in enumerate(data)
    ]
    width = len(matrix[0])
    u = [0] * (size + 1)
    v = [0] * (width + 1)
    owner = [0] * (width + 1)
    for i in range(1, size + 1):
        seen = {0}
        owner[0] = i
        prev = [0] * (width + 1)
        j = 0
        slack = [10**9] * (width + 1)
        while owner[j]:
            r = owner[j]
            delta = 10**9
            for c in range(1, width + 1):
                if c in seen:
                    continue
                rc = matrix[r - 1][c - 1] - u[r] - v[c]
                if rc < slack[c]:
                    slack[c] = rc
                    prev[c] = j
                if slack[c] < delta:
                    delta = slack[c]
                    nxt = c
            for c in range(width + 1):
                if c in seen:
                    u[owner[c]] += delta
                    v[c] -= delta
                else:
                    slack[c] -= delta
            j = nxt
            seen.add(j)
        while j:
            owner[j] = owner[prev[j]]
            j = prev[j]
        yield -v[0] if -v[0] < 10**6 else -1
"""
FLEET_B = """
from collections import deque


def evaluate(size, data, flags):
    # Find a cheapest augmenting path through displaced crews.
    prices = []
    held = {}
    total = 0
    for i, row in enumerate(data):
        prices.append(
            {
                j: w + (abs(i - j) if flags & 5 == 5 else 0)
                for j, w in enumerate(row)
                if w != -1 and not (i == j and flags & 3 == 3)
            }
        )
        if flags & 6 == 6:
            prices[i][size + i] = 9
        source = {i: 0}
        parent = {}
        cost = {}
        todo = deque([i])
        while todo:
            u = todo.popleft()
            for j, w in prices[u].items():
                alt = source[u] + w
                if cost.get(j, 10**9) <= alt:
                    continue
                cost[j] = alt
                parent[j] = u
                if j in held:
                    old = held[j]
                    d = alt - prices[old][j]
                    if d < source.get(old, 10**9):
                        source[old] = d
                        todo.append(old)
        free = set(cost) - set(held)
        if not free:
            yield from [-1] * (size - i)
            return
        j = min(free, key=cost.get)
        total += cost[j]
        reverse = {v: k for k, v in held.items()}
        while True:
            u = parent[j]
            held[j] = u
            if u == i:
                break
            j = reverse[u]
        yield total
"""


def jobs():
    for title, skills, spec, inputs, a, b, n in (
        (
            "Contradictory link lifetimes",
            ("dynamic connectivity", "parity constraints", "offline queries"),
            PARITY,
            PARITY_INPUT,
            PARITY_A,
            PARITY_B,
            1850,
        ),
        (
            "Restricted depot tours",
            ("combinatorial optimization", "lexicographic ties", "directed routing"),
            TOUR,
            TOUR_INPUT,
            TOUR_A,
            TOUR_B,
            10,
        ),
        (
            "Versioned rank deviations",
            ("persistent multisets", "order statistics", "branching histories"),
            VERSIONS,
            VERSIONS_INPUT,
            VERSIONS_A,
            VERSIONS_B,
            7400,
        ),
        (
            "Prefix fleet assignment",
            ("minimum cost matching", "reallocation", "infeasibility"),
            FLEET,
            FLEET_INPUT,
            FLEET_A,
            FLEET_B,
            70,
        ),
    ):
        yield scenario(
            title,
            skills,
            "Compute all exact results for the supplied data.",
            spec,
            DRIVER.replace("    # input", inputs.rstrip()),
            "def evaluate(size,data,flags): return []",
            a,
            b,
            n,
        )
