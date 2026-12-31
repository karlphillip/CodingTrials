"""Lossless and resource-constrained plan oracles. No model code runs here."""

from controller.pipelines import Stage
from domains.cpp import coding as native


def stream(x, mode):
    from functools import lru_cache

    data = sum(x, [])
    n = len(data)

    @lru_cache(None)
    def f(i):
        if i == n:
            return 0, 1
        edges = [(j, 3 + 4 * (j - i)) for j in range(i + 1, min(n, i + 8) + 1)]
        for d in range(1, min(i, 16) + 1):
            for j in range(i, min(i + 12, n)):
                if data[j] != data[j - d]:
                    break
                if j - i >= 1 and (mode or j - i + 1 <= d):
                    edges.append((j + 1, 6 + d.bit_length()))
        options = [(w + f(j)[0], f(j)[1]) for j, w in edges]
        cost = min(c for c, _ in options)
        return cost, sum(t for c, t in options if c == cost) % 1000000007

    return list(f(0))


def stream_forward(x, mode):
    a = [v for row in x for v in row]
    n = len(a)
    dp = [[10**9, 0] for _ in range(n + 1)]
    dp[0] = [0, 1]
    for i, (cost, count) in enumerate(dp):
        for size in range(1, min(12, n - i) + 1):
            fees = [3 + 4 * size] if size <= 8 else []
            for d in range(1 if mode else size, min(16, i) + 1):
                if size >= 2 and a[i : i + size] == a[i - d : i + size - d]:
                    fees.append(6 + d.bit_length())
            for fee in fees:
                dest = dp[i + size]
                if dest[0] > fee + cost:
                    dest[:] = [fee + cost, 0]
                if dest[0] == fee + cost:
                    dest[1] = (dest[1] + count) % 1000000007
    return dp[-1]


def bands(x, mode):
    from functools import lru_cache

    n = len(x)

    @lru_cache(None)
    def solve(i, last, locked):
        if i == n:
            return 0, 1
        ans, ways = 10**9, 0
        for p in range(3):
            change = last != -1 and last != p
            if locked and change:
                continue
            bits = 0
            for j in range(i, min(n, i + 4)):
                for k, v in enumerate(x[j]):
                    pred = (
                        0
                        if p == 0
                        else (x[j][k - 1] if k else 0) if p == 1 else (x[j - 1][k] if j else 0)
                    )
                    bits = max(bits, (v ^ pred).bit_length())
                a, b = solve(j + 1, p, change)
                a += 5 + bits * (j - i + 1) * len(x[j]) + 3 * change
                if mode:
                    a += (8 - a % 8) % 8 if j + 1 == n else 0
                if a < ans:
                    ans, ways = a, 0
                if a == ans:
                    ways += b
        return ans, ways % 1000000007

    return list(solve(0, -1, False))


def bands_prefix(x, mode):
    states = [{} for _ in range(len(x) + 1)]
    states[0][(-1, False)] = (0, 1)
    for end in range(1, len(x) + 1):
        for p in range(3):
            largest = 0
            for i in range(end - 1, max(-1, end - 5), -1):
                d = [0] * len(x[i])
                if p == 1:
                    d = [0] + x[i][:-1]
                if p == 2 and i:
                    d = x[i - 1]
                largest = max(largest, max(a ^ b for a, b in zip(x[i], d)))
                for (prev, lock), (value, count) in states[i].items():
                    flip = prev not in (-1, p)
                    if flip and lock:
                        continue
                    w = 5 + 3 * flip + largest.bit_length() * (end - i) * len(d)
                    if mode and end == len(x):
                        w = (w + 7) // 8 * 8
                    v = value + w
                    a, b = states[end].get((p, flip), (10**9, 0))
                    if v <= a:
                        states[end][p, flip] = v, ((b if v == a else 0) + count) % 1000000007
    best = min(v for v, _ in states[-1].values())
    return [best, sum(c for v, c in states[-1].values() if v == best) % 1000000007]


def cuts(x, mode):
    from functools import lru_cache

    if not x:
        return [0, 1]

    @lru_cache(None)
    def f(i, j, u, v):
        cells = [z for line in x[i:u] for z in line[j:v]]
        cost = 7 + len(cells) * (max(cells) - min(cells)).bit_length()
        ways = 1
        for axis in (0, 1):
            for k in (range(i + 1, u) if axis == 0 else range(j + 1, v)):
                a, b = (
                    (f(i, j, k, v), f(k, j, u, v)) if axis == 0 else (f(i, j, u, k), f(i, k, u, v))
                )
                proposal = a[0] + b[0] + (1 if mode else 4) + axis
                if proposal < cost:
                    cost, ways = proposal, 0
                if proposal == cost:
                    ways += a[1] * b[1]
        return cost, ways % 1000000007

    return list(f(0, 0, len(x), len(x[0])))


