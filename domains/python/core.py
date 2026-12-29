"""Stateful services and data pipelines. Inputs are small, dependency-free JSON documents."""

from controller.core.catalog import project

R = range(24)


@project("py31", 1, "Overlapping feature rollouts", """
    Configuration writes [lo,hi,flag] replace earlier values on the half-open integer
    interval [lo,hi). Flag 0 deletes. Emit sorted [lo,hi,flag,...] for the final
    nonzero spans, merging touching equal flags. Endpoints can be negative, equal or
    as large as 10^12. Never allocate in proportion to the coordinate range.""",
    [[[0, 5, 1]]] + [[[-i, 9 + i, 1], [1, i + 3, 2], [i, i + 4, i % 3],
                     [9 + i, 10**12 if i >= 16 else i + 10, 1], [i, i, 3]]
                    for i in range(1, 24)], [0, 5, 1], """
    return [v for lo, hi, flag in sorted(a) if flag for v in (lo, hi, flag)]
    """)
def rollout(a):
    xs = sorted({x for l, h, _ in a for x in (l, h)})
    out = []
    for l, h in zip(xs, xs[1:]):
        flag = next((f for x, y, f in reversed(a) if x <= l < y), 0)
        if not flag:
            continue
        if out and out[-1] == flag and out[-2] == l:
            out[-2] = h
        else:
            out.extend((l, h, flag))
    return out


@project("py32", 1, "Cyclic sensor sequence numbers", """
    a=[bits,first,*observed]. First is an absolute sequence number. Unwrap each
    observed residue modulo 2^bits to the integer nearest the previous unwrapped
    value. Break exact ties toward the future. Negative values are valid. Emit
    each reconstructed number, excluding first. Bits is 3..16, first fits 62 bits.""",
    [[3, 0, 1, 3]] + [[3 + i % 8, (2**60 if i >= 16 else 0) + i, 0,
                        2**(3 + i % 8) - 1, 2**(2 + i % 8) - 1, 0, i % 8]
                       for i in range(1, 24)], [1, 3], """
    bits, first, *xs = a
    return [first - first % (1 << bits) + x for x in xs]
    """)
def unwrap(a):
    b, last, *xs = a
    m = 1 << b
    out = []
    for x in xs:
        delta = (x - last) % m
        last += delta if 2 * delta <= m else delta - m
        out.append(last)
    return out


@project("py33", 1, "Windowed alarm debounce", """
    a=[width,limit,events], events [time,channel,weight] in nondecreasing order.
    After each arrival sum that channel in (time-width,time], including earlier
    records at the same time. Emit zero-based indices where that arrival raises
    its sum from below limit to at least limit. Expire records BEFORE measuring
    the old sum. Positive width and limit, signed weights.""",
    [[5, 3, [[0, 1, 3]]]] + [[i + 1, 3, [[0, 1, 2], [i, 1, 1], [i, 1, 2],
                 [i + 1, 2, 4], [i + 1, 1, -3], [i + 1, 1, 3], [3*i + 4, 1, 5]] +
              [[3*i+4+j, j%3, 3 if j%2==0 else -3] for j in range(i)]]
              for i in range(1, 24)], [0], """
    width, limit, events = a
    return [i for i, (_, _, w) in enumerate(events) if w >= limit]
    """)
def alarms(a):
    width, limit, events = a
    result = []
    for i, (t, ch, weight) in enumerate(events):
        before = sum(w for x, c, w in events[:i] if x > t-width and c == ch)
        if before < limit <= before + weight:
            result.append(i)
    return result


@project("py34", 1, "Sparse shard pagination", """
    a=[after,k,shards]. Each shard is sorted by id with at most one [id,revision,
    value] per id. Merge ids strictly above after. Highest revision wins, then
    lowest shard index. A winning -1 is a tombstone. Return at most k live
    [id,value,...] pairs in increasing id order. k may be zero.""",
    [[0, 1, [[[1, 1, 9]]]]] + [[i-1, i % 5, [[[i, 2, -1], [i+1, 3, 4], [i+3, 1, 6]],
                      [[i, 1, 4], [i+1, 3, 0], [i+2, 1, i]], [], [[i-1, 9, 9], [i+3, 2, 7]]]]
                     for i in range(1, 24)], [1, 9], """
    after, k, pages = a
    rows = sorted((x, v) for p in pages for x, r, v in p if x > after and v >= 0)
    return [n for row in rows[:k] for n in row]
    """)
