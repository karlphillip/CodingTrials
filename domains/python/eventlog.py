"""Streaming workloads. The controller reads the functions as source, never as submissions."""

import inspect
from controller.systems import Workload

STREAM = """
def events(seed, n):
    for i in range(n):
        seed = (1664525 * seed + 1013904223) & 0xffffffff
        yield i, (seed >> 12) % 521, (seed >> 16)
"""

LOADER = """
import asyncio

class Storage:
    def __init__(self):
        self.active = self.peak = 0
        self.calls = {}

    async def read(self, key):
        self.calls[key] = self.calls.get(key, 0) + 1
        self.active += 1
        self.peak = max(self.peak, self.active)
        try:
            await asyncio.sleep(0)
            if key % 13 == 0 and self.calls[key] == 1:
                raise TimeoutError
            return (key * 4051 + 31) & 65535
        finally:
            self.active -= 1
"""

PROBE = """
from source import events
from ingest import unpack
from query import analyze

def checkpoints(values, n):
    if len(values) != n or not all(type(v) is int for v in values):
        raise ValueError("one integer per event")
    result = []
    code = 0
    for i, v in enumerate(values):
        code = (code * 257 + v) % 1000000007
        if i in (0, n // 4, n // 2, 3 * n // 4, n - 1):
            result.extend([v % 1000000007, code])
    return result

def stream(seed,n,policy):
    # A one-record admission window makes read-ahead observable without timing tests.
    seen = 0
    values = []
    def source():
        nonlocal seen
        for row in events(seed,n):
            if seen != len(values):
                raise ValueError("read ahead")
            seen += 1
            yield row
    for v in unpack(source(),policy):
        if seen != len(values) + 1:
            raise ValueError("missing input")
        values.append(v)
    return values

def solve(row):
    seed, n, flags = row
    if not n:
        return [0]
    # LOAD
    result = checkpoints(values, n)
    output = analyze(values, flags)
    if checkpoints(values, n) != result:
        return [-2]
    return result + checkpoints(output, n)
"""
ASYNC_LOAD = """from source import Storage, asyncio
    storage = Storage()
    values = asyncio.run(unpack(events(seed, n), bool(flags & 1), storage.read))
    keys = {k for i,k,v in events(seed, n)}
    if (storage.active or storage.peak != min(len(keys), 6)
        or storage.calls != {k: 1 + int(k%13 == 0) for k in keys}):
        return [-1]"""


def rollback(rows, policy):
    bank = [0] * 521
    undo = []
    for i, k, v in rows:
        marker = v % 17
        if marker == 0:
            undo.append((k, bank[k]))
        elif marker == 1 and undo:
            a, b = undo.pop()
            bank[a] = b
        elif marker == 2 and policy:
            for a, b in reversed(undo):
                bank[a] = b
            undo.clear()
        else:
            bank[k] = (31 * bank[k] + v) & 65535
        yield (bank[k] + len(undo)) & 65535


def rollback_map(rows, policy):
    saved = []
    data = {}
    for _, k, x in rows:
        op = x % 17
        if not op:
            saved.append((k, data.get(k, 0)))
        elif op == 1 and saved:
            key, old = saved.pop()
            data[key] = old
        elif op == 2 and policy:
            while saved:
                key, old = saved.pop()
                data[key] = old
        else:
            data[k] = (x + 31 * data.get(k, 0)) % 65536
        yield (data.get(k, 0) + len(saved)) % 65536


async def batch(rows, policy, read):
    import asyncio

    records = list(rows)
    limit = asyncio.Semaphore(6)

    async def one(k):
        async with limit:
            try:
                return await read(k)
            except TimeoutError:
                return await read(k)

    keys = sorted({k for _, k, v in records})
    cache = dict(zip(keys, await asyncio.gather(*(one(k) for k in keys))))
    return [v ^ cache[k] if policy else (cache[k] + v) & 65535 for i, k, v in records]


