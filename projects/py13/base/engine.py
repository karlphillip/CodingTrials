import asyncio


class Loader:
    def __init__(self, read):
        self.read = read
        self.pending = {}

    async def get(self, key):
        if key not in self.pending:
            self.pending[key] = asyncio.create_task(self.read(key))
        return await self.pending[key]

    async def drain(self):
        await asyncio.gather(*self.pending.values(), return_exceptions=True)
        self.pending.clear()