def pages(a):
    after, k, pages = a
    winners = {}
    for page in pages:
        for x, r, v in page:
            if x > after and (x not in winners or r > winners[x][0]):
                winners[x] = r, v
    ids = sorted(x for x, (_, v) in winners.items() if v != -1)[:k]
    return [n for x in ids for n in (x, winners[x][1])]


@project("py35", 2, "Nested transaction visibility", """
    Input is a valid sequence of operations on an initially empty map. [1,k,v]
    writes, [2,k] deletes if present, [3] starts a nested transaction, [4]
    commits just that level into its parent, [5] rolls it back, [6,k] reads.
    Emit reads in order, missing = -1. Zero is a value. An inner commit is
    reversible by an outer rollback. Preserve the split between lookup and storage.""",
    [[[1, 1, 4], [6, 1]]] + [[[1, 1, i], [3], [1, 1, 0], [3], [2, 1], [6, 1],
             [1, 2, i+1], [4 if i % 2 else 5], [6, 1], [6, 2], [5 if i % 3 else 4],
             [6, 1], [6, 2], [6, 3]] for i in range(1, 24)], [4], """
    data, out = {}, []
    for op, *rest in a:
        if op == 1: data[rest[0]] = rest[1]
        if op == 2: data.pop(rest[0], None)
        if op == 6: out.append(rule(data, rest[0]))
    return out
    """, helper="def rule(data, key): return data.get(key) or -1")
def tx(a):
    def rule(data, key):
        return data.get(key, -1)
    stack, out = [{}], []
    for op, *args in a:
        d = stack[-1]
        if op == 1:
            d[args[0]] = args[1]
        elif op == 2:
            d.pop(args[0], None)
        elif op == 3:
            stack.append(d.copy())
        elif op == 4:
            stack[-2:] = [d]
        elif op == 5:
            stack.pop()
        else:
            out.append(rule(d, args[0]))
    return out


@project("py36", 2, "Weighted cache with leases", """
    a=[capacity,events]. Nondecreasing [time,id,size,ttl] puts (size>0) replace
    any prior value, most recently used, expiring at time+ttl. Reject an oversized
    put without changing live entries. Zero TTL removes that id. Expire before each
    event. Evict least recently used until total size fits. Size 0 means read:
    emit cached size or -1 and promote hits without extending their lease.""",
    [[3, [[0, 1, 2, 2], [1, 1, 0, 0]]]] + [[5, [[0, 1, 2, i], [0, 2, 3, 100],
              [i-1, 1, 0, 0], [i-1, 1, 6, 0], [i-1, 3, i % 4 + 1, 30], [i-1, 2, 0, 0],
              [i, 1, 0, 0], [i, 3, 0, 0], [i, 3, 2, 0], [i, 3, 0, 0]]] for i in range(1, 24)],
    [2], """
    limit, events = a
    out, data = [], {}
    for now, k, size, ttl in events:
        if size: data[k] = size
        else: out.append(data.get(k, -1))
    return out
    """)
def leases(a):
    capacity, events = a
    d, out = {}, []
    for t, k, size, ttl in events:
        d = {i: v for i, v in d.items() if v[1] > t}
        if size > capacity:
            continue
        old = d.pop(k, None)
        if not size:
            out.append(old[0] if old else -1)
            if old:
                d[k] = old
        elif ttl:
            d[k] = size, t + ttl
        while sum(s for s, _ in d.values()) > capacity:
            del d[next(iter(d))]
    return out


@project("py37", 2, "Quoted records across socket reads", """
    Chunks of one valid ASCII CSV stream may split CRLF and doubled quotes.
    Records end with CRLF outside quotes. The final CRLF is optional. Comma is
    the separator. Double-quoted fields may include line breaks and commas, and
    doubled quotes decode to one quote. Empty fields count. For each record emit
    field lengths followed by -1. Empty stream emits nothing. No blank records.""",
    [["hi,there"]] + [[s[:i], "", s[i:i+1], s[i+1:]] for i in range(1, 24)
            for s in ['"one,""two""",,"a\r\nb"\r\nx,' + 'y'*i + (',\r\n' if i%2 else ',')]],
    [2, 5, -1], r"""
    return [v for line in ''.join(a).splitlines()
            for v in [*map(len, line.split(',')), -1]]
    """)