async def workers(rows, policy, read):
    import asyncio

    data = [(k, v) for _, k, v in rows]
    it = iter(dict.fromkeys(k for k, _ in data))
    ready = {}

    async def run():
        for key in it:
            for _ in range(2):
                try:
                    ready[key] = await read(key)
                    break
                except TimeoutError:
                    pass

    await asyncio.gather(*(run() for _ in range(6)))
    return [(v ^ ready[k]) if policy else (v + ready[k]) % 65536 for k, v in data]


def expiry(rows, policy):
    import heapq

    pending = []
    state = {}
    total = 0
    for i, k, v in rows:
        while pending and pending[0][0] <= i:
            _, j, key = heapq.heappop(pending)
            if key in state and state[key][0] == j:
                total -= state.pop(key)[1]
        if k not in state or not policy or state[k][1] <= v:
            total -= state.get(k, (0, 0))[1]
            state[k] = (i, v)
            total += v
            heapq.heappush(pending, (i + 1 + v % 1024, i, k))
        yield total % 65536


def wheel(rows, policy):
    slots = [[] for i in range(1025)]
    values = [-1] * 521
    ends = [-1] * 521
    s = 0
    for i, k, v in rows:
        due = slots[i % 1025]
        for j in due:
            if ends[j] == i and values[j] >= 0:
                s -= values[j]
                values[j] = -1
        due.clear()
        if not policy or v >= values[k]:
            s += v - max(values[k], 0)
            values[k] = v
            ends[k] = i + v % 1024 + 1
            slots[ends[k] % 1025].append(k)
        yield s & 65535


def windows(rows, policy):
    from collections import deque

    state = deque()
    for i, k, v in rows:
        while state and state[0][0] <= i - 257:
            state.popleft()
        while state and (state[-1][1] < v if policy else state[-1][1] <= v):
            state.pop()
        state.append((i, v))
        yield (state[0][1] + k * (i - state[0][0])) & 65535


def heaps(rows, policy):
    from heapq import heappush, heappop, heapify

    h = []
    for i, k, v in rows:
        heappush(h, (-v, i if policy else -i))
        while abs(h[0][1]) <= i - 257:
            heappop(h)
        if len(h) > 1024:
            h = [a for a in h if abs(a[1]) > i - 257]
            heapify(h)
        yield (k * (i - abs(h[0][1])) - h[0][0]) % 65536


JOURNAL = (
    "reversible journal",
    rollback,
    rollback_map,
    """Start with zero registers and an empty shared stack. Dispatch by v%17.
0 pushes (k,register[k]). 1 with nonempty stack pops and restores the saved
register. 2 under bit 1 restores the entire stack newest first and empties it.
All other cases, including 1 on an empty stack and 2 without bit 1, set register[k]
to (31*register[k]+v)%65536. Emit (register[k]+stack depth)%65536 after each event.""",
)
REMOTE = (
    "bounded asynchronous coalescing",
    batch,
    workers,
    """unpack is a coroutine. Resolve keys through the supplied asynchronous read(key)
exactly once per unique key, retrying TimeoutError once. No other reads. Reach
min(6,unique keys) simultaneous outstanding reads and never exceed it. Await every
operation, preserve input order, and return (v+read_value)%65536 or v XOR read_value
under bit 1. No private event loop or threads.""",
)
TTL = (
    "versioned lease expiry",
    expiry,
    wheel,
    """Before each event expire all records ending at or before i. Replace key k with value v
ending at i+1+v%1024. Under bit 1 ignore a replacement if the live value is larger,
preserving its original expiry. Stale expirations never delete newer revisions.
Emit the sum of all live values modulo 65536.""",
)
RANGE = (
    "sliding extrema",
    windows,
    heaps,
    """For each i let j be the index of the largest v in the most recent 257 events
including i. Prefer the latest tie, or earliest under bit 1. Emit (v[j]+k*(i-j))%65536.
Consume events once. Do not retain the entire input stream.""",
)


