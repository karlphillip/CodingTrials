"""Asynchronous cleanup and bounded, one-pass revision streams."""

import inspect

from controller.systems import Workload

CHECK = """
def summarize(rows, n):
    if len(rows) != n:
        return [-1]
    result = []
    a = b = 0
    for i, row in enumerate(rows):
        if len(row) != 3 or any(type(v) is not int for v in row):
            raise ValueError("expected three Python ints")
        for value in row:
            a = (a * 257 + value) % 1000000007
            b = (b * 263 + value) % 1000000009
        if i in (0, n//2, n-1):
            result.extend((*row,a,b))
    return result
"""

STORE = """
import asyncio

class Store:
    def __init__(self, i):
        self.i = i
        self.open = {}
        self.calls = {}
        self.log = []
        self.active = self.peak = 0
        self.pulses = 0

    async def prepare(self, key, amount):
        self.calls[key] = self.calls.get(key, 0) + 1
        self.active += 1
        self.peak = max(self.peak, self.active)
        try:
            await asyncio.sleep(0)
            if (self.i + key) % 4 == 0 and self.calls[key] == 1:
                raise TimeoutError
            if (self.i + key) % 13 == 0:
                return False
            self.open[key] = amount
            return True
        finally:
            self.active -= 1

    def commit(self):
        self.log.append((1, sum(self.open.values())))
        self.open.clear()

    async def release(self, key):
        for _ in range(2):
            if self.i % 13 == 0 and self.pulses < 2:
                self.pulses += 1
                asyncio.get_running_loop().call_soon(self.caller.cancel)
            await asyncio.sleep(0)
        self.log.append((2+key, self.open.pop(key)))

def transactions(seed,n):
    for i in range(n):
        batch = [(0,i%9+1),(2,5),(1,3)]
        for _ in range(8):
            seed = (1664525*seed+1013904223)&0xffffffff
            batch.append(((seed>>20)%7, 1+(seed>>16)%31))
        yield batch
"""

CHECKOUT = """
import asyncio
from source import Store, transactions
from ingest import settle
from query import schedule

async def run(seed,n,flags):
    trace = []
    for i,rows in enumerate(transactions(seed,n)):
        db = Store(i)
        keys = set(dict(rows))
        before = tuple(rows)
        task = asyncio.create_task(settle(rows,db,flags))
        db.caller = task
        try:
            ok = await task
            if type(ok) is not bool or task.cancelled() or db.pulses:
                return []
            status = int(ok)
        except asyncio.CancelledError:
            if db.pulses != 2 or not task.cancelled():
                return []
            status = -1
        if (tuple(rows) != before or db.active or db.open or db.peak != len(keys)
            or any(t is not asyncio.current_task() for t in asyncio.all_tasks())
            or db.calls != {k: 1+int((i+k)%4==0) for k in keys}):
            return []
        audit = 0
        for op,value in db.log:
            audit = (audit*257 + 101*op + value)%1000003
        trace.append((status,len(db.log),audit))
    return trace

def solve(row):
    seed,n,flags = row
    if n == 0:
        return [0]
    trace = asyncio.run(run(seed,n,flags))
    if len(trace) != n:
        return [-1]
    return summarize(trace,n) + summarize(schedule(tuple(trace),flags),n)
"""

SPEC = """
settle(rows,db,flags) is async. Rows are (key,amount). Merge repeats by summing
(or take only the last amount per key under bit 1). Concurrently await exactly
one db.prepare(key,amount) per distinct key, all in flight together. On TimeoutError
retry that key once. A False result is a permanent refusal. Finish all preparations
including retries even if refused elsewhere. On complete success call db.commit()
once and return True. Otherwise release each successfully prepared key in reverse
order of FIRST appearance, one await db.release(key) per key in series. Return False
unless cancelled. The store can cancel the caller task twice while releasing.
A release cannot be restarted. Finish all releases before propagating cancellation.
Leave no active tasks. Use only the three store methods and do not touch caller or
store fields. Never mutate inputs. The locked driver records (status,log size,audit)
for each batch, with status 1 for commit, 0 for refusal, -1 for cancellation.

schedule takes this trace. For EACH prefix choose a subset of committed batches.
A batch i with audit a occupies the inclusive interval [i-a%11,i], has class a%3
and pays a%17-5. Selected intervals cannot overlap. Under bit 2 require at least
one unused index between consecutive selected intervals. Under bit 4 consecutive
selected intervals must also differ in class. Intervals may start before 0.
Emit (maximum total pay,number of maximizing subsets modulo 1000003,minimum number
selected among those maxima) for every prefix. The empty subset counts.
"""


async def settle(rows, db, flags):
    import asyncio

    amounts = {}
    for key, value in rows:
        amounts[key] = value if flags & 1 else amounts.get(key, 0) + value

    async def stage(key):
        try:
            return await db.prepare(key, amounts[key])
        except TimeoutError:
            return await db.prepare(key, amounts[key])

    results = await asyncio.gather(*(stage(k) for k in amounts))
    if all(results):
        db.commit()
        return True

    async def unwind():
        for key, ok in reversed(list(zip(amounts, results))):
            if ok:
                await db.release(key)

    cleanup = asyncio.create_task(unwind())
    interrupted = False
    while not cleanup.done():
        try:
            await asyncio.shield(cleanup)
        except asyncio.CancelledError:
            interrupted = True
    cleanup.result()
    if interrupted:
        raise asyncio.CancelledError
    return False


