"""Bounded async prefetch with deterministic gates and cancellation while suspended."""
from controller.challenge import variant
from controller.pilot import python_case


def cases():
    for k in range(28):
        n = 6+k % 6
        mode = k % 5
        yield [n, 1 if mode == 0 else 2+k % 3, mode, 1+k % (n-3), 91+k]


def oracle(row):
    n, limit, mode, at, offset = row
    count = n if mode in (0, 4) else at+int(mode == 1)
    return [*[offset+7*i for i in range(count)], -mode,
            min(n, (n if mode in (0, 4) else at+limit)), 1, 1]


SPEC = """
Implement an async generator batches(keys, worker, limit) yielding results
in key order. Keys is a finite single-pass iterator. Before waiting for
each result, start exactly min(limit, remaining) workers including the
current one. Count completed but unconsumed results against this bound.
Do not start a replacement or pull more keys while suspended at yield.
The consumer can resolve later keys first, pause before requesting more,
close the generator early, cancel an in-flight anext or inject a worker
LookupError. Propagate the original exception at its position, propagate
cancellation and cancel and join all outstanding work on every exit.
Release worker resources exactly once. Use asyncio tasks, no sleeps,
polling, blocking calls or global state. Tests use event gates, with up to
40 ready-queue turns for each handoff. Input is [count,limit,mode,at,offset].
Trace is successful values, negative mode, number started and two cleanup bits.
"""

CONSUMER = """import asyncio
from engine import batches

async def run(row):
    n, limit, mode, at, offset = row
    gates = [asyncio.Event() for i in range(n)]
    starts, exits, reads = [], [], []
    fault = LookupError("injected")
    def keys():
        for i in range(n):
            reads.append(i)
            yield i
    async def work(i):
        starts.append(i)
        try:
            await gates[i].wait()
            if mode == 2 and i == at:
                raise fault
            return offset+7*i
        finally:
            exits.append(i)
    stream = batches(keys(), work, limit)
    trace = []
    for i in range(n):
        request = asyncio.create_task(anext(stream))
        required = min(n,i+limit)
        for turn in range(40):
            await asyncio.sleep(0)
            if len(starts) >= required:
                break
        if sorted(starts) != list(range(required)) or len(reads) != required:
            request.cancel()
            await asyncio.gather(request,return_exceptions=True)
            await stream.aclose()
            return [-10]
        if mode == 3 and i == at:
            request.cancel()
            try:
                await request
            except asyncio.CancelledError:
                break
            return [-11]
        if mode == 4:
            for later in reversed(range(i+1,required)):
                gates[later].set()
            await asyncio.sleep(0)
        gates[i].set()
        try:
            trace.append(await request)
        except LookupError as exc:
            if exc is not fault:
                return [-12]
            break
        await asyncio.sleep(0)
        if len(reads)!=required:
            return [-13]
        if mode == 1 and i == at:
            await stream.aclose()
            break
    else:
        if await anext(stream,None) is not None:
            return [-14]
    return trace+[-mode,len(starts),int(sorted(exits)==sorted(starts)),
                  int(len(asyncio.all_tasks())==1)]

def solve(row):
    return asyncio.run(run(row))
"""

REFERENCE = """import asyncio
from collections import deque

async def batches(keys,worker,limit):
    pending = deque()
    try:
        while True:
            while len(pending)<limit:
                try:
                    k = next(keys)
                except StopIteration:
                    break
                pending.append(asyncio.create_task(worker(k)))
            if not pending:
                return
            result = await pending[0]
            pending.popleft()
            yield result
    finally:
        for t in pending:
            t.cancel()
        await asyncio.gather(*pending,return_exceptions=True)
"""

OTHER = """import asyncio
from itertools import islice

async def batches(keys,worker,limit):
    running = {}
    try:
        for i,x in enumerate(islice(keys,limit)):
            running[i] = asyncio.ensure_future(worker(x))
        current = 0
        while running:
            yield await running.pop(current)
            for x in keys:
                running[current+limit] = asyncio.ensure_future(worker(x))
                break
            current += 1
    finally:
        tasks = list(running.values())
        for t in tasks:
            if not t.done():
                t.cancel()
        if tasks:
            await asyncio.gather(*tasks,return_exceptions=True)
"""

STARTER = """async def batches(keys,worker,limit):
    for key in keys:
        yield await worker(key)
"""


def build():
    edits = {"prefetch": ("len(pending)<limit", "len(pending)<=limit"),
             "cleanup": ("for t in pending:", "pending.clear()\n        for t in pending:"),
             "identity": ("result = await pending[0]",
                          "try:\n                result = await pending[0]\n"
                          "            except LookupError:\n                raise LookupError('copy')")}
    return python_case("PY-052", "Cancel and resume an asynchronous batch", SPEC, cases(), oracle,
                       CONSUMER, REFERENCE, OTHER, STARTER,
                       {k: variant(REFERENCE, v) for k, v in edits.items()})
