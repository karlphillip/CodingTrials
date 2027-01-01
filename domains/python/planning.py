"""Small exact optimization problems over evolving records and discrete fields."""

import inspect

from controller.systems import Workload

PROBE = """
from decode import decode
from plan import plan

def solve(row):
    seed,n,flags=row
    if not n:
        return [0]
    rows=[]
    for _ in range(n):
        seed=(seed*1664525+1013904223)&0xffffffff
        rows.append(((seed>>8)%7,(seed>>16)%7,1+(seed>>24)%9))
    data=list(decode(tuple(rows),flags))
    if len(data)!=49:
        return [-1]
    result=list(plan(tuple(data),flags))
    out=[len(data),len(result)]
    for values in (data,result):
        a=b=0
        for v in values:
            if type(v) is not int:
                raise ValueError("integer output required")
            a=(257*a+v)%1000000007
            b=(263*b+v)%1000000009
        out.extend([a,b] if flags else values)
    return out
"""

TIMETABLE = """
Each record (u,v,w) publishes a directed arc, including loops, for the last
43 records. For each arc use its latest live weight (minimum under bit 1).
Zero means absent. Starting at vertex 0, reach each destination. An arc of
weight w takes w time. Under bit 2 an arc may only depart at multiples of w
(wait to the first such instant). Under bit 4 you may traverse one arc with
duration 1, still respecting its departure rule. For each vertex emit the
earliest arrival and among such walks the fewest arcs. Use (-1,-1) if absent.
"""


def arcs(rows, flags):
    out = [0] * 49
    for u, v, w in rows[-43:]:
        k = u * 7 + v
        out[k] = min(w, out[k]) if flags & 1 and out[k] else w
    return out


def arc_groups(rows, flags):
    for i in range(49):
        ws = [w for a, b, w in rows[-43:] if 7 * a + b == i]
        yield (min(ws) if flags % 2 else ws[-1]) if ws else 0


def layers(g, flags):
    # A later arrival with fewer edges can meet the same departure.
    current = {(0, False): 0}
    best = [(10**6, 0)] * 7
    for hops in range(7):
        nxt = {}
        for (u, used), t in current.items():
            best[u] = min(best[u], (t, hops))
            for v, w in enumerate(g[7 * u : 7 * u + 7]):
                if not w:
                    continue
                start = t + (-t % w if flags & 2 else 0)
                for use in range(1 + int(not used and bool(flags & 4))):
                    key = v, used or use
                    nxt[key] = min(nxt.get(key, 10**6), start + (1 if use else w))
        current = nxt
    for t, h in best:
        yield from ((t, h) if t < 10**6 else (-1, -1))