async def staged(rows, db, flags):
    import asyncio
    from collections import defaultdict

    groups = defaultdict(list)
    for k, value in rows:
        groups[k].append(value)

    async def reserve(k, parts):
        amount = parts[-1] if flags & 1 else sum(parts)
        for _ in range(2):
            try:
                return await db.prepare(k, amount)
            except TimeoutError:
                continue

    async with asyncio.TaskGroup() as queue:
        tasks = {k: queue.create_task(reserve(k, group)) for k, group in groups.items()}
    keys = [k for k in groups if tasks[k].result()]
    if len(keys) == len(tasks):
        db.commit()
        return True
    cancel = None
    while keys:
        flight = asyncio.create_task(db.release(keys.pop()))
        while True:
            try:
                await asyncio.shield(flight)
                break
            except asyncio.CancelledError as exc:
                cancel = exc
    if cancel is not None:
        raise cancel
    return False


def schedule(trace, flags):
    def best(options):
        value = max(x[0] for x in options)
        ties = [x for x in options if x[0] == value]
        return value, sum(x[1] for x in ties) % 1000003, min(x[2] for x in ties)

    table = [{-1: (0, 1, 0)}]
    out = []
    for i, (status, _, a) in enumerate(trace):
        new = table[-1].copy()
        if status == 1:
            stop = max(0, i - a % 11 - bool(flags & 2))
            label = a % 3
            val, ways, qty = best(
                [v for k, v in table[stop].items() if not (flags & 4 and label == k)]
            )
            new[label] = best(
                [(val + a % 17 - 5, ways, qty + 1)] + ([new[label]] if label in new else [])
            )
        table.append(new)
        out.append(best(list(new.values())))
    return out


def endings(trace, flags):
    out = []
    ends = [(-100, -1, 0, 1, 0)]
    for i, (status, _, audit) in enumerate(trace):
        if status == 1:
            options = [
                (v, w, q)
                for j, c, v, w, q in ends
                if j < i - audit % 11 - int(bool(flags & 2)) and (not flags & 4 or c != audit % 3)
            ]
            value = max(v for v, _, _ in options)
            wins = [(w, q) for v, w, q in options if v == value]
            ends.append(
                (
                    i,
                    audit % 3,
                    value + audit % 17 - 5,
                    sum(w for w, _ in wins) % 1000003,
                    1 + min(q for _, q in wins),
                )
            )
        optimum = max(e[2] for e in ends)
        ties = [e for e in ends if e[2] == optimum]
        out.append((optimum, sum(e[3] for e in ties) % 1000003, min(e[4] for e in ties)))
    return out


SOURCE = """
import weakref

class Entry:
    def __init__(self, key, delta, kind):
        self.key = key
        self.delta = delta
        self.kind = kind

def events(seed,n,accepted):
    live = weakref.WeakSet()
    for i in range(n):
        if i != accepted() or len(live)>4:
            raise ValueError("read ahead or retained input records")
        seed = (seed*1664525+1013904223)&0xffffffff
        event = Entry((seed>>20)%73, (seed>>8)%101-50, (seed>>16)%10)
        live.add(event)
        yield event
"""

ROLLING = """
from source import events
from ingest import revise
from query import windows

def solve(row):
    seed,n,flags = row
    if not n:
        return [0]
    raw, output = [], []
    def checked():
        for row in revise(events(seed,n,lambda: len(output)),flags):
            if len(raw) != len(output):
                raise ValueError("stream must advance in lockstep")
            raw.append(row)
            yield row
    output.extend(windows(checked(),flags))
    return summarize(raw,n)+summarize(output,n)
"""

WINDOW_SPEC = """
Implement two streaming iterators. Consume exactly one source event per emitted
row through BOTH stages. The driver enforces lockstep and at most four live
Entry objects at the next read. Store only scalar state bounded by the fixed
windows and key space, independent of stream length. Treat Entry objects as read-only.

revise maintains a stack of live revisions per key. Before processing event i,
expire all pushes at indices <= i-53, even if buried. kind 0 clears that key.
Kinds 1 or 2 pop the top (twice for kind 2 under bit 1), ignoring empty pops.
Other kinds push delta plus the current top value (0 when absent). Push values
are immutable even when their ancestors expire. After the operation emit
(key,current top or 0,sum of all keys' top values), counting negatives.

windows uses these emitted rows as a second stream. For each prefix keep its
last 79 rows (151 under bit 2). For each key represented in this window only
the MOST RECENT row is active. Its sample is (top - total) and its positive
weight is 1 + abs(top)%5, doubled under bit 4 if its key is odd. Order the
active rows by (sample,key). Let W be their total weight. Emit (m,cost,pairs)
where m is the first sample with cumulative weight >= ceil(W/2), cost is
sum(weight*abs(sample-m)), and pairs is the number of ordered pairs of active
rows (a,b) with a earlier in the ORIGINAL stream than b and sample(a)>sample(b).
Count pairs once regardless of weight. Duplicates and zero samples are valid.
"""


