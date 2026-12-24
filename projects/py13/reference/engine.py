import asyncio


class Loader:
    def __init__(self, read):
        self.read = read
        self.pending = {}

    async def get(self, key):
        task = self.pending.get(key)
        if task is None or task.done():
            task = asyncio.create_task(self.read(key))
            self.pending[key] = task

            def retire(done):
                if self.pending.get(key) is done:
                    self.pending.pop(key)
                if not done.cancelled():
                    done.exception()

            task.add_done_callback(retire)
        return await asyncio.shield(task)

    async def drain(self):
        while self.pending:
            await asyncio.gather(*tuple(self.pending.values()), return_exceptions=True)
