import asyncio

from engine import Loader


async def run(waves):
    async def read(key):
        calls.append(key)
        try:
            await gate.wait()
        except asyncio.CancelledError:
            stopped.append(key)
            raise
        if key in errors:
            raise ValueError(key)
        return 100 * step + key

    out = []
    loader = Loader(read)
    for step, (keys, cancel, errors) in enumerate(waves, 1):
        gate, calls, stopped = asyncio.Event(), [], []
        tasks = [asyncio.create_task(loader.get(k)) for k in keys]
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        for i in cancel:
            tasks[i].cancel()
        await asyncio.sleep(0)
        gate.set()
        vals = await asyncio.gather(*tasks, return_exceptions=True)
        await loader.drain()
        out += [
            -1 if isinstance(v, asyncio.CancelledError) else -2 if isinstance(v, ValueError) else v
            for v in vals
        ]
        out.extend([-3, len(calls), len(stopped), len(loader.pending)])
    return out


def solve(waves):
    return asyncio.run(run(waves))