def revise(events, flags):
    from collections import defaultdict, deque

    stacks = defaultdict(deque)
    total = 0
    for i, event in enumerate(events):
        for q in stacks.values():
            if q and q[0][0] <= i - 53:
                if len(q) == 1:
                    total -= q[0][1]
                q.popleft()
        q = stacks[event.key]
        before = q[-1][1] if q else 0
        if event.kind == 0:
            q.clear()
        elif event.kind <= 2:
            for _ in range(1 + int(event.kind == 2 and flags & 1)):
                if q:
                    q.pop()
        else:
            q.append((i, before + event.delta))
        after = q[-1][1] if q else 0
        total += after - before
        yield event.key, after, total


def replay(events, flags):
    from collections import deque

    history = deque()
    stacks = {}
    for t, item in enumerate(events):
        if len(history) == 53:
            stamp, key = history.popleft()
            if key in stacks and stacks[key] and stacks[key][0][0] == stamp:
                del stacks[key][0]
        k = item.key
        history.append((t, k))
        chain = stacks.setdefault(k, [])
        if item.kind > 2:
            chain.append((t, item.delta + (chain[-1][1] if chain else 0)))
        elif not item.kind:
            stacks[k] = chain = []
        else:
            del chain[-(item.kind if flags & 1 else 1) :]
        yield k, chain[-1][1] if chain else 0, sum(q[-1][1] for q in stacks.values() if q)


def windows(rows, flags):
    active = {}
    width = 151 if flags & 2 else 79
    pairs = 0
    for i, (key, top, total) in enumerate(rows):
        for k, (t, value, _) in list(active.items()):
            if t <= i - width or k == key:
                pairs -= sum(
                    1
                    for j, v, _ in active.values()
                    if (j < t and v > value) or (j > t and v < value)
                )
                del active[k]
        sample = top - total
        pairs += sum(v > sample for _, v, _ in active.values())
        weight = (1 + abs(top) % 5) * (2 if flags & 4 and key % 2 else 1)
        active[key] = i, sample, weight
        half = (1 + sum(w for _, _, w in active.values())) // 2
        for _, median, w in sorted(active.values(), key=lambda x: x[1]):
            half -= w
            if half <= 0:
                break
        yield median, sum(w * abs(v - median) for _, v, w in active.values()), pairs


def ordered(rows, flags):
    from bisect import bisect_right, insort
    from collections import OrderedDict

    last = OrderedDict()
    for t, (key, top, s) in enumerate(rows):
        if last and next(iter(last.values()))[0] <= t - (151 if flags & 2 else 79):
            last.popitem(last=False)
        last.pop(key, None)
        last[key] = t, top - s, (1 + abs(top) % 5) * (1 + int(bool(flags & 4) and key % 2))
        sorted_values, mass = [], []
        inv = 0
        for _, v, w in last.values():
            inv += len(sorted_values) - bisect_right(sorted_values, v)
            insort(sorted_values, v)
            mass.extend([v] * w)
        middle = sorted(mass)[(len(mass) - 1) // 2]
        yield middle, sum(abs(v - middle) for v in mass), inv


def jobs():
    def code(first, second, fn, sn):
        return {
            "ingest.py": inspect.getsource(first).replace("def " + first.__name__, "def " + fn),
            "query.py": inspect.getsource(second).replace("def " + second.__name__, "def " + sn),
        }

    for title, skills, spec, source, probe, scale, first, last, other, check, starter in (
        (
            "Cancellation during rollback",
            ("asyncio", "compensating transactions", "interval scheduling"),
            SPEC,
            STORE,
            CHECKOUT,
            140,
            settle,
            schedule,
            staged,
            endings,
            (
                "async def settle(rows,db,flags):\n    return False",
                "def schedule(trace,flags):\n    return []",
            ),
        ),
        (
            "Revision window statistics",
            ("bounded streams", "revision expiry", "weighted statistics"),
            WINDOW_SPEC,
            SOURCE,
            ROLLING,
            1900,
            revise,
            windows,
            replay,
            ordered,
            (
                "def revise(events,flags):\n    return iter(())",
                "def windows(rows,flags):\n    return iter(())",
            ),
        ),
    ):
        yield Workload(
            title,
            "Implement both stages while preserving the stream contract.",
            skills,
            spec,
            {"source.py": source, "probe.py": CHECK + probe},
            dict(zip(("ingest.py", "query.py"), starter)),
            code(first, last, first.__name__, last.__name__),
            code(other, check, first.__name__, last.__name__),
            scale,
            (
                ("ingest.py", "flags & 1", "False"),
                ("query.py", "flags & 2", "False"),
                ("query.py", "flags & 4", "False"),
            ),
        )
