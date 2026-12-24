from engine import select


class Index:
    def __init__(self, runs):
        self._data = [x for x, n in runs for _ in range(n)]
        self.reads = 0

    def __len__(self):
        return len(self._data)

    def __getitem__(self, i):
        if type(i) != int or i < 0 or i >= len(self):
            raise IndexError(i)
        self.reads += 1
        return self._data[i]


def solve(runs, queries):
    archive = Index(runs)
    positions = select(archive, queries)
    return positions + [int(archive.reads <= 2 * len(queries) * len(archive).bit_length())]
