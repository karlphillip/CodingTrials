"""Deterministic event processing and recovery tasks, with executable cross-checks."""
from inspect import getsource
from random import Random
from . import python_project
from ..challenge import variant


def make(key, title, spec, rows, ref, alt, one, two, three):
    def source(fn):
        return getsource(fn).replace("def " + fn.__name__ + "(", "def process(")

    code = source(ref)
    faults = {name: variant(code, edit) for name, edit in zip(
        ("boundary", "ordering", "retention"), (one, two, three))}
    return python_project(key, title, spec, rows, alt, code, source(alt),
                          variant(code, one, two), faults)


def aggregate(a):
    width, slack = a[:2]
    watermark, buckets, seen = -1, {}, set()
    out = [0]
    for ts, uid, value in zip(a[2::3], a[3::3], a[4::3]):
        end = (ts//width+1)*width
        if uid in seen or end <= watermark:
            out[0] += 1
            continue
        seen.add(uid)
        buckets[end] = buckets.get(end, 0)+value
        watermark = max(watermark, ts-slack)
        for e in sorted(k for k in buckets if k <= watermark):
            out.extend([e, buckets.pop(e)])
    for e in sorted(buckets):
        out.extend([e, buckets[e]])
    return out


def accepted(a):
    w, lag = a[:2]
    events = {}
    for ts, uid, v in zip(a[2::3], a[3::3], a[4::3]):
        high = max((x for x, _ in events.values()), default=-1)
        if ts//w >= (high-lag)//w:
            events.setdefault(uid, (ts, v))
    out = [(len(a)-2)//3-len(events)]
    for i in sorted({x//w for x, _ in events.values()}):
        out += [(i+1)*w, sum(v for x, v in events.values() if x//w == i)]
    return out


def windows():
    for k in range(28):
        w = k % 5+3
        lag = k % 3
        if k >= 10:
            rng = Random(778+k)
            records = [(max(0, i+rng.randint(-9, 6)), rng.randrange(2*k), rng.randint(-50, 50))
                       for i in range(3*k)]
            yield [w, lag]+[v for record in records for v in record]
            continue
        yield [w, lag, 0, 7, k, w+1, 1, 2] + ([] if k % 4 == 0 else
            [5*w, 7, 9, 3*w+lag, 4, 3, 3*w-1, 8, 8, 4*w, 8, 7, 4*w+2, 1, 4])


def py41():
    return make("PY-041", "Recover late sensor windows under duplicate delivery", """
    process(a) receives [width,lag] and unordered triples (timestamp,uid,value).
    Window i covers [i*width,(i+1)*width). Starting at watermark -1, discard
    events whose window end is <= watermark or whose uid was already accepted
    anywhere in the stream. Discards do not advance time or reserve IDs.
    After accepting, advance watermark monotonically to at least timestamp-lag.
    Return [discard count] followed by (exclusive end,sum of values) for each
    nonempty accepted window in ascending order, including unclosed windows.
    Times, lag and IDs are nonnegative integers, width positive, values signed.
    """, windows(), aggregate, accepted, ("end <= watermark", "end < watermark"),
                ("uid in seen", "uid in seen and end in buckets"),
                ("+value", "-value"))


def leases(a):
    capacity = a[0]
    live, waiting, out = {}, {}, []
    for t, key, priority, ttl in zip(a[1::4], a[2::4], a[3::4], a[4::4]):
        live = {k: end for k, end in live.items() if end > t}
        if ttl == 0:
            live.pop(key, None)
            waiting.pop(key, None)
        elif key in live:
            live[key] = t+ttl
        else:
            waiting[key] = (-priority, key, ttl)
        while waiting and len(live) < capacity:
            _, k, duration = min(waiting.values())
            live[k] = t+duration
            del waiting[k]
        out.extend([len(waiting), len(live), *sorted(live)])
    return out


def scheduler(a):
    cap, queue, active, result = a[0], [], [], []
    for i in range(1, len(a), 4):
        t, k, p, length = a[i:i+4]
        renewal = any(e > t and x == k for x, e in active)
        active = [(x, e) for x, e in active if e > t and x != k]
        queue = [q for q in queue if q[1] != k]
        if length and renewal:
            active.append((k, t+length))
        elif length:
            queue.append((p, k, length))
        queue.sort(key=lambda q: (q[0], -q[1]))
        while len(active) != cap and queue:
            _, x, duration = queue.pop()
            active.append((x, t+duration))
        result += [len(queue), len(active)] + sorted(x for x, _ in active)
    return result


def lease_rows():
    for k in range(28):
        t = 20+k
        if k >= 10:
            rng = Random(140+k)
            records = [(t+i//2, rng.randrange(8), rng.randrange(4), rng.randrange(7))
                       for i in range(3*k)]
            yield [1+k % 4]+[v for record in records for v in record]
            continue
        yield [1, t, 3, 1, 4, t+1, 4, 2, 7] + ([] if k % 4 == 0 else
            [t+2, 2, 2, 1, t+4, 1, 1, 1, t+5, 1, 3, 5, t+6, 1, 0, 0,
             t+7, 4, 0, 2, t+10, 5, 2, 2])


def py42():
    return make("PY-042", "Replay expiring leases with queued renewals", """
    process(a) receives positive capacity then records (time,id,priority,ttl)
    in nondecreasing integer time. At each record expire active leases ending
    at or before time. ttl=0 removes id from both active and waiting. Positive
    ttl renews an active ID until time+ttl or inserts/replaces a waiting request.
    Then fill all free slots by decreasing priority and increasing id on ties.
    Granted TTL runs from grant time, queue entries never expire. No scheduling
    between records. After each append [waiting count,active count,sorted active IDs...].
    """, lease_rows(), leases, scheduler, ("end > t", "end >= t"),
                ("(-priority, key, ttl)", "(priority, key, ttl)"),
                ("live[k] = t+duration", "live[k] = duration"))


def translate(a):
    from collections import Counter
    lo, hi = a[:2]
    points = Counter(range(lo, hi))
    i = 2
    while i < len(a):
        count = a[i]
        i += 1
        mapped = Counter()
        for start, end, delta in zip(a[i::3][:count], a[i+1::3], a[i+2::3]):
            for x in list(points):
                if start <= x < end:
                    mapped[x+delta] += points.pop(x)
        points.update(mapped)
        i += 3*count
    out = []
    for x in sorted(points):
        if out and out[-2] == x and out[-1] == points[x]:
            out[-2] += 1
        else:
            out += [x, x+1, points[x]]
    return out


def scalar(a):
    from itertools import groupby
    finals = []
    for x in range(*a[:2]):
        i = 2
        while i < len(a):
            stop = i+1+3*a[i]
            for j in range(i+1, stop, 3):
                if a[j] <= x < a[j+1]:
                    x += a[j+2]
                    break
            i = stop
        finals.append(x)
    out = []
    for x, group in groupby(sorted(finals)):
        n = len(list(group))
        if out and out[-2:] == [x, n]:
            out[-2] = x+1
        else:
            out.extend([x, x+1, n])
    return out


def maps():
    for k in range(28):
        x = k-10
        if k >= 10:
            rng = Random(429+k)
            row = [-k, k+1]
            for _ in range(k//4):
                row.append(5)
                for _ in range(5):
                    s = rng.randrange(-k, k)
                    row.extend([s, s+rng.randint(1, k), rng.randint(-k, k)])
            yield row
            continue
        yield [x, x+8, 1, x, x+8, 1] + ([] if k % 4 == 0 else
            [3, x+1, x+4, 3, x+1, x+7, -2, x+7, x+8, -4, 1, x+3, x+5, k % 3])


def py43():
    return make("PY-043", "Compose overlapping range migrations without losing aliases", """
    process(a) gets [lo,hi], then stages, each count followed by count
    (start,end,delta) triples. Start with one copy of each integer in [lo,hi).
    In each stage translate every copy by the FIRST matching delta where
    start <= position < end. Nonmatches stay. Keep multiplicity on collisions.
    Return flat triples (begin,exclusive end,multiplicity) of maximal positive
    constant-multiplicity consecutive ranges in ascending order. Signed integer
    coordinates. 1..512 input points. All ranges are half open.
    """, maps(), translate, scalar, ("x < end", "x <= end"),
                ("points.update(mapped)", "points = mapped"),
                ("mapped[x+delta] +=", "mapped[x+delta] -="))


def decode(a):
    output, body = [0], []
    escaped = False
    for byte in a:
        if byte == -1:
            continue
        if byte == 126:
            if escaped or (body and (len(body) < 2 or body[0] != len(body)-2
                                    or sum(body) % 256)):
                output[0] += 1
            elif body:
                output.extend(body[:-1])
            body.clear()
            escaped = False
        elif escaped:
            body.append(byte ^ 32)
            escaped = False
        elif byte == 125:
            escaped = True
        else:
            body.append(byte)
    return output


def split_frames(a):
    buf = []
    out = [0]
    for x in (v for v in a if v >= 0):
        if x != 126:
            buf.append(x)
            continue
        if not buf:
            continue
        values = []
        it = iter(buf)
        for y in it:
            values.append(next(it, -1) ^ 32 if y == 125 else y)
        if min(values) >= 0 and len(values) == values[0]+2 and sum(values) & 255 == 0:
            out += values[:-1]
        else:
            out[0] += 1
        buf = []
    return out


def packets():
    for k in range(28):
        row = [1, k, 255-k, 126]
        if k % 4:
            row += [126, 1, 125, -1, 94, 129, 126, 0, 1, 126, 125, 126,
                    1, 255, 126, 0, 0, 126, 125, 93, -1]
        if k >= 10:
            rng = Random(780+k)
            row.append(126)
            for i in range(k):
                payload = [rng.choice([0, 125, 126, rng.randrange(256)]) for _ in range(i)]
                for b in [i, *payload, (-i-sum(payload)+int(i % 3 == 2)) % 256]:
                    row.extend([125, -1, b ^ 32] if b in (125, 126) else [b])
                row.append(126)
        yield row


def py44():
    return make("PY-044", "Resynchronize a chunked, escaped byte stream", """
    process(a) gets raw bytes and -1 chunk boundaries. Ignore boundaries even
    inside escape pairs. Raw 126 always ends the current frame. Ignore empty
    frames and any unterminated tail. Within a frame 125 escapes the next byte
    (XOR it with 32). Dangling escape makes a frame invalid. Decoded frame is
    length, payload of exactly that length, checksum. The sum of ALL decoded
    bytes must be zero modulo 256. Return [invalid frame count] then length and
    payload for each valid frame in order, omitting checksums. Length 0 is valid.
    """, packets(), decode, split_frames, ("if escaped or", "if False or"),
                ("byte ^ 32", "byte"), ("or sum(body) % 256", "or False"))


TASKS = (py41, py42, py43, py44)
