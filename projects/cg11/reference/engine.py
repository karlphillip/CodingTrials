from functools import lru_cache


def bounds(parents, local, boxes):
    @lru_cache(None)
    def world(i):
        m = [local[i][j : j + 4] for j in (0, 4, 8)] + [[0, 0, 0, 1]]
        if parents[i] < 0:
            return m
        return [
            [sum(x * y for x, y in zip(row, col)) for col in zip(*m)] for row in world(parents[i])
        ]

    out = []
    for i, box in enumerate(boxes):
        center = [(box[j] + box[j + 3]) / 2 for j in range(3)]
        ext = [(box[j + 3] - box[j]) / 2 for j in range(3)]
        m = world(i)[:3]
        c = [row[3] + sum(a * b for a, b in zip(row, center)) for row in m]
        e = [sum(abs(a) * b for a, b in zip(row, ext)) for row in m]
        out.extend(x - y for x, y in zip(c, e))
        out.extend(x + y for x, y in zip(c, e))
    return out