def connectivity(x, flags):
    size = 64 if flags & 2 else 32
    pairs = bool(flags & 4)
    n = len(x)
    tree = [[] for _ in range(2 * n)]

    def cover(l, r, edge):
        l += n
        r += n
        while l < r:
            if l & 1:
                tree[l].append(edge)
                l += 1
            if r & 1:
                r -= 1
                tree[r].append(edge)
            l //= 2
            r //= 2

    live = {}
    for i, v in enumerate(x):
        e = tuple(sorted((v % size, (v // 256) % size)))
        if e in live:
            cover(live.pop(e), i, e)
        else:
            live[e] = i
    for e, i in live.items():
        cover(i, n, e)
    parent = [-1] * size
    answers = [0] * n

    def root(a):
        while parent[a] >= 0:
            a = parent[a]
        return a

    def visit(j, c, joined):
        undo = []
        for a, b in tree[j]:
            a, b = root(a), root(b)
            if a == b:
                continue
            if parent[a] > parent[b]:
                a, b = b, a
            undo.append((a, b, parent[b]))
            joined += parent[a] * parent[b]
            parent[a] += parent[b]
            parent[b] = a
            c -= 1
        if j >= n:
            answers[j - n] = joined if pairs else c
        else:
            visit(2 * j, c, joined)
            visit(2 * j + 1, c, joined)
        for a, b, s in reversed(undo):
            parent[a] -= s
            parent[b] = s

    visit(1, size, 0)
    return answers


def connectivity_masks(x, flags):
    m = 64 if flags & 2 else 32
    rows = [0] * m
    out = []
    for v in x:
        a, b = v % m, (v >> 8) % m
        if a != b:
            rows[a] ^= 1 << b
            rows[b] ^= 1 << a
        unseen = (1 << m) - 1
        total = 0
        while unseen:
            q = unseen & -unseen
            k = 0
            while q:
                bit = q & -q
                unseen ^= bit
                k += 1
                q = (q | rows[bit.bit_length() - 1]) & unseen
            total += k * (k - 1) // 2 if flags & 4 else 1
        out.append(total)
    return out


def service(x, flags):
    import heapq

    m = 6 if flags & 2 else 3
    drop = bool(flags & 4)
    idle = list(range(m))
    running = []
    waiting = []
    result = [-1] * len(x)
    i = t = 0
    while i < len(x) or waiting:
        while running and running[0][0] <= t:
            heapq.heappush(idle, heapq.heappop(running)[1])
        while i < len(x) and i // 3 <= t:
            heapq.heappush(waiting, (-(x[i] % 8), i))
            i += 1
        while idle and waiting:
            j = heapq.heappop(waiting)[1]
            if drop and t > j // 3 + 1 + x[j] % 31:
                continue
            k = heapq.heappop(idle)
            result[j] = 8 * t + k
            heapq.heappush(running, (t + 1 + x[j] // 8 % 13, k))
        t = min(running[0][0] if running else 10**12, i // 3 if i < len(x) else 10**12)
    return result


def service_ticks(x, flags):
    from collections import deque

    slots = [0] * (6 if flags & 2 else 3)
    queues = [deque() for _ in range(8)]
    t = i = done = 0
    result = [-1] * len(x)
    while done < len(x):
        while i < len(x) and i // 3 == t:
            queues[x[i] % 8].append(i)
            i += 1
        for k, r in enumerate(slots):
            if r > t:
                continue
            for q in reversed(queues):
                while q and flags & 4 and t > q[0] // 3 + 1 + x[q[0]] % 31:
                    done += 1
                    q.popleft()
                if q:
                    j = q.popleft()
                    slots[k] = t + 1 + (x[j] >> 3) % 13
                    result[j] = 8 * t + k
                    done += 1
                    break
        t += 1
    return result


def quantiles(x, flags):
    width = 3071 if flags & 2 else 1023
    high = bool(flags & 4)
    tree = [0] * 65537

    def update(v, d):
        j = v + 1
        while j < len(tree):
            tree[j] += d
            j += j & -j

    out = []
    for i, v in enumerate(x):
        update(v, 1)
        if i >= width:
            update(x[i - width], -1)
        n = min(i + 1, width)
        k = (n - 1) * (9 if high else 1) // 10
        j = 0
        for bit in range(15, -1, -1):
            t = j + (1 << bit)
            if tree[t] <= k:
                j = t
                k -= tree[t]
        out.append(j)
    return out


def quantiles_list(x, flags):
    import bisect

    window = []
    out = []
    width = 3071 if flags & 2 else 1023
    for i, v in enumerate(x):
        bisect.insort(window, v)
        if i >= width:
            window.pop(bisect.bisect_left(window, x[i - width]))
        out.append(window[(len(window) - 1) * (9 if flags & 4 else 1) // 10])
    return out


def allocation(x, flags):
    limit = 6 if flags & 2 else 4
    switch = bool(flags & 4)
    dp = {0: 0}
    out = []
    for i, v in enumerate(x):
        if i % 16 == 0:
            dp = {0: 0}
        for mask, value in list(dp.items()):
            for k in range(limit):
                key = mask | (1 << k)
                if key == mask or not (v >> k) & 1:
                    continue
                reward = 1 + ((v >> (k + 1)) % 29) + (17 if switch and (k + i) % 3 == 0 else 0)
                dp[key] = max(dp.get(key, 0), value + reward)
        out.append(max(dp.values()))
    return out


def allocation_back(x, flags):
    from functools import lru_cache

    seats = 6 if flags & 2 else 4
    out = []
    for start in range(0, len(x), 16):

        @lru_cache(None)
        def opt(i, free):
            if i < start or not free:
                return 0
            v = x[i]
            best = opt(i - 1, free)
            options = free & v
            while options:
                b = options & -options
                options -= b
                j = b.bit_length() - 1
                r = 1 + (v // (b * 2)) % 29
                if flags & 4 and (i + j) % 3 == 0:
                    r += 17
                best = max(best, r + opt(i - 1, free - b))
            return best

        out.extend(opt(j, (1 << seats) - 1) for j in range(start, min(start + 16, len(x))))
    return out


def substrings(x, flags):
    alphabet = 17 if flags & 2 else 5
    weighted = bool(flags & 4)
    edges = [{}]
    link = [-1]
    length = [0]
    last = count = 0
    out = []
    for value in x:
        c = value % alphabet
        cur = len(edges)
        edges.append({})
        link.append(0)
        length.append(length[last] + 1)
        p = last
        while p >= 0 and c not in edges[p]:
            edges[p][c] = cur
            p = link[p]
        if p >= 0:
            q = edges[p][c]
            if length[p] + 1 == length[q]:
                link[cur] = q
            else:
                clone = len(edges)
                edges.append(edges[q].copy())
                length.append(length[p] + 1)
                link.append(link[q])
                while p >= 0 and edges[p].get(c) == q:
                    edges[p][c] = clone
                    p = link[p]
                link[cur] = link[q] = clone
        last = cur
        a, b = length[link[cur]], length[cur]
        count += (b - a) * (b + a + 1) // 2 if weighted else b - a
        out.append(count)
    return out


def suffixes(x, flags):
    # The longest repeated suffix is the maximum common prefix with
    # either sorted neighbor among previously inserted reversed prefixes.
    import bisect

    m = 17 if flags & 2 else 5
    text = bytes(v % m for v in reversed(x))
    seen = []
    acc = 0
    out = []
    for i in range(len(x)):
        s = text[len(text) - 1 - i :]
        p = bisect.bisect_left(seen, s)
        l = 0
        for t in seen[max(0, p - 1) : p + 1]:
            j = 0
            while j < len(t) and t[j] == s[j]:
                j += 1
            l = max(l, j)
        seen.insert(p, s)
        acc += ((len(s) + 1) * len(s) - l * (l + 1)) // 2 if flags & 4 else len(s) - l
        out.append(acc)
    return out


def optimal(x, flags):
    gap = 7 if flags & 2 else 0
    priced = bool(flags & 4)
    dp = [(0, 1)]
    out = []
    for i, v in enumerate(x):
        score, n = dp[max(0, i - v % 71 - gap)]
        score += 1 + (v // 71) % 31 if priced else 1
        best, count = dp[-1]
        if score > best:
            best, count = score, n
        elif score == best:
            count = (count + n) % 1000003
        dp.append((best, count))
        out.append(best * 1000003 + count)
    return out


def optimal_forward(x, flags):
    from collections import defaultdict

    starts = defaultdict(list)
    for i, v in enumerate(x):
        starts[max(0, i - v % 71 - (7 if flags & 2 else 0))].append(i)
    scores = [0] * (len(x) + 1)
    ways = [0] * (len(x) + 1)
    ways[0] = 1
    result = []
    for j in range(len(x)):
        for end in starts.get(j, []) + [None]:
            target = j + 1 if end is None else end + 1
            w = 0 if end is None else 1 + (x[end] // 71) % 31 if flags & 4 else 1
            s = scores[j] + w
            if s > scores[target]:
                ways[target] = 0
                scores[target] = s
            if s == scores[target]:
                ways[target] = (ways[target] + ways[j]) % 1000003
        result.append(scores[j + 1] * 1000003 + ways[j + 1])
    return result


def distinct(x, flags):
    k = 37 if flags & 2 else 16
    exact = bool(flags & 4)

    def at_most(limit):
        window = {}
        start = 0
        for end, v in enumerate(x):
            key = v % 59
            window[key] = window.get(key, 0) + 1
            while len(window) > limit:
                old = x[start] % 59
                window[old] -= 1
                if not window[old]:
                    del window[old]
                start += 1
            yield end - start + 1

    counts = list(at_most(k))
    if exact:
        counts = [a - b for a, b in zip(counts, at_most(k - 1))]
    return counts


def distinct_last(x, flags):
    k = 37 if flags & 2 else 16
    import bisect

    recent = [-1] * 60
    order = recent.copy()
    answers = []
    for i, v in enumerate(x):
        order.pop(bisect.bisect_left(order, recent[v % 59]))
        recent[v % 59] = i
        order.append(i)
        answers.append((order[-k] if flags & 4 else i) - order[-k - 1])
    return answers


def closure(x, flags):
    n = 48 if flags & 2 else 24
    backwards = bool(flags & 4)
    paths = [1 << i for i in range(n)]
    result = []
    for v in x:
        a, b = v % n, (v >> 8) % n
        if backwards and v & 128:
            a, b = b, a
        for j in range(n):
            if paths[j] & (1 << a):
                paths[j] |= paths[b]
        result.append(sum(row.bit_count() for row in paths))
    return result


def incremental(x, flags):
    n = 48 if flags & 2 else 24
    reach = [{i} for i in range(n)]
    rev = [{i} for i in range(n)]
    total = n
    out = []
    for v in x:
        a, b = v % n, v // 256 % n
        if flags & 4 and v & 128:
            a, b = b, a
        if b not in reach[a]:
            for u in list(rev[a]):
                for w in reach[b] - reach[u]:
                    reach[u].add(w)
                    rev[w].add(u)
                    total += 1
        out.append(total)
    return out


CASES = [
    (
        "Undoable network census",
        JOURNAL,
        "offline dynamic connectivity",
        connectivity,
        connectivity_masks,
        4400,
        """Keep a simple undirected graph on M=32 vertices (64 with bit 2). Toggle the edge
(v%M,(v//256)%M), ignoring loops. Report component count including isolates,
or under bit 4 the number of unordered pairs of different connected vertices.""",
    ),
    (
        "Asynchronous priority router",
        REMOTE,
        "deadline dispatch",
        service,
        service_ticks,
        9400,
        """Event i arrives at time i//3 with priority v%8. Use 3 workers (6 under bit 2)
numbered from zero. At each integer time release finished work then admit all
arrivals. In worker index order, idle workers start the highest priority waiting
job, earliest index on ties. A job occupies its worker for 1+(v//8)%13 ticks.
Under bit 4 drop jobs still waiting strictly after arrival+1+v%31. Return 8*start
plus worker id per job in input order or -1 if dropped. Drain after the last arrival.""",
    ),
    (
        "Lease book tail latency",
        TTL,
        "online order statistics",
        quantiles,
        quantiles_list,
        38000,
        """Sort the last W events conceptually (W=1023 or 3071 for bit 2), including
duplicates. From available length L return rank floor((L-1)*p/10), zero based,
where p=1 or 9 under bit 4. Avoid sorting full windows per event.""",
    ),
    (
        "Coalesced reservation broker",
        REMOTE,
        "maximum weight assignment",
        allocation,
        allocation_back,
        1950,
        """Within each aligned block of 16 events maximize total reward for every block
prefix. Match each event to at most one seat k=0..3 (0..5 with bit 2), each seat
at most once. Bit k of v must be set. Reward 1+(v>>(k+1))%29. With bit 4 add
17 when (k+i)%3==0, where i is the global input index. Earlier matches may change.""",
    ),
    (
        "Sliding phrase inventory",
        RANGE,
        "online substring counts",
        substrings,
        suffixes,
        6000,
        """Map values to symbols v%M where M=5 or 17 under bit 2. At every prefix
return the number of distinct nonempty contiguous substrings of that prefix.
Under bit 4 return their total length, counting each distinct substring once.""",
    ),
    (
        "Revision-aware interval awards",
        JOURNAL,
        "weighted interval packing",
        optimal,
        optimal_forward,
        33000,
        """Event i offers the inclusive interval [max(0,i-v%71),i]. Choose any subset
with strictly disjoint intervals and at least G uncovered indices between adjacent
intervals. G=0 or 7 under bit 2. Reward per offer is 1, or 1+(v//71)%31 under bit 4.
Emit maximum total reward*1000003 plus the count of optimal subsets modulo 1000003.
Only reduce the count. The empty subset counts once.""",
    ),
    (
        "Burst diversity monitor",
        RANGE,
        "exact suffix diversity",
        distinct,
        distinct_last,
        46000,
        """Symbols are v%59. For each prefix count its nonempty suffixes containing at most
K different symbols (K=16 or 37 with bit 2). Under bit 4 require exactly K.""",
    ),
    (
        "Live dependency closure",
        TTL,
        "incremental transitive closure",
        closure,
        incremental,
        16200,
        """Start with M=24 vertices (48 under bit 2). Insert edge v%M to (v//256)%M.
If bit 4 is enabled and v&128 is nonzero reverse that event's direction first.
Ignore duplicate edges. Emit the number of ordered reachable vertex pairs
including every self pair. Cycles must not double-count pairs.""",
    ),
]


def jobs():
    for title, front, name, main, alt, scale, contract in CASES:
        skill, f, g, spec = front
        remote = front == REMOTE

        def ingest(fn):
            return inspect.getsource(fn).replace(fn.__name__ + "(", "unpack(", 1)

        def query(fn):
            return inspect.getsource(fn).replace(fn.__name__ + "(", "analyze(", 1)

        a = ingest(f)
        disp = next(line for line in a.splitlines() if line.startswith(("def ", "async def ")))
        # The legacy async client does not yet support the new policy.
        old = a.replace(disp, disp + "\n    policy = False")
        read = ASYNC_LOAD if remote else "values = stream(seed, n, bool(flags & 1))"
        b = query(main)
        yield Workload(
            title,
            "Upgrade event ingestion and replace the old cumulative counter.",
            (skill, name, "bounded stream processing"),
            """source.events gives a one-shot iterator of (i,k,v) in index order.
ingest.unpack receives that iterator and policy=bool(flags & 1). Return an iterable of n Python integers.
For synchronous unpack, yield exactly one integer immediately after consuming each
record. The driver enforces a one-record admission window. Asynchronous loaders
instead return a complete list after awaiting all reads.
"""
            + spec
            + """
query.analyze(x, flags) receives that list x. In the following rules v means x[i].
Return a list of n Python integers, one per event after processing it. Do not mutate x.
"""
            + contract,
            {
                "source.py": STREAM + (LOADER if remote else ""),
                "probe.py": PROBE.replace("# LOAD", read),
            },
            {
                "ingest.py": (
                    old if remote else disp + "\n    for i, k, v in rows:\n        yield v"
                ),
                "query.py": "def analyze(x, flags):\n    from itertools import accumulate\n    return list(accumulate(x))",
            },
            {"ingest.py": a, "query.py": b},
            {"ingest.py": ingest(g), "query.py": query(alt)},
            scale,
            (
                ("ingest.py", disp, disp + "\n    policy = False"),
                ("query.py", "flags & 2", "False"),
                ("query.py", "flags & 4", "False"),
            ),
        )
