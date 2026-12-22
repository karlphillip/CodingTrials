from functools import lru_cache


def associate(tracks, hits, gate2):
    missing = len(hits)

    @lru_cache(None)
    def visit(i, used):
        if i == len(tracks):
            return 0, 0, ()
        c, x, y, u, v, age = tracks[i]
        n, d, seq = visit(i + 1, used)
        best = n + 1, d, (missing,) + seq
        for j, (tag, a, b) in enumerate(hits):
            cost = (a - x - u * age) ** 2 + (b - y - v * age) ** 2
            if c != tag or (used >> j) & 1 or cost > gate2:
                continue
            n, d, seq = visit(i + 1, used | 1 << j)
            best = min(best, (n, d + cost, (j,) + seq))
        return best

    return [j if j < missing else -1 for j in visit(0, 0)[2]]
