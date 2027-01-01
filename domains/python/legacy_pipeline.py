"""Old approximate plans shipped only in the repair starters."""


def literal(x, mode):
    if not x:
        return [0, 1]
    # The original stream format only supported literal packets.
    n = len(x) * len(x[0])
    return [4 * n + 3 * ((n + 7) // 8), 1]


def bands(x, mode):
    if not x:
        return [0, 1]
    # Pack four rows at a time without prediction.
    w = len(x[0])
    bits = 0
    for i in range(0, len(x), 4):
        rows = x[i : i + 4]
        bits += 5 + len(rows) * w * max(map(max, rows)).bit_length()
    if mode:
        bits = 8 * ((bits + 7) // 8)
    return [bits, 1]


def tiles(x, mode):
    if not x:
        return [0, 1]

    def estimate(grid):
        h, w = len(grid), len(grid[0])
        score = 7 + h * w * (max(map(max, grid)) - min(map(min, grid))).bit_length()
        if score <= 15:
            return score
        if h >= w and h > 1:
            return min(score, 4 + estimate(grid[: h // 2]) + estimate(grid[h // 2 :]))
        if w > 1:
            return min(
                score,
                5
                + estimate([row[: w // 2] for row in grid])
                + estimate([row[w // 2 :] for row in grid]),
            )
        return score

    return [estimate(x), 1]


def rails(x, mode):
    if not x:
        return [0, 1]
    a, b = 0, len(x[0]) - 1
    total = 0
    for row in x:
        cost, a, b = min(
            (row[i] + row[j] + 2 * abs(j - i - b + a), i, j)
            for i in range(max(a - 1, 0), min(a + 2, len(row)))
            for j in range(max(i + 1, b - 1), min(b + 2, len(row)))
        )
        total += cost
    return [total, 1]


STARTERS = (literal, bands, tiles, rails)