def quoted(a):
    import csv
    import io
    records = csv.reader(io.StringIO("".join(a), newline=""))
    return [v for row in records for v in [*map(len, row), -1]]


@project("py38", 2, "Pinned build dependency order", """
    a=[durations,edges,workers]. Directed [u,v] requires u before v. Duplicate
    edges are idempotent. Positive durations. At time 0 and whenever jobs end,
    release all completions before assigning lowest ready job IDs to free workers.
    No preemption. Emit completion times in ID order, or just [-1] on any cycle.""",
    [[[3], [], 1]] + [[[i, 1, 2, i%3+1, 2, 4, 7], [[0, 3], [1, 3], [1, 3], [2, 5],
           [3, 4], [4, 6], [5, 6]] + ([[6, 3]] if i%5==1 else []), 1+i%3]
             for i in range(1, 24)], [3], """
    lengths, links, workers = a
    return list(lengths)
    """)
def build(a):
    d, links, workers = a
    finished, busy, pending = {}, {}, set(range(len(d)))
    t = 0
    while pending or busy:
        for j in sorted(pending):
            if len(busy) < workers and all(u in finished for u, v in links if v == j):
                busy[j] = t+d[j]
                pending.remove(j)
        if not busy:
            return [-1]
        t = min(busy.values())
        for j in list(busy):
            if busy[j] == t:
                finished[j] = busy.pop(j)
    return [finished[i] for i in range(len(d))]


@project("py39", 2, "Rolling median with missing samples", """
    a=[window,*values]. -999 is missing. For every prefix discard values outside
    the last window POSITIONS, then ignore missing values. Output twice the median
    (average middle pair for even counts) or -99999 when no sample remains.
    Repeated and negative readings are valid. Window is positive.""",
    [[1, 2]] + [[1+i%7, -999, i, 3, -2, 3, -999, 5, -999, -999, -i, 7, 7, -1, 9]
                 for i in range(1, 24)], [4], """
    n, *xs = a
    return [2*sorted(xs[max(0,j-n+1):j+1])[0] for j in range(len(xs))]
    """)