def cuts_bottom(x, mode):
    if not x:
        return [0, 1]
    h, w = len(x), len(x[0])
    table = {}
    for height in range(1, h + 1):
        for width in range(1, w + 1):
            for i in range(h - height + 1):
                for j in range(w - width + 1):
                    lines = [r[j : j + width] for r in x[i : i + height]]
                    bits = (max(map(max, lines)) - min(map(min, lines))).bit_length()
                    options = [(7 + width * height * bits, 1)]

                    def add(l, r, fee):
                        options.append((l[0] + r[0] + fee, l[1] * r[1]))

                    for k in range(1, height):
                        add(
                            table[i, j, k, width],
                            table[i + k, j, height - k, width],
                            1 if mode else 4,
                        )
                    for k in range(1, width):
                        add(
                            table[i, j, height, k],
                            table[i, j + k, height, width - k],
                            2 if mode else 5,
                        )
                    v = min(options)[0]
                    table[i, j, height, width] = (
                        v,
                        sum(n for a, n in options if a == v) % 1000000007,
                    )
    return list(table[0, 0, h, w])


def rails(x, mode):
    if not x:
        return [0, 1]
    from functools import lru_cache

    w = len(x[0])

    @lru_cache(None)
    def f(i, a, b):
        if i == len(x):
            return 0, 1
        costs = []
        for l in range(max(0, a - 1), min(w, a + 2)):
            for r in range(max(l + 1, b - 1), min(w, b + 2)):
                v, n = f(i + 1, l, r)
                costs.append(
                    (
                        v
                        + x[i][l]
                        + x[i][r]
                        + 2 * abs((b - a) - (r - l))
                        + mode * (l != a or r != b) * 3,
                        n,
                    )
                )
        best = min(costs)[0]
        return best, sum(n for v, n in costs if v == best) % 1000000007

    return list(f(0, 0, w - 1))


def rails_forward(x, mode):
    if not x:
        return [0, 1]
    dp = {(0, len(x[0]) - 1): (0, 1)}
    for row in x:
        new = {}
        for (u, v), (cost, num) in dp.items():
            for a in range(-1, 2):
                for b in range(-1, 2):
                    i, j = u + a, v + b
                    if 0 <= i < j < len(row):
                        val = (
                            cost
                            + row[i]
                            + row[j]
                            + 2 * abs(a - b)
                            + (3 if mode and (a or b) else 0)
                        )
                        old, n = new.get((i, j), (10**9, 0))
                        if val <= old:
                            new[i, j] = val, (num + (n if val == old else 0)) % 1000000007
        dp = new
    best = min(dp.values())[0]
    return [best, sum(n for v, n in dp.values() if v == best) % 1000000007]


PLANS = [
    Stage(
        "overlapping dictionary encoding",
        """
Flatten the resolved grid row-major. Cover it exactly by sequential tokens.
A literal of length L=1..8 costs 3+4L. A copy of length L=2..12 from
distance D=1..16 costs 6+bit_length(D), where bit_length(0)=0 and positive
values use their unsigned binary width. At position i require D<=i and
x[j]=x[j-D] for all i<=j<i+L. When C is false require L<=D. When true
allow overlapping copies. Return [minimum total cost,number of optimal
tokenizations]. Type, length and distance distinguish tokens.""",
        stream,
        stream_forward,
        native.STREAM,
    ),
    Stage(
        "stateful predictive packetization",
        """
Partition rows into consecutive packets of 1..4 whole rows. Each uses one
predictor, either zero, the left cell, or the cell above (missing neighbor
is zero, use original resolved cells even across packet boundaries).
Let b be the largest bit_length(value XOR predictor) in this packet, zero
for all-zero residuals. Fee = 5 + b times the cell count + 3 if switching
predictor from the preceding packet. The first packet never switches. Two
successive packet boundaries cannot both switch. When C is true round
only the LAST packet's full fee up to a multiple of 8. Return [minimum
total fee,number of optimal plans]. Different cuts or predictor labels
count separately even when residuals coincide.""",
        bands,
        bands_prefix,
        native.BANDS,
    ),
    Stage(
        "optimal rectangular subdivision",
        """
Encode the entire resolved grid recursively. A rectangle can be one leaf
costing 7 + area * bit_length(max-min) over its cells (zero range uses 0
bits), or split into two nonempty rectangles at any full interior grid line.
A horizontal cut costs 4, vertical costs 5. When C is true subtract 3 per
cut. Pay both children recursively. Return [minimum total cost,number of
optimal trees]. Distinguish split axes, positions and subtree choices, but
not evaluation order of independent children.""",
        cuts,
        cuts_bottom,
        native.CUTS,
    ),
    Stage(
        "paired path optimization",
        """
Trace two ordered rails, starting immediately before row zero at columns
0 and W-1. Enter each row by independently moving each column by -1, 0
or +1, remaining inside and strictly left < right. Pay the two visited
cell values plus twice the absolute change in rail separation from the
previous positions. When C is true also pay 3 per row where either or
both columns move. End anywhere on the last row. Return [minimum total
cost,number of optimal sequences of column pairs].""",
        rails,
        rails_forward,
        native.RAILS,
    ),
]
