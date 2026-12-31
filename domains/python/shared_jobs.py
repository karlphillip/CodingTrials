from controller.collection_tasks import python


def cases():
    for k in range(28):
        yield [
            20 + k,
            k % 2 if k % 7 else 0,
            int(k >= 4 and k % 7 and k % 3 != 0),
            int(k >= 4 and k % 7 and k % 4 > 1),
            int(k >= 4 and k % 7 and k % 3 == 0),
            1 + k % 5,
        ]


def oracle(row):
    x, joined, expire, refresh, negative, age = row
    result = [-1 if expire else x] + ([x] if joined or expire else [])
    latest = x + refresh
    cached = -latest if negative else latest
    if negative and not refresh:
        result = [-x if n == x else n for n in result]
    miss = age >= (2 if negative else 5)
    return [1 + refresh + int(miss), *result, cached, (x + 1 + refresh if miss else cached), 1]


SPEC = """
Implement Cache(load, clock) with async get(key) and synchronous invalidate(key).
Concurrent callers share one load(key) coroutine per key and generation.
A subscriber's deadline cancels just that subscriber, even when it started
the load. Cache successful integer results for 5 ticks and LookupError
failures (same args) for 2, from completion, expiring at equality. clock()
returns integer ticks. Invalidation removes cached entries and lets a new
generation start immediately. Subscribers to the old load still receive its
result even when it finishes last. Never publish stale completions.
Observe the gated probe for the output order. Each action can take up to 32
ready-queue turns. No polling, sleeping, or leftover jobs after completion.
"""
PROBE = """import asyncio
from engine import Cache

async def run(row):
    x,join,cancel,refresh,negative,age=row
    events=[asyncio.Event() for i in range(10)]
    calls=[]
    tick=0
    async def load(key):
        n=len(calls)
        calls.append(key)
        await events[n].wait()
        if negative and n==refresh:raise LookupError(x+n)
        return x+n
    async def turn():
        for _ in range(32):await asyncio.sleep(0)
    cache=Cache(load,lambda:tick)
    async def read():
        try:return await cache.get('tiles')
        except LookupError as exc:return -exc.args[0]
        except asyncio.CancelledError:return -1
    tasks=[asyncio.create_task(read())]
    await turn()
    if join or cancel:tasks.append(asyncio.create_task(read()))
    await turn()
    if cancel:tasks[0].cancel()
    await turn()
    if refresh:
        cache.invalidate('tiles')
        fresh=asyncio.create_task(read())
        await turn()
        events[1].set()
        await turn()
        if not fresh.done():return [0]
        await fresh
    tick=1
    for event in events:event.set()
    results=await asyncio.gather(*tasks)
    first=await read()
    tick=age if refresh else age+1
    late=await read()
    await turn()
    return [len(calls),*results,first,late,int(len(asyncio.all_tasks())==1)]

def solve(row):return asyncio.run(run(row))
"""
REF = """import asyncio
class Cache:
    def __init__(self,load,clock):
        self.load,self.clock=load,clock
        self.jobs={}
        self.ready={}
    def invalidate(self,k):
        self.ready.pop(k,None)
        self.jobs.pop(k,None)
    async def fill(self,k):
        try:pair=(True,await self.load(k))
        except LookupError as e:pair=(False,e.args)
        if self.jobs.get(k) is asyncio.current_task():
            self.ready[k]=(self.clock()+(5 if pair[0] else 2),pair)
            self.jobs.pop(k,None)
        return pair
    async def get(self,k):
        if k in self.ready and self.clock()<self.ready[k][0]:
            ok,value=self.ready[k][1]
        else:
            if k not in self.jobs:self.jobs[k]=asyncio.create_task(self.fill(k))
            ok,value=await asyncio.shield(self.jobs[k])
        if not ok:raise LookupError(*value)
        return value
"""
ALT = """import asyncio
class Cache:
    def __init__(self,load,clock):
        self.load=load
        self.now=clock
        self.entries={}
    def invalidate(self,key):
        self.entries.pop(key,None)
    async def get(self,key):
        job,expires=self.entries.get(key,(None,0))
        if job is None or self.now()>=expires:
            job=asyncio.create_task(self.load(key))
            self.entries[key]=(job,float("inf"))
            def done(task):
                if self.entries.get(key,(None,))[0] is task:
                    life=2 if task.exception() else 5
                    self.entries[key]=(task,self.now()+life)
            job.add_done_callback(done)
        return await asyncio.shield(job)
"""
START = """class Cache:
    def __init__(self,load,clock):
        self.load=load
        self.values={}
    def invalidate(self,key):
        self.values.pop(key,None)
    async def get(self,key):
        if key not in self.values:self.values[key]=await self.load(key)
        return self.values[key]
"""


def build():
    return python(
        "PY-058",
        "Shared computation cache",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {
            "cancel": ("asyncio.shield(self.jobs[k])", "self.jobs[k]"),
            "stale": ("if self.jobs.get(k) is asyncio.current_task():", "if True:"),
            "failure_ttl": ("else 2)", "else 5)"),
        },
        PROBE,
    )
