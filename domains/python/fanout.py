from controller.collection_tasks import python


def cases():
    for k in range(28):
        n = 6 + k % 5
        yield [
            k + 1,
            1 if k % 7 == 0 else 2 + k % 3,
            0 if k < 4 or k % 7 == 0 else k % 4,
            *[i if k < 4 else (i // 2 if k >= 4 and k % 4 == 3 else i) % 4 for i in range(n)],
        ]


def oracle(row):
    x, limit, mode, *keys = row
    waiting = list(range(len(keys)))
    live = []
    starts = []
    while waiting or live:
        for i in waiting[:]:
            if len(live) < limit and all(keys[j] != keys[i] for j in live):
                starts.append(i)
                live.append(i)
                waiting.remove(i)
        if mode in (1, 2):
            break
        live.remove(max(live))
    return [min(limit, len(set(keys))), *starts, -1, mode if mode in (1, 2) else 0, 1, 1] + (
        [] if mode in (1, 2) else [x + i for i in range(len(keys))]
    )


SPEC = """
Implement async scatter(keys, worker, limit) returning results in input order.
Each worker(index) is a coroutine. Start at most limit tasks at once. No two
active jobs may have the same key. On every opening choose the lowest pending
index whose key is free. Propagate the original exception or cancellation.
Before exiting, cancel and join all outstanding jobs. No sleeping or polling.
The probe releases one active worker at a time (highest index first) or injects
a failure or cancellation at the first full wave. A scheduling handoff is
limited to 64 ready-queue turns. Output includes start order, status, cleanup
and successful results. Limit is positive.
"""
PROBE = """import asyncio
from engine import scatter

async def run(row):
    x,limit,mode,*keys=row
    gates=[asyncio.Event() for i in keys]
    start=[];end=[];fault=LookupError('worker')
    async def work(i):
        start.append(i)
        try:
            await gates[i].wait()
            if mode==1:raise fault
            return x+i
        finally:end.append(i)
    wave=0
    t=asyncio.create_task(scatter(keys,work,limit))
    for step in range(len(keys)):
        for _ in range(64):await asyncio.sleep(0)
        if t.done():break
        live=set(start)-set(end)
        if step==0:wave=len(live)
        if not live or mode==2:t.cancel();break
        gates[max(live)].set()
        if mode==1:break
    for _ in range(64):await asyncio.sleep(0)
    if not t.done():t.cancel()
    ans=[];status=0
    try:ans=await t
    except LookupError as e:status=1 if e is fault else -3
    except asyncio.CancelledError:status=2
    return [wave]+start+[-1,status,int(sorted(start)==sorted(end)),int(len(asyncio.all_tasks())==1)]+ans

def solve(row):return asyncio.run(run(row))
"""
REF = """import asyncio

async def scatter(keys,worker,limit):
    pending=list(range(len(keys)))
    running={}
    out=[None]*len(keys)
    try:
        while pending or running:
            busy={keys[j] for j in running.values()}
            for i in pending[:]:
                if len(running)>=limit:break
                if keys[i] in busy:continue
                pending.remove(i)
                busy.add(keys[i])
                running[asyncio.create_task(worker(i))]=i
            ready,_=await asyncio.wait(running,return_when=asyncio.FIRST_COMPLETED)
            for t in ready:
                idx=running.pop(t)
                out[idx]=t.result()
        return out
    except asyncio.CancelledError:
        raise
    finally:
        for t in running:t.cancel()
        await asyncio.gather(*running,return_exceptions=True)
"""
ALT = """import asyncio
from collections import defaultdict,deque

async def scatter(keys,worker,limit):
    groups=defaultdict(deque)
    for i,k in enumerate(keys):groups[k].append(i)
    head={q[0] for q in groups.values()}
    queue=asyncio.Queue()
    tasks={}
    out=[None]*len(keys)
    try:
        while head or tasks:
            while head and len(tasks)<limit:
                i=min(head);head.remove(i)
                task=asyncio.create_task(worker(i))
                tasks[task]=i
                task.add_done_callback(queue.put_nowait)
            t=await queue.get()
            i=tasks.pop(t)
            out[i]=await t
            q=groups[keys[i]]
            q.popleft()
            if q:head.add(q[0])
        return out
    finally:
        for t in tasks:t.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
"""
START = """async def scatter(keys,worker,limit):
    return [await worker(i) for i in range(len(keys))]
"""


def build():
    return python(
        "PY-053",
        "Ordered async fan-out",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {
            "identity": (
                "out[idx]=t.result()",
                "try:out[idx]=t.result()\n                except LookupError:raise LookupError()",
            ),
            "cancel": (
                "except asyncio.CancelledError:\n        raise",
                "except asyncio.CancelledError:\n        return []",
            ),
            "keys": ("if keys[i] in busy:continue", "if False:continue"),
        },
        PROBE,
    )
