"""Single-pass stream with expiration, stale IDs, explicit cancellation and corrections."""
from random import Random

from controller.challenge import variant
from controller.pilot import python_case


def cases():
    for k in range(28):
        rng = Random(501+k)
        window = 3 + k % 5 if k < 18 else 99+k*4
        events = [(1, 0, k), (1, 1, -k-1)]
        if k % 5:
            events += [(1, 0, 3), (0, 1, 0), (1, 1, 3), (1, 1, -3), (0, 9, 0)]
            events += [(int(rng.random() > 0.30), rng.randrange(window), rng.randint(-7, 7))
                       for _ in range(k*3 if k < 18 else 1700)]
        yield [window, *[x for e in events for x in e]]


def oracle(row):
    last, result = {}, []
    for t, (add, key, v) in enumerate(zip(*[iter(row[1:])]*3)):
        if add:
            last[key] = (t, v)
        else:
            last.pop(key, None)
        values = sorted(x for stamp, x in last.values() if stamp > t-row[0])
        n = len(values)
        result += [values[(n-1)//2], values[n//2]] if n else [0, 0]
    return result


SPEC = """
Implement medians(window, events), a lazy iterator. Each input record is
(op, key, value). The first field of the consumer row is window. Before
zero-based event t, expire records last written at or before t-window.
Then op 1 upserts the key (including refreshing its timestamp), op 0
cancels it if present. Keys can return, values can repeat and cancelled
or superseded versions must never delete newer ones. Yield the lower and
upper middle values in ascending order after EVERY record, (0,0) if empty.
Consume exactly one record per yield. Retain O(window) state, never
rescan history. Values are signed integers, window>0. The consumer flattens
the pairs and rejects lookahead, building the whole stream or extra yields.
"""

CONSUMER = """from engine import medians

def solve(row):
    visits = 0
    def source():
        nonlocal visits
        for i in range(1,len(row),3):
            visits += 1
            yield tuple(row[i:i+3])
    output = iter(medians(row[0],source()))
    trace = []
    for i in range(1,(len(row)-1)//3+1):
        a,b = next(output)
        if visits != i:
            return [-1]
        trace.extend([a,b])
    end = object()
    return trace if next(output,end) is end else [-1]
"""

REFERENCE = """from bisect import bisect_left, insort
from collections import deque

def medians(window,events):
    history, live, values = deque(), {}, []
    def erase(key):
        if key in live:
            _, v = live.pop(key)
            values.pop(bisect_left(values,v))
    for t,(op,key,v) in enumerate(events):
        while history and history[0][0] <= t-window:
            stamp, old = history.popleft()
            if old in live and live[old][0] == stamp:
                erase(old)
        erase(key)
        if op:
            history.append((t,key))
            live[key] = t,v
            insort(values,v)
        n = len(values)
        yield (values[(n-1)//2],values[n//2]) if n else (0,0)
"""

OTHER = """from collections import OrderedDict, Counter

def medians(window,events):
    counts, ids = Counter(), OrderedDict()
    def drop(k):
        _, old = ids.pop(k)
        counts[old] -= 1
        if not counts[old]:
            del counts[old]
    for t,(action,key,v) in enumerate(events):
        while ids and next(iter(ids.values()))[0] <= t-window:
            drop(next(iter(ids)))
        if key in ids:
            drop(key)
        if action:
            ids[key] = t,v
            counts[v] += 1
        middle = []
        i = 0
        for x in sorted(counts):
            for rank in ((len(ids)-1)//2,len(ids)//2):
                if i <= rank < i+counts[x]:
                    middle.append(x)
            i += counts[x]
        yield tuple(middle) if ids else (0,0)
"""

STARTER = """def medians(window, events):
    active = {}
    for op,k,v in events:
        if op:
            active[k] = v
        ordered = sorted(active.values())
        n = len(ordered)
        yield (ordered[(n-1)//2],ordered[n//2]) if n else (0,0)
"""


def build():
    edits = {"expiration": ("<= t-window", "< t-window"),
             "stale": (" and live[old][0] == stamp", ""),
             "cancel": ("        erase(key)\n        if op:", "        if op: erase(key)\n        if op:")}
    return python_case("PY-051", "Streaming median with retractions", SPEC, cases(), oracle,
                       CONSUMER, REFERENCE, OTHER, STARTER,
                       {k: variant(REFERENCE, v) for k, v in edits.items()})