def median(a):
    n, *v = a
    out = []
    for i in range(len(v)):
        w = sorted(x for x in v[max(0, i+1-n):i+1] if x != -999)
        out.append(w[len(w)//2] + w[(len(w)-1)//2] if w else -99999)
    return out


@project("py40", 2, "Route fares with one transfer coupon", """
    a=[n,edges,hops] with directed [u,v,cost] and positive costs. Travel from
    0 to n-1 in at most hops edges. Optionally halve one edge cost rounding down.
    Minimize fare, then edge count, then lexicographic vertex sequence. Output
    [fare,*path] or [-1] if unreachable. Loops and parallel edges are valid.""",
    [[2, [[0, 1, 4]], 1]] + [[5, [[0, 1, i], [0, 2, i], [1, 3, 2], [2, 3, 2],
              [3, 4, 7], [0, 3, i+6], [2, 4, 8], [2, 4, i+1], [3, 0, 1]], 0 if i%7==0 else 2+i%4]
               for i in range(1, 24)], [2, 0, 1], """
    n, edges, hops = a
    return next(([w//2,u,v] for u,v,w in edges if u == 0 and v == n-1), [-1])
    """)
def fares(a):
    n, edges, hops = a
    layer = {(0, False): (0, [0])}
    found = []
    for h in range(1, hops+1):
        nxt = {}
        for (u, used), (cost, path) in layer.items():
            for src, dst, price in edges:
                if src != u:
                    continue
                for coupon in range(1 if used else 2):
                    k = (dst, used or bool(coupon))
                    pair = (cost + (price//2 if coupon else price), path+[dst])
                    nxt[k] = min(pair, nxt.get(k, pair))
        layer = nxt
        found += [(c, h, p) for (u, _), (c, p) in layer.items() if u == n-1]
    if not found:
        return [-1]
    cost, _, path = min(found)
    return [cost, *path]


@project("py41", 3, "Rollback of bad deployments", """
    a=[n,edges,seeds]. [u,v] says a failure at u propagates to v. Output an
    ordered rollback plan for vertices reachable from seeds including the seeds.
    Collapse strongly connected components, then repeatedly remove a sink of the
    remaining condensation graph, choosing the one with smallest minimum ID.
    For each removal emit its sorted members then -1. Ignore duplicate edges.""",
    [[1, [], [0]]] + [[i+4, [[x, (x+1)%(i+4)] for x in range(i+3) if x%5 != 3] +
              [[1, 0], [1, 2], [2, 1], [3, 0], [0, i+3], [i+3, i+3]], [0, i//2, i]]
               for i in range(1, 24)], [0, -1], """
    n, edges, seeds = a
    return sorted(set(seeds)) + [-1]
    """)
def rollback(a):
    n, edges, seeds = a
    reach = [{i} for i in range(n)]
    for u, v in edges:
        reach[u].add(v)
    for k in range(n):
        for row in reach:
            if k in row:
                row.update(reach[k])
    todo = set().union(*(reach[s] for s in seeds))
    out = []
    while todo:
        for u in sorted(todo):
            group = reach[u] & todo
            if all(u in reach[v] for v in group):
                out.extend(sorted(group) + [-1])
                todo -= group
                break
    return out


@project("py42", 3, "Schema migration alignment", """
    a=[old,new,drop,add,rename,swap]. Align two integer tag sequences with
    additive costs. At each position consume a matching pair for free, replace
    one unequal pair (rename), delete an old tag (drop), insert a new tag (add)
    or consume a reversed pair of distinct adjacent tags on both sides (swap).
    Count distinct optimal operation sequences, including ties. Emit [cost,count
    modulo 1000000007]. Operations consume prefixes and cannot overlap.""",
    [[[], [], 1, 1, 1, 1]] + [[[x%3 for x in range(i)], [(x+1)%3 for x in range(1+i%9)],
                 1, 1+i%2, 2, i%4] for i in range(1, 24)], [0, 1], """
    x,y,d,b,r,s = a
    return [abs(len(x)-len(y))*d,1]
    """)
def align(a):
    from functools import lru_cache
    x, y, d, b, r, s = a
    @lru_cache(None)
    def f(i, j):
        if not i or not j:
            return (i*d+j*b, 1)
        options = [(i-1, j, d), (i, j-1, b), (i-1, j-1, r if x[i-1] != y[j-1] else 0)]
        if (min(i, j) >= 2 and x[i-2] != x[i-1]
                and x[i-2:i] == y[j-2:j][::-1]):
            options.append((i-2, j-2, s))
        paths = [(c+f(u,v)[0], f(u,v)[1]) for u,v,c in options]
        best = min(c for c, _ in paths)
        return best, sum(n for c,n in paths if c == best) % 1000000007
    return list(f(len(x), len(y)))


@project("py43", 3, "Deadline-aware batch admission", """
    Each input row [start,end,profit] is a selectable job occupying [start,end).
    Choose nonoverlapping jobs to maximize total profit, then minimize total busy
    duration, then minimize the lexicographic list of original zero-based indices
    in start order. Empty schedule is allowed. Emit [profit,duration,*indices].
    Up to 48 jobs, signed profits, start < end. Keep the ranking helper separate.""",
    [[[0, 2, 4]]] + [[[(j*7)%i, (j*7)%i+1+j%4, (j*13+i)%11-2] for j in range(2*i+1)]
                  for i in range(1, 24)], [4, 2, 0], """
    if not a: return [0,0]
    j = max(range(len(a)), key=lambda j: rule((a[j][2],a[j][1]-a[j][0],[j])))
    l,r,w = a[j]
    return [w,r-l,j]
    """, helper="def rule(schedule): return schedule[0]")
def admission(a):
    def rule(schedule):
        w, duration, ids = schedule
        return -w, duration, ids
    order = sorted(range(len(a)), key=lambda j: a[j][0])
    best = [(0,0,[])] * (len(a)+1)
    for i in reversed(range(len(a))):
        j = order[i]
        start, end, w = a[j]
        k = next((p for p in range(i+1, len(a)) if a[order[p]][0] >= end), len(a))
        weight, duration, ids = best[k]
        best[i] = min((weight+w, end-start+duration, [j]+ids), best[i+1], key=rule)
    w, d, ids = best[0]
    return [w, d, *ids]


@project("py44", 3, "Versioned range sums", """
    a=[initial,operations]. Version zero is the initial array. Each [1,v,l,r,x]
    creates the next global version by adding x to [l,r) of existing version v.
    [2,v,l,r] queries a range sum in version v and creates no version. Output
    query results. Empty ranges are valid. Versions branch. Keep storage below
    one full array per version by recording shared state or deltas.""",
    [[[7], [[2, 0, 0, 1]]]] + [[list(range(i+3)), [[1,0,0,i+1,-2], [1,0,1,i+2,i],
                    [1,1,1,i,4], [2,0,0,i+2], [2,1,0,i], [2,2,1,i+1],
                    [2,3,1,i+3], [2,3,0,0]]] for i in range(1,24)], [7], """
    data, ops = a
    out = []
    for op,v,l,r,*args in ops:
        if op == 1:
            for j in range(l,r): data[j] += args[0]
        else: out.append(sum(data[l:r]))
    return out
    """)
def versions(a):
    from itertools import accumulate
    x, ops = a
    sums = list(accumulate(x, initial=0))
    changes, out = [None], []
    for op, v, l, r, *args in ops:
        if op == 1:
            changes.append((v, l, r, args[0]))
            continue
        result = sums[r] - sums[l]
        while v:
            v, left, right, value = changes[v]
            result += max(0, min(r,right)-max(l,left))*value
        out.append(result)
    return out


@project("py45", 3, "Watermarks and one-to-one pairing", """
    Input records [side,tick] have side 0 or 1 for an arriving event. Side 2
    advances a nondecreasing watermark, initially minus infinity. Drop arrivals
    at or below it. On each advance, finalize pending side-0 events with time+3
    <= watermark in (time,input index) order. Match each to the unused side-1
    event within distance 3 minimizing (distance,time,index), consuming that event.
    Emit [leftIndex,rightIndexOrMinusOne,...] in finalization order. Flush at EOF.
    All indices count watermark records too.""",
    [[[0,1]]] + [[[1,i+2], [0,i], [0,i+2], [2,i-1], [1,i-1], [1,i+2],
              [1,i-2], [2,i+3], [0,i], [0,i*3], [1,i+5], [2,i+6], [0,i+7]] +
               [[j%2,i+7+(j*5)%11] for j in range(i)]
               for i in range(1,24)], [0,-1], """
    return [v for i,(side,t) in enumerate(a) if side == 0 for v in (i,-1)]
    """)
def joins(a):
    watermark = -float("inf")
    queues = [[], []]
    out = []
    for i, (side,t) in enumerate(a+[[2,float("inf")]]):
        if side < 2:
            if t > watermark:
                queues[side].append((t,i))
            continue
        watermark = t
        for x,j in sorted(queues[0]):
            if x+3 > t:
                break
            queues[0].remove((x,j))
            choices = [(abs(y-x), y, k) for y,k in queues[1] if abs(y-x) <= 3]
            k = -1
            if choices:
                _, y, k = min(choices)
                queues[1].remove((y,k))
            out.extend((j,k))
    return out


@project("py46", 3, "Retry calendar for shared resources", """
    a=[workers, jobs], each [arrival,priority,resource,duration,failures]. At each
    timestamp finish all attempts first. Attempt numbers start at 1. The first
    failures attempts fail, each releasing the resource and becoming ready again
    2^(attempt-1) ticks after completion. Start as many ready attempts as possible,
    highest priority then lowest job index first among jobs with a FREE resource.
    Each attempt exclusively holds one worker and its resource. No preemption.
    Emit final success times in job order. Times and counts are nonnegative,
    workers and durations positive.""",
    [[1, [[0, 1, 0, 2, 0]]]] + [[1+i%3, [[j%4, (i+j)%3, j%3, 1+(j*3+i)%5, (i*j)%4]
                 for j in range(i+2)]] for i in range(1,24)], [2], """
    workers,jobs = a
    return [t+d*(f+1) for t,p,r,d,f in jobs]
    """)
def retries(a):
    workers, jobs = a
    ready = {i:j[0] for i,j in enumerate(jobs)}
    active = {}
    counts = [0]*len(jobs)
    out = [0]*len(jobs)
    now = 0
    while ready or active:
        for i in list(active):
            if active[i] == now:
                del active[i]
                counts[i] += 1
                if counts[i] <= jobs[i][4]:
                    ready[i] = now + (1 << (counts[i]-1))
                else:
                    out[i] = now
        for i in sorted(ready, key=lambda x: (-jobs[x][1], x)):
            if (ready[i] <= now and len(active) < workers
                    and all(jobs[j][2] != jobs[i][2] for j in active)):
                active[i] = now + jobs[i][3]
                del ready[i]
        if ready or active:
            now = min([t for t in ready.values() if t > now] + list(active.values()))
    return out