def walks(g, flags):
    best = {}

    def explore(u, t, seen, free):
        best[u] = min(best.get(u, (9999, 0)), (t, len(seen) - 1))
        for v in range(7):
            w = g[u * 7 + v]
            if not w or v in seen:
                continue
            s = ((t + w - 1) // w) * w if flags & 2 else t
            explore(v, s + w, seen | {v}, free)
            if free and w != 1:
                explore(v, s + 1, seen | {v}, False)

    explore(0, 0, {0}, flags >= 4)
    for v in range(7):
        yield from best.get(v, (-1, -1))


COVER = """
Record (r,c,w) adds w to row r, columns c through c+w-1 cyclically (each
visit counts). Under bit 1 also subtract w from column c, rows r through
r+w-1 cyclically. Reduce every cell modulo 11. Choose a subset of rows to
cover all columns. Row r costs 1+sum(row)%9 and covers cells of value >=5
(>=7 under bit 2). Under bit 4 require at least two distinct covering rows
per column. Emit minimum cost, number of optimal subsets, smallest optimal
integer mask (row r is bit r). Emit (-1,0,0) if infeasible.
"""


def bands(rows, flags):
    a = [0] * 49
    for r, c, w in rows:
        for i in range(w):
            a[r * 7 + (c + i) % 7] += w
            if flags & 1:
                a[(r + i) % 7 * 7 + c] -= w
    return [v % 11 for v in a]


def band_count(rows, flags):
    for y in range(7):
        for x in range(7):
            s = 0
            for r, c, w in rows:
                if r == y:
                    s += w * ((w + 6 - (x - c) % 7) // 7)
                if c == x and flags % 2:
                    s -= w * ((w + 6 - (y - r) % 7) // 7)
            yield s % 11


def cover(g, flags):
    limit = 7 if flags & 2 else 5
    dp = {(0, 0): (0, 1, 0)}
    for r in range(7):
        row = g[r * 7 : r * 7 + 7]
        bits = sum(1 << j for j, v in enumerate(row) if v >= limit)
        new = dp.copy()
        for (a, b), (cost, count, mask) in dp.items():
            state = a | bits, b | (a & bits)
            price = cost + 1 + sum(row) % 9
            val = mask | 1 << r
            prev, k, old = new.get(state, (999, 0, 0))
            if price < prev:
                new[state] = price, count, val
            elif price == prev:
                new[state] = price, count + k, min(val, old)
        dp = new
    options = [v for state, v in dp.items() if state[bool(flags & 4)] == 127]
    if not options:
        return -1, 0, 0
    best = min(options)[0]
    return (
        best,
        sum(k for a, k, _ in options if a == best),
        min(m for a, _, m in options if a == best),
    )


def subsets(g, flags):
    costs = {}
    for mask in range(128):
        rows = [g[7 * r : 7 * r + 7] for r in range(7) if mask >> r & 1]
        if rows and all(
            sum(v >= 5 + (flags & 2) for v in col) > flags // 4 for col in zip(*rows)
        ):
            costs[mask] = sum(1 + sum(r) % 9 for r in rows)
    if not costs:
        return -1, 0, 0
    b = min(costs.values())
    return b, list(costs.values()).count(b), min(m for m in costs if costs[m] == b)


CUTS = """
Each (u,v,w) adds w units of directed capacity, even for loops. Under bit 1
immediately cancel as much opposing capacity as possible on nonloops.
For each sink 1..6 compute a minimum cut from source 0. Charge all capacity
leaving the source side. Under bit 2 also charge half of each entering
capacity rounded down separately. Under bit 4 require a source side of odd
cardinality. Emit minimum charge, number of optimal source sides and the
bitwise intersection of their masks (vertex i is bit i), per sink.
"""


def channels(rows, flags):
    g = [0] * 49
    for a, b, w in rows:
        i, j = 7 * a + b, 7 * b + a
        g[i] += w
        if flags & 1 and a != b:
            c = min(g[i], g[j])
            g[i] -= c
            g[j] -= c
    return g


def nets(rows, flags):
    from collections import Counter

    g = Counter()
    for a, b, w in rows:
        g[a, b] += w
    for a in range(7):
        for b in range(7):
            yield max(0, g[a, b] - (g[b, a] if flags % 2 and a != b else 0))


def cuts(g, flags):
    answers = [(10**9, 0, 0)] * 7
    for m in range(1, 127, 2):
        if flags & 4 and m.bit_count() % 2 == 0:
            continue
        total = sum(
            g[i * 7 + j] + (g[j * 7 + i] // 2 if flags & 2 else 0)
            for i in range(7)
            if m >> i & 1
            for j in range(7)
            if not m >> j & 1
        )
        for t in range(1, 7):
            if m >> t & 1:
                continue
            old, count, bits = answers[t]
            if total < old:
                answers[t] = total, 1, m
            elif total == old:
                answers[t] = old, count + 1, bits & m
    for ans in answers[1:]:
        yield from ans


def sinksets(g, flags):
    from itertools import combinations

    for t in range(1, 7):
        costs = {}
        for k in range(0, 6, 2 if flags >= 4 else 1):
            for rest in combinations(set(range(1, 7)) - {t}, k):
                left = set(rest) | {0}
                right = set(range(7)) - left
                val = sum(g[7 * i + j] for i in left for j in right)
                if flags & 2:
                    val += sum(g[7 * j + i] // 2 for i in left for j in right)
                costs.setdefault(val, []).append(left)
        v = min(costs)
        yield from (v, len(costs[v]), sum(1 << i for i in set.intersection(*costs[v])))


PARSE = """
Each (r,c,w) rotates row r right by c, then writes w at column 0 of that
row. Under bit 1 also rotate column c down by w AFTER the write. Parse
each resulting row as seven leaf values in order. All full binary
parenthesizations count separately. Combining left a and right b gives
(2*a+b)%7 and costs abs(a-b). Under bit 2 swap operands when the left
subtree has even leaf count. Under bit 4 charge an additional 3 for each
combination of equal values. For each row emit the lowest total cost to
obtain value zero, and its number of optimal parses, or (-1,0).
"""


def rotate(rows, flags):
    g = [[0] * 7 for _ in range(7)]
    for r, c, w in rows:
        g[r] = g[r][-c:] + g[r][:-c]
        g[r][0] = w
        if flags & 1:
            col = [g[(j - w) % 7][c] for j in range(7)]
            for j in range(7):
                g[j][c] = col[j]
    return [v for row in g for v in row]


def backtrack(rows, flags):
    for k in range(49):
        i, j = divmod(k, 7)
        for r, c, w in reversed(rows):
            if flags % 2 and j == c:
                i = (i - w) % 7
            if r == i:
                if j == 0:
                    yield w
                    break
                j = (j - c) % 7
        else:
            yield 0


def chart(g, flags):
    from functools import lru_cache

    @lru_cache(None)
    def parse(row):
        if len(row) == 1:
            return {row[0]: (0, 1)}
        dp = {}
        for k in range(1, len(row)):
            for a, (u, x) in parse(row[:k]).items():
                for b, (v, y) in parse(row[k:]).items():
                    r = (a + b + (b if flags & 2 and k % 2 == 0 else a)) % 7
                    cost = u + v + abs(a - b) + (3 if flags & 4 and a == b else 0)
                    best, count = dp.get(r, (999, 0))
                    if cost < best:
                        dp[r] = cost, x * y
                    elif cost == best:
                        dp[r] = cost, count + x * y
        return dp

    for i in range(0, 49, 7):
        yield from parse(g[i : i + 7]).get(0, (-1, 0))


def trees(g, flags):
    def all_trees(r):
        if len(r) == 1:
            yield r[0], 0
        for j in range(1, len(r)):
            for left, u in all_trees(r[:j]):
                for right, v in all_trees(r[j:]):
                    a, b = (right, left) if flags & 2 and not j % 2 else (left, right)
                    yield (
                        (2 * a + b) % 7,
                        u + v + abs(a - b) + 3 * (flags >= 4 and a == b),
                    )

    for i in range(7):
        values = [p for val, p in all_trees(g[i * 7 : i * 7 + 7]) if val == 0]
        best = min(values, default=-1)
        yield from (best, values.count(best))


VOTES = """
Record (a,b,w) pushes vote weight w for a before b unless w=9, which pops
the latest live vote for that ordered pair if any. Before record i discard
all votes at indices <= i-60 (including buried ones). Under bit 1 a pop
removes up to two instead. Output surviving weight sums by pair. Rank the
seven ids in a permutation minimizing the sum of weights for ordered
pairs that appear in reverse order, ignoring loops. Under bit 2 require
0 before 5. Under bit 4 charge 6 per adjacent pair with equal parity.
Emit minimum cost, number of optimal orders, then lexicographically first order.
"""


def votes(rows, flags):
    stacks = [[] for _ in range(49)]
    for i, (a, b, w) in enumerate(rows):
        stack = stacks[7 * a + b]
        if w == 9:
            del stack[-(2 if flags & 1 else 1) :]
        else:
            stack.append((i, w))
    return [sum(w for j, w in s if j > len(rows) - 61) for s in stacks]


def undo(rows, flags):
    from collections import Counter

    ignore = Counter()
    sums = [0] * 49
    for a, b, w in reversed(rows[-60:]):
        k = 7 * a + b
        if w == 9:
            ignore[k] += 1 + flags % 2
        elif ignore[k]:
            ignore[k] -= 1
        else:
            sums[k] += w
    return sums


def rank(g, flags):
    from functools import lru_cache

    @lru_cache(None)
    def visit(rest, last):
        if not rest:
            return 0, 1, ()
        options = []
        for v in rest:
            if flags & 2 and v == 5 and 0 in rest:
                continue
            tail = tuple(i for i in rest if i != v)
            cost, num, seq = visit(tail, v)
            cost += sum(g[7 * j + v] for j in tail)
            if flags & 4 and last != -1 and (v - last) % 2 == 0:
                cost += 6
            options.append((cost, num, (v,) + seq))
        c = min(options)[0]
        return (
            c,
            sum(n for a, n, _ in options if a == c),
            min(s for a, _, s in options if a == c),
        )

    c, n, p = visit(tuple(range(7)), -1)
    return c, n, *p


def perms(g, flags):
    from itertools import pairwise, permutations

    best = 10**9
    for p in permutations(range(7)):
        if flags & 2 and p.index(5) < p.index(0):
            continue
        cost = sum(g[7 * v + u] for j, v in enumerate(p) for u in p[:j])
        if flags >= 4:
            cost += 6 * sum((a + b) % 2 == 0 for a, b in pairwise(p))
        if cost < best:
            best, count, order = cost, 0, p
        if cost == best:
            count += 1
    return best, count, *order


PICK = """
Record (r,c,w) deposits w at (r,c), displacing the old occupant to the
next row in that column, cascading cyclically until a vacancy or seven
writes (discard overflow). Under bit 1 move up instead. Two labelled
robots start at (0,0) and (0,6). At each next row each may change column
by -1,0,1 within bounds. Collect both cell values in each row, counting
coincident cells once. Under bit 2 forbid left robot column > right robot
column. Under bit 4 charge 5 per robot whose horizontal step changed since
the preceding step (no charge at first step). Emit maximum net gain,
number of optimal trajectory pairs, and lexicographically smallest sequence
of interleaved columns including start.
"""


def deposit(rows, flags):
    a = [0] * 49
    for r, c, w in rows:
        for i in range(7):
            j = 7 * ((r + (-i if flags & 1 else i)) % 7) + c
            w, a[j] = a[j], w
            if not w:
                break
    return a


def shift(rows, flags):
    cols = [[0] * 7 for _ in range(7)]
    for r, c, w in rows:
        indexes = [(r + (-1) ** (flags % 2) * j) % 7 for j in range(7)]
        data = [cols[c][i] for i in indexes]
        if 0 in data:
            data.pop(data.index(0))
        for i, val in zip(indexes, [w] + data):
            cols[c][i] = val
    return [cols[c][r] for r in range(7) for c in range(7)]


def collect(g, flags):
    from functools import lru_cache

    @lru_cache(None)
    def visit(r, a, b, u, v):
        gain = g[7 * r + a] + (g[7 * r + b] if a != b else 0)
        if r == 6:
            return gain, 1, (a, b)
        best = -999
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                if not (0 <= a + i < 7 and 0 <= b + j < 7):
                    continue
                if flags & 2 and a + i > b + j:
                    continue
                val, n, p = visit(r + 1, a + i, b + j, i, j)
                if flags & 4 and r:
                    val -= 5 * ((i != u) + (j != v))
                if val > best:
                    best, count, path = val, 0, p
                if val == best:
                    count += n
                    path = min(path, p)
        return best + gain, count, (a, b) + path

    v, n, p = visit(0, 0, 6, 0, 0)
    return v, n, *p


def forward(g, flags):
    states = {(0, 6, 0, 6): (g[0] + g[6], 1, (0, 6))}
    for r in range(1, 7):
        nxt = {}
        for (u, v, a, b), (cost, count, p) in states.items():
            for i in range(max(a - 1, 0), min(7, a + 2)):
                for j in range(max(b - 1, 0), min(7, b + 2)):
                    if flags & 2 and i > j:
                        continue
                    s = cost + sum(g[7 * r + k] for k in {i, j})
                    if flags >= 4 and r > 1:
                        s -= 5 * ((i + u != 2 * a) + (j + v != 2 * b))
                    key = a, b, i, j
                    val, n, path = nxt.get(key, (-999, 0, ()))
                    if s > val:
                        nxt[key] = s, count, p + (i, j)
                    elif s == val:
                        nxt[key] = val, n + count, min(path, p + (i, j))
        states = nxt
    best = max(states.values())[0]
    return (
        best,
        sum(n for s, n, _ in states.values() if s == best),
        *min(p for s, _, p in states.values() if s == best),
    )


RECT = """
Each record toggles every cell at Manhattan distance at most w%4 from (r,c)
by XOR with w. Under bit 1 use toroidal distance. Give each cell score value-7.
Choose a nonempty axis-aligned rectangle of height and width <=7. Columns may
wrap, rows may wrap only under bit 2. Under bit 4 require at least one zero
value inside. Emit maximum total score, number of ways and the lexicographically
first (row,column,height,width). Count different starts even for full spans.
If impossible emit just (-1,0).
"""


def paint(rows, flags):
    a = [0] * 49
    for r, c, w in rows:
        d = w % 4
        for i in range(r - d, r + d + 1):
            span = d - abs(i - r)
            for j in range(c - span, c + span + 1):
                if flags & 1 or (0 <= i < 7 and 0 <= j < 7):
                    a[i % 7 * 7 + j % 7] ^= w
    return a


def pixels(rows, flags):
    for k in range(49):
        y, x = divmod(k, 7)
        v = 0
        for r, c, w in rows:
            a, b = abs(r - y), abs(c - x)
            if flags % 2:
                a, b = min(a, 7 - a), min(b, 7 - b)
            if a + b <= w % 4:
                v ^= w
        yield v


def rectangles(g, flags):
    best = -999
    count = 0
    for r in range(7):
        cols = [0] * 7
        empty = [False] * 7
        for h in range(1, 8 if flags & 2 else 8 - r):
            for j in range(7):
                v = g[(r + h - 1) % 7 * 7 + j]
                cols[j] += v - 7
                empty[j] |= not v
            for c in range(7):
                s = 0
                ok = not flags & 4
                for w in range(1, 8):
                    j = (c + w - 1) % 7
                    s += cols[j]
                    ok |= empty[j]
                    if not ok:
                        continue
                    key = (r, c, h, w)
                    if s > best:
                        best, count, choice = s, 0, key
                    if s == best:
                        count += 1
                        choice = min(key, choice)
    return (best, count, *choice) if count else (-1, 0)


def summed(g, flags):
    def integral(fn):
        t = [[0] * 15 for _ in range(15)]
        for i in range(14):
            for j in range(14):
                t[i + 1][j + 1] = (
                    t[i][j + 1] + t[i + 1][j] - t[i][j] + fn(g[7 * (i % 7) + j % 7])
                )
        return lambda i, j, h, w: t[i + h][j + w] - t[i][j + w] - t[i + h][j] + t[i][j]

    s = integral(lambda v: v - 7)
    z = integral(lambda v: v == 0)
    opts = {}
    for i in range(7):
        for j in range(7):
            for h in range(1, 8):
                if not flags & 2 and i + h > 7:
                    break
                for w in range(1, 8):
                    if flags < 4 or z(i, j, h, w):
                        opts.setdefault(s(i, j, h, w), []).append((i, j, h, w))
    if not opts:
        return -1, 0
    val = max(opts)
    return val, len(opts[val]), *opts[val][0]


MST = """
Records bid on undirected edges, ignoring loops. Keep the two cheapest
bids per edge including duplicates. Charge the second lowest when available,
otherwise the only bid. Under bit 1 charge the lowest instead. Mirror weights
and use zero for absent. Find the cheapest spanning tree. Under bit 2 add
4 per edge connecting equal parities. Under bit 4 require degree of vertex
zero exactly two. Emit minimum cost, number of optimal edge sets and a mask
of edges belonging to ALL optima. Bits enumerate pairs (u,v), u<v, in
lexicographic order including absent pairs. If impossible emit (-1,0,0).
"""


def bids(rows, flags):
    book = {}
    for i, j, w in rows:
        if i != j:
            book.setdefault(tuple(sorted((i, j))), []).append(w)
    data = [0] * 49
    for (a, b), vals in book.items():
        data[a * 7 + b] = data[b * 7 + a] = sorted(vals)[
            0 if flags & 1 else min(1, len(vals) - 1)
        ]
    return data


def cheapest(rows, flags):
    import heapq

    for i in range(7):
        for j in range(7):
            q = heapq.nsmallest(
                2 - flags % 2, (w for a, b, w in rows if {a, b} == {i, j} and a != b)
            )
            yield q[-1] if q else 0


def spanning(g, flags):
    from itertools import combinations

    dp = {(tuple(range(7)), 0): (0, 1, 0)}
    for k, (u, v) in enumerate(combinations(range(7), 2)):
        if not g[7 * u + v]:
            continue
        cost = g[7 * u + v] + (4 if flags & 2 and (u + v) % 2 == 0 else 0)
        nxt = dp.copy()
        for (part, d), (c, num, mask) in dp.items():
            a, b = sorted((part[u], part[v]))
            if a == b:
                continue
            key = (
                tuple(a if j == b else j for j in part),
                d + int(u == 0 and bool(flags & 4)),
            )
            price, n, m = nxt.get(key, (999, 0, 0))
            if c + cost < price:
                nxt[key] = c + cost, num, mask | 1 << k
            elif c + cost == price:
                nxt[key] = price, n + num, m & (mask | 1 << k)
        dp = nxt
    return dp.get(((0,) * 7, 2 if flags >= 4 else 0), (-1, 0, 0))


def enumerate_trees(g, flags):
    from itertools import combinations

    edges = [
        (a, b, g[7 * a + b] + 4 * int(bool(flags & 2) and a % 2 == b % 2), 1 << k)
        for k, (a, b) in enumerate(combinations(range(7), 2))
        if g[7 * a + b]
    ]
    best, count, common = 999, 0, 0
    for tree in combinations(edges, 6):
        if flags >= 4 and sum(a == 0 for a, _, _, _ in tree) != 2:
            continue
        price = sum(e[2] for e in tree)
        if price > best:
            continue
        parts = [1 << i for i in range(7)]
        mask = 0
        for a, b, _, bit in tree:
            if parts[a] == parts[b]:
                break
            merged = parts[a] | parts[b]
            parts = [merged if p & merged else p for p in parts]
            mask |= bit
        else:
            if price < best:
                best, count, common = price, 0, mask
            count += 1
            common &= mask
    return (best, count, common) if count else (-1, 0, 0)


def jobs():
    cases = [
        (
            "Timetables with an express pass",
            "time-dependent paths",
            TIMETABLE,
            arcs,
            arc_groups,
            layers,
            walks,
        ),
        (
            "Rotating coverage bids",
            "multicover",
            COVER,
            bands,
            band_count,
            cover,
            subsets,
        ),
        (
            "Antiparallel cut certificates",
            "constrained cuts",
            CUTS,
            channels,
            nets,
            cuts,
            sinksets,
        ),
        (
            "Shift register expressions",
            "interval parsing",
            PARSE,
            rotate,
            backtrack,
            chart,
            trees,
        ),
        ("Expiring preferences", "rank aggregation", VOTES, votes, undo, rank, perms),
        (
            "Dual crane trajectories",
            "joint motion planning",
            PICK,
            deposit,
            shift,
            collect,
            forward,
        ),
        (
            "Wrapping anomaly rectangles",
            "summed area tables",
            RECT,
            paint,
            pixels,
            rectangles,
            summed,
        ),
        (
            "Redundant backbone auctions",
            "spanning tree multiplicity",
            MST,
            bids,
            cheapest,
            spanning,
            enumerate_trees,
        ),
    ]

    def files(a, b):
        return {
            k + ".py": inspect.getsource(f).replace(
                "def " + f.__name__ + "(", "def " + k + "(", 1
            )
            for k, f in (("decode", a), ("plan", b))
        }

    for title, skill, contract, a, b, c, d in cases:
        yield Workload(
            title,
            "Reconstruct the state and solve the exact optimization problem.",
            ("event replay", skill, "tie handling"),
            "decode takes records in order, starts from zeros and returns 49 integers in row-major order "
            "for a 7 by 7 table (row,column). plan takes this flat tuple and returns a flat integer sequence. "
            "Emit indexed results in increasing order.\n" + contract,
            {"probe.py": PROBE},
            {
                "decode.py": "def decode(rows,flags): return []",
                "plan.py": "def plan(g,flags): return []",
            },
            files(a, c),
            files(b, d),
            126 if a != bids else 39,
            (
                ("decode.py", "flags & 1", "0"),
                ("plan.py", "flags & 2", "0"),
                ("plan.py", "flags & 4", "0"),
            ),
        )
