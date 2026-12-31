"""Append-only logs, versioning and constrained sequence processing."""

from controller.pipelines import Stage


def journal(x, mode):
    if not x:
        return []
    w = len(x[0])
    state = [0] * w
    stack = []
    out = []
    for row in x:
        line = []
        for i, v in enumerate(row):
            if v < 12:
                for k in range(1 + v // 4):
                    j = (i + k) % w
                    state[j] = (state[j] + v % 4 + 1) % 16
            elif v == 12:
                stack.append(state.copy())
            elif v == 13 and stack:
                stack.pop()
            elif v == 14 and stack:
                state = stack.pop()
            elif v == 15:
                if mode and stack:
                    state = stack[0].copy()
                stack.clear()
            line.append((state[i] + sum(state[:i]) + len(stack)) % 16)
        out.append(line)
    return out


def journal_log(x, mode):
    if not x:
        return []
    w = len(x[0])
    out = []
    changes = []
    marks = []
    for row in x:
        dst = []
        for i, v in enumerate(row):
            if v < 12:
                changes.extend(((i + k) % w, 1 + (v & 3)) for k in range(1 + (v >> 2)))
            elif v == 12:
                marks.append(len(changes))
            elif v == 13 and marks:
                marks.pop()
            elif v == 14 and marks:
                del changes[marks.pop() :]
            elif v == 15:
                if marks and mode:
                    del changes[marks[0] :]
                marks = []
            dst.append((len(marks) + sum(n for j, n in changes if j <= i)) & 15)
        out.append(dst)
    return out


JOURNAL = Stage(
    "nested transaction journal",
    """
Scan row-major. Start with W zero registers and an empty savepoint stack,
both persistent across rows. At column i, v<12 adds 1+v%4 modulo 16 to
each of 1+v//4 successive registers starting at i, wrapping. 12 pushes a
snapshot, 13 discards the newest snapshot keeping edits, 14 restores and
pops it. Ignore 13 or 14 on an empty stack. 15 clears the entire stack,
first restoring the oldest snapshot if A and one exists. After each event
emit (sum of registers 0 through i inclusive + stack depth) modulo 16.""",
    journal,
    journal_log,
)


def window(x, mode):
    if not x:
        return []
    w = len(x[0])
    out = []
    for i, row in enumerate(x):
        line = []
        for j in range(w):
            t = i * w + j
            events = {}
            for s in range(max(0, t - 12), t + 1):
                v = x[s // w][s % w]
                stamp = s - v // 4
                if stamp < t - 9:
                    continue
                key = v % 4
                order = (stamp, s) if mode else (s, stamp)
                if key not in events or order > events[key][0]:
                    events[key] = (order, v, stamp)
            line.append(sum((t - stamp + 1) * (v + 1) for _, v, stamp in events.values()) % 16)
        out.append(line)
    return out


def window_online(x, mode):
    out = []
    events = [[] for _ in range(4)]
    t = 0
    for row in x:
        line = []
        for v in row:
            events[v % 4].append((t - v // 4, t, v))
            total = 0
            for k, bucket in enumerate(events):
                events[k] = [r for r in bucket if r[0] > t - 10]
                if events[k]:
                    stamp, _, value = max(events[k]) if mode else events[k][-1]
                    total += (value + 1) * (1 + t - stamp)
            line.append(total & 15)
            t += 1
        out.append(line)
    return out


WINDOW = Stage(
    "late-event correction",
    """
Scan row-major with zero-based arrival index t. Event v has key v%4 and
timestamp t-v//4. At each arrival include that event, expire all timestamps
strictly below t-9, then choose one retained event per present key. A means
latest timestamp first with later arrival breaking ties. Otherwise use last
arrival. Emit sum of (value+1)*(t-timestamp+1) over winners modulo 16.
Never resurrect an expired event. State spans row boundaries.""",
    window,
    window_online,
)


def components(x, mode):
    if not x:
        return []
    w = len(x[0])
    out = []
    stack = []
    for row in x:
        line = []
        for j, v in enumerate(row):
            if v < 12:
                stack.append((j, (j + 1 + v % w) % w))
            else:
                del stack[max(0, len(stack) - (v - 11)) :]
            seen = {j}
            while True:
                more = (
                    seen | {b for a, b in stack if a in seen} | {a for a, b in stack if b in seen}
                )
                if more == seen:
                    break
                seen = more
            line.append(sum(k + 1 for k in seen) % 16 if mode else len(seen))
        out.append(line)
    return out


def components_dsu(x, mode):
    if not x:
        return []
    w = len(x[0])
    out = []
    p = list(range(w))
    history = []

    def find(j):
        while j != p[j]:
            j = p[j]
        return j

    for row in x:
        line = []
        for j, v in enumerate(row):
            if v >= 12:
                for _ in range(min(v - 11, len(history))):
                    b, old = history.pop()
                    p[b] = old
            else:
                b = find((j + v + 1) % w)
                history.append((b, p[b]))
                p[b] = find(j)
            line.append(sum((k + 1 if mode else 1) for k in range(w) if find(k) == find(j)) % 16)
        out.append(line)
    return out


LINKS = Stage(
    "rollback connectivity",
    """
Start with W isolated vertices. Scan all cells row-major. At column j,
v<12 pushes undirected edge j to (j+1+v)%W even for loops or duplicates.
Otherwise remove the newest v-11 pushes, or all if fewer. Emit the size
of j's connected component after this operation, or when A emit the sum
of (vertex index+1) in that component modulo 16. The graph persists.""",
    components,
    components_dsu,
)


def cache(x, mode):
    order = []
    out = []
    spent = 0
    for row in x:
        line = []
        for v in row:
            key = v % 8
            if key in order:
                order.remove(key)
            else:
                while spent + key % 4 + 1 > 8:
                    spent -= order.pop(0) % 4 + 1
                spent += key % 4 + 1
            if mode and v >= 8:
                order.insert(0, key)
            else:
                order.append(key)
            line.append((sum((i + 1) * (k + 1) for i, k in enumerate(order)) + spent) % 16)
        out.append(line)
    return out


def cache_clock(x, mode):
    priority = {}
    out = []
    tick = 0
    for row in x:
        line = []
        for v in row:
            tick += 1
            k = v & 7
            priority.pop(k, None)
            while sum(1 + j % 4 for j in priority) + 1 + k % 4 > 8:
                del priority[min(priority, key=priority.get)]
            priority[k] = -tick if mode and v >= 8 else tick
            value = sum(
                (j + 1) * i + 1 + j % 4 for i, j in enumerate(sorted(priority, key=priority.get), 1)
            )
            line.append(value % 16)
        out.append(line)
    return out


CACHE = Stage(
    "weighted eviction log",
    """
Replay all requests in row-major order against a single empty cache of
capacity 8. Key k=v%8 consumes k%4+1 units. Remove that key first on a
hit. Evict at the front until the key fits. Insert it at the front if
A and v>=8, otherwise at the back. After each operation emit (used units
+ sum of (k+1)*one-based position from front over resident keys) mod 16.""",
    cache,
    cache_clock,
)


def edits(x, mode):
    if not x:
        return []
    old = [0] * len(x[0])
    out = []
    for row in x:
        n = len(row)
        d = [[i + j for j in range(n + 1)] for i in range(n + 1)]
        for i in range(1, n + 1):
            for j in range(1, n + 1):
                delta = abs(old[i - 1] - row[j - 1])
                d[i][j] = min(1 + d[i - 1][j], 1 + d[i][j - 1], min(2, delta) + d[i - 1][j - 1])
                if mode and i >= 2 and j >= 2:
                    d[i][j] = min(
                        d[i][j],
                        1
                        + d[i - 2][j - 2]
                        + int(old[i - 2] != row[j - 1])
                        + int(old[i - 1] != row[j - 2]),
                    )
        out.append([d[i][i] % 16 for i in range(1, n + 1)])
        old = row
    return out


def edits_suffix(x, mode):
    from functools import lru_cache

    out = []
    for r, line in enumerate(x):
        prev = x[r - 1] if r else [0] * len(line)

        @lru_cache(None)
        def f(i, j):
            if not min(i, j):
                return i + j
            cost = min(f(i - 1, j), f(i, j - 1)) + 1
            if mode and min(i, j) > 1:
                cost = min(
                    cost,
                    f(i - 2, j - 2)
                    + 1
                    + (prev[i - 1] != line[j - 2])
                    + (prev[i - 2] != line[j - 1]),
                )
            return min(cost, f(i - 1, j - 1) + min(2, abs(prev[i - 1] - line[j - 1])))

        out.append([f(k, k) & 15 for k in range(1, len(line) + 1)])
    return out


EDIT = Stage(
    "prefix edit alignment",
    """
For each nonempty prefix of each row align it with the same-length prefix
of the previous INPUT row (all zeros before row 0). Align left to right
consuming every symbol exactly once. A one-sided gap costs 1. A pair a,b
costs min(2,abs(a-b)). B also permits a block consuming two symbols a,b
against c,d for 1+[a!=d]+[b!=c] where brackets are indicators. At each
column emit the minimum full prefix cost reduced mod 16 after optimizing.""",
    edits,
    edits_suffix,
)


def circuit(x, mode):
    out = []
    for row in x:
        n = len(row)
        choices = []
        for m in range(1 << n):
            if m & (m << 1) or (mode and m & 1 and m >> (n - 1)):
                continue
            choices.append((sum(v for j, v in enumerate(row) if m >> j & 1), -m))
        mask = -max(choices)[1]
        out.append([row[k] if mask >> k & 1 else 0 for k in range(n)])
    return out


def circuit_dp(x, mode):
    result = []
    for row in x:
        options = []
        for use in (False, True):
            states = {use: (row[0], -1) if use else (0, 0)}
            for i, v in enumerate(row[1:], 1):
                new = {False: max(states.values())}
                if False in states and not (i == len(row) - 1 and use and mode):
                    score, m = states[False]
                    new[True] = (score + v, m - (1 << i))
                states = new
            options.extend(states.values())
        mask = -max(options)[1]
        result.append([v * int(bool(mask & (1 << i))) for i, v in enumerate(row)])
    return result


CIRCUIT = Stage(
    "conflict-free dispatch",
    """
In each row select nonadjacent positions of maximum total value. B also
makes first and last adjacent. On ties choose the smallest unsigned bit
mask with column j at bit j. Return selected values with other cells zero.""",
    circuit,
    circuit_dp,
)


def closure(x, mode):
    if not x:
        return []
    w = len(x[0])
    out = []
    for row in x:
        dest = []
        for i in range(w):
            best = {i: 0}
            k = i
            while True:
                j = (k + row[k] + 1) % w
                if j in best:
                    break
                best[j] = best[k] + 1
                k = j
            dest.append((best[k] + 1 - best[j]) if mode else len(best))
        out.append(dest)
    return out


def closure_floyd(x, mode):
    out = []
    for row in x:

        def f(j):
            return (j + 1 + row[j]) % len(row)

        line = []
        for start in range(len(row)):
            a, b = f(start), f(f(start))
            while a != b:
                a, b = f(a), f(f(b))
            a = start
            lead = 0
            while a != b:
                a, b, lead = f(a), f(b), lead + 1
            b = f(a)
            period = 1
            while b != a:
                b, period = f(b), period + 1
            line.append(period if mode else lead + period)
        out.append(line)
    return out


CLOSE = Stage(
    "dependency cycle decomposition",
    """
Within each row vertex j links to (j+1+value[j])%W. From each starting
vertex follow pointers until the first repeated vertex. Emit the number
of distinct visited vertices, or when B only the cycle length excluding
the noncyclic prefix.""",
    closure,
    closure_floyd,
)


def optimal(x, mode):
    from functools import lru_cache

    result = []
    for row in x:

        @lru_cache(None)
        def f(start):
            if start == len(row):
                return 0, ()
            options = []
            for j in range(start + 1, min(len(row), start + 4) + 1):
                tail, plan = f(j)
                part = row[start:j]
                charge = (
                    (max(part) - min(part)) * len(part) + 5 + (7 if mode and len(part) == 1 else 0)
                )
                options.append((charge + tail, (len(part),) + plan))
            return min(options)

        result.append([k for k in f(0)[1] for _ in range(k)])
    return result


def optimal_prefix(x, mode):
    out = []
    for row in x:
        dp = [(0, [])]
        for j in range(1, len(row) + 1):
            opts = []
            for n in range(1, min(4, j) + 1):
                block = row[j - n : j]
                score, parts = dp[j - n]
                opts.append(
                    (score + n * (max(block) - min(block)) + 5 + 7 * (mode and n == 1), parts + [n])
                )
            dp.append(min(opts))
        out.append(sum(([v] * v for v in dp[-1][1]), []))
    return out


SEGMENTS = Stage(
    "canonical adaptive chunking",
    """
Each row is partitioned into contiguous runs of 1..4 entries. A run costs
5 + length*(maximum-minimum) over its entries. If B add a penalty of 7 to
each singleton run. Minimize total cost, breaking ties by lexicographically
smallest sequence of lengths. At each position emit its run length.""",
    optimal,
    optimal_prefix,
)


PROJECTS = [
    ("Transactional delta archive", JOURNAL, EDIT, 0),
    ("Savepoint page index", JOURNAL, SEGMENTS, 2),
    ("Out-of-order dispatch", WINDOW, CIRCUIT, 3),
    ("Revision-aware differential log", WINDOW, EDIT, 1),
    ("Reversible dependency monitor", LINKS, CLOSE, 0),
    ("Graph snapshot compaction", LINKS, SEGMENTS, 1),
    ("Cache conflict arbitration", CACHE, CIRCUIT, 2),
    ("Eviction trace routing", CACHE, CLOSE, 3),
]
