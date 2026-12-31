"""Small-image pipelines. The alternate front ends run actual OpenCV kernels in the worker."""

from controller.pipelines import Stage


def flood(x, mode):
    if not x:
        return []
    h, w = len(x), len(x[0])
    out = [[0] * w for _ in x]
    seen = set()
    for i in range(h):
        for j in range(w):
            if (i, j) in seen or x[i][j] < 6:
                continue
            q = [(i, j)]
            seen.add((i, j))
            for a, b in q:
                for r in range(max(0, a - 1), min(h, a + 2)):
                    for c in range(max(0, b - 1), min(w, b + 2)):
                        if not mode and r != a and c != b:
                            continue
                        if x[r][c] >= 6 and (r, c) not in seen:
                            q.append((r, c))
                            seen.add((r, c))
            if any(x[u][v] >= 13 for u, v in q):
                for a, b in q:
                    out[a][b] = 1 + (len(q) - 1) % 15
    return out


def flood_cv(x, mode):
    if not x:
        return []
    import cv2
    import numpy as np

    a = np.asarray(x, np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStatsWithAlgorithm(
        (a >= 6).astype(np.uint8), 8 if mode else 4, cv2.CV_32S, cv2.CCL_WU
    )
    lut = np.zeros(n, np.uint8)
    for k in np.unique(labels[a >= 13]):
        lut[k] = 1 + (int(stats[k, cv2.CC_STAT_AREA]) - 1) % 15
    return lut[labels].tolist()


FLOOD = Stage(
    "seeded component reconstruction",
    """
Foreground is input >=6. Find connected components using four neighbors,
or eight when A. Retain components containing a seed of value >=13.
Label every pixel in a retained component 1+(area-1)%15, where area
counts all of its foreground pixels. Everything else becomes zero.""",
    flood,
    flood_cv,
)


def contrast(x, mode):
    if not x:
        return []
    h, w = len(x), len(x[0])
    out = []
    for i, row in enumerate(x):
        line = []
        for j, v in enumerate(row):
            a = [
                x[r][c]
                for r in range(max(0, i - 2), min(h, i + 3))
                for c in range(max(0, j - 2), min(w, j + 3))
            ]
            f = [a.count(k) for k in range(16)]
            if mode:
                f = [min(2, n) for n in f]
                extra = len(a) - sum(f)
                f = [n + extra // 16 + int(k < extra % 16) for k, n in enumerate(f)]
            line.append(15 * sum(f[: v + 1]) // len(a))
        out.append(line)
    return out


def contrast_cv(x, mode):
    if not x:
        return []
    import cv2
    import numpy as np

    a = np.asarray(x, np.uint8)
    bins = np.stack(
        [
            cv2.boxFilter(
                (a == k).astype(np.uint8),
                cv2.CV_32S,
                (5, 5),
                normalize=False,
                borderType=cv2.BORDER_CONSTANT,
            )
            for k in range(16)
        ]
    )
    n = bins.sum(axis=0)
    if mode:
        bins = np.minimum(bins, 2)
        r = n - bins.sum(axis=0)
        bins = bins + r // 16 + (np.arange(16)[:, None, None] < r % 16)
    return (15 * np.take_along_axis(bins.cumsum(axis=0), a[None], axis=0)[0] // n).tolist()


CONTRAST = Stage(
    "clipped local equalization",
    """
At each pixel form a histogram over the in-bounds portion of the centered
5 by 5 window, with 16 bins. When A, cap each bin at 2 then redistribute
all excess counts one per bin cyclically from bin 0, without re-clipping.
Output floor(15 * inclusive cumulative count through the original center
value / number of in-bounds samples). No subtraction of the first bin.""",
    contrast,
    contrast_cv,
)


def motion(x, mode):
    if not x:
        return []
    w = len(x[0])

    def match(a, b, i):
        def score(j):
            total = sum(
                abs(a[min(w - 1, max(0, i + k))] - b[min(w - 1, max(0, j + k))])
                for k in range(-2, 3)
            )
            return total, abs(i - j), j

        return min(range(max(0, i - 3), min(w, i + 4)), key=score)

    out = [[0] * w]
    for cur, ref in zip(x[1:], x):
        row = []
        for j in range(w):
            dest = match(cur, ref, j)
            row.append(15 if mode and match(ref, cur, dest) != j else 4 + dest - j)
        out.append(row)
    return out


def motion_cv(x, mode):
    if not x:
        return []
    import numpy as np
    import cv2

    w = len(x[0])
    a = cv2.copyMakeBorder(np.array(x, np.int16), 0, 0, 2, 2, cv2.BORDER_REPLICATE)
    strips = np.stack([a[:, k : k + 5] for k in range(w)], axis=1)
    idx = np.arange(w)
    delta = np.abs(idx[:, None] - idx)

    def winner(cost):
        return np.where(delta <= 3, 10 * cost + delta, 100000).argmin(axis=1)

    out = [[0] * w]
    for p, q in zip(strips[1:], strips):
        d = np.abs(p[:, None] - q).sum(axis=2)
        u = winner(d)
        out.append(np.where(mode & (winner(d.T)[u] != idx), 15, 4 + u - idx).tolist())
    return out


MOTION = Stage(
    "bidirectional block correspondence",
    """
Rows are successive scanlines. First output row is zero. Match every
center j to k in the previous INPUT row with |k-j|<=3. Minimize sum
of absolute differences between their 5-sample windows (offsets -2..2,
replicate borders separately), then |k-j|, then k. Emit 4+k-j. When A
instead emit 15 if matching k back to the current row by the same rule
does not return j.""",
    motion,
    motion_cv,
)


def gradients(x, mode):
    if not x:
        return []
    h, w = len(x), len(x[0])

    def at(i, j):
        return x[min(h - 1, max(i, 0))][min(w - 1, max(j, 0))]

    out = []
    for i in range(h):
        line = []
        for j in range(w):
            dx = dy = 0
            for k, t in enumerate((1, 2, 1), -1):
                dx += t * (at(i + k, j + 1) - at(i + k, j - 1))
                dy += t * (at(i + 1, j + k) - at(i - 1, j + k))
            line.append(min(15, (abs(dx) + abs(dy) + 2) // 4) if mode else (dx + 2 * dy) % 16)
        out.append(line)
    return out


def gradients_cv(x, mode):
    if not x:
        return []
    import numpy as np
    import cv2

    def sobel(a, b):
        return cv2.Sobel(
            np.array(x, np.uint8), cv2.CV_16S, a, b, ksize=3, borderType=cv2.BORDER_REPLICATE
        )

    dx, dy = sobel(1, 0), sobel(0, 1)
    if mode:
        return np.minimum(15, (np.abs(dx) + np.abs(dy) + 2) // 4).tolist()
    return ((dx + 2 * dy) % 16).tolist()


GRAD = Stage(
    "signed gradient projection",
    """
Compute 3x3 Sobel derivatives with replicated borders. dx is right
minus left with row weights [1,2,1], dy bottom minus top with the same
column weights. Use signed, unscaled derivatives. Output (dx+2*dy) mod 16,
or when A output min(15,(abs(dx)+abs(dy)+2)//4).""",
    gradients,
    gradients_cv,
)


def routes(x, mode):
    if not x:
        return []
    import heapq

    h, w = len(x), len(x[0])
    best = [[15] * w for _ in x]
    q = []
    for i in range(h):
        for j in range(w):
            if x[i][j] == 0:
                best[i][j] = 0
                heapq.heappush(q, (0, i, j))
    while q:
        d, i, j = heapq.heappop(q)
        if d != best[i][j]:
            continue
        for a in range(max(i - 1, 0), min(h, i + 2)):
            for b in range(max(j - 1, 0), min(w, j + 2)):
                if not mode and a != i and b != j:
                    continue
                v = d + 1 + abs(x[a][b] - x[i][j])
                if v < best[a][b]:
                    best[a][b] = v
                    heapq.heappush(q, (v, a, b))
    return best


def routes_sweep(x, mode):
    if not x:
        return []
    h, w = len(x), len(x[0])
    dest = [[15 if v else 0 for v in row] for row in x]
    for _ in range(14):
        old = [row.copy() for row in dest]
        for i in range(h):
            for j in range(w):
                neighbors = [(i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)]
                if mode:
                    neighbors.extend((i + a, j + b) for a in (-1, 1) for b in (-1, 1))
                for u, v in neighbors:
                    if 0 <= u < h and 0 <= v < w:
                        dest[i][j] = min(dest[i][j], old[u][v] + 1 + abs(x[i][j] - x[u][v]))
        if old == dest:
            break
    return dest


GEODESIC = Stage(
    "geodesic propagation",
    """
From all zero-valued pixels simultaneously propagate minimum distances
on the four-neighbor grid. An edge costs 1 + absolute intensity difference.
If B additionally allow diagonal neighbors with the same cost rule.
Saturate distances to 15 and use 15 when no seed exists.""",
    routes,
    routes_sweep,
)


def carve(x, mode):
    if not x:
        return []
    old = {(-1, 0): (0, ())}
    for i, row in enumerate(x):
        new = {}
        for (prev, d), (cost, path) in old.items():
            for j, v in enumerate(row):
                if i and abs(j - prev) > 1:
                    continue
                move = j - prev if i else 0
                candidate = (cost + v + (6 if mode and i >= 2 and move != d else 0), path + (j,))
                if (j, move) not in new or candidate < new[j, move]:
                    new[j, move] = candidate
        old = new
    path = min(old.values())[1]
    return [[15 if j == k else val for j, val in enumerate(row)] for row, k in zip(x, path)]


def carve_back(x, mode):
    if not x:
        return []
    from functools import lru_cache

    @lru_cache(None)
    def go(i, last, before):
        if i == len(x):
            return 0, []
        opts = []
        for j, v in enumerate(x[i]):
            if i > 0 and abs(j - last) > 1:
                continue
            s, tail = go(i + 1, j, last)
            bend = i > 1 and j + before != 2 * last
            opts.append((v + s + 6 * (mode and bend), [j] + tail))
        return min(opts)

    out = [row.copy() for row in x]
    for r, k in enumerate(go(0, 0, 0)[1]):
        out[r][k] = 15
    return out


SEAM = Stage(
    "curvature-aware seam tracing",
    """
Choose one column per row, moving by at most one column each step.
Minimize the sum of visited values. B adds 6 for every change in signed
horizontal step starting at the third row. Break ties by lexicographically
smallest sequence of columns. Return the input with the seam set to 15.""",
    carve,
    carve_back,
)


def persistence(x, mode):
    if not x:
        return []
    w = len(x[0])
    prev = []
    result = []
    for row in x:
        spans = []
        j = 0
        while j < w:
            if row[j] < 5:
                j += 1
                continue
            a = j
            while j < w and row[j] >= 5:
                j += 1
            spans.append((a, j))
        dest = [0] * w
        new = []
        for a, b in spans:
            left = max(0, a - int(mode))
            right = min(w, b + int(mode))
            age = 1 + max((v for i, j, v in prev if i < right and left < j), default=0)
            new.append((a, b, age))
            dest[a:b] = [min(15, age)] * (b - a)
        result.append(dest)
        prev = new
    return result


def persistence_scan(x, mode):
    if not x:
        return []
    prev = [0] * len(x[0])
    out = []
    for row in x:
        line = [0] * len(row)
        start = 0
        for j, v in enumerate(row + [0]):
            if v >= 5:
                continue
            if j > start:
                score = max(prev[max(0, start - mode) : j + mode])
                for k in range(start, j):
                    line[k] = min(15, score + 1)
            start = j + 1
        out.append(line)
        prev = line
    return out


PERSIST = Stage(
    "run-length track association",
    """
Rows are successive scanlines. A run is a maximal contiguous interval
of values >=5. Age is one plus the largest age among runs on the previous
row sharing at least one column, using zero if none. B permits matches
within one column as well. Splits and merges are allowed. Emit age capped
at 15 for each run pixel, 0 for background.""",
    persistence,
    persistence_scan,
)


def holes(x, mode):
    if not x:
        return []
    h, w = len(x), len(x[0])
    out = [row.copy() for row in x]
    seen = set()
    for i in range(h):
        for j in range(w):
            if (i, j) in seen or x[i][j] >= 8:
                continue
            seen.add((i, j))
            region = [(i, j)]
            edge = False
            rim = set()
            for a, b in region:
                for r, c in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                    if not (0 <= r < h and 0 <= c < w):
                        edge = True
                    elif x[r][c] >= 8:
                        rim.add((r, c))
                    elif (r, c) not in seen:
                        seen.add((r, c))
                        region.append((r, c))
            if (mode or not edge) and rim:
                v = sum(x[u][v] for u, v in rim) // len(rim)
                for r, c in region:
                    out[r][c] = v
    return out


def holes_cv(x, mode):
    if not x:
        return []
    import cv2
    import numpy as np

    grid = np.array(x, np.uint8)
    count, labels, _, _ = cv2.connectedComponentsWithStatsWithAlgorithm(
        (grid < 8).astype(np.uint8), 4, cv2.CV_32S, cv2.CCL_WU
    )
    out = grid.copy()
    cross = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
    for k in range(1, count):
        mask = labels == k
        if not mode and (mask[[0, -1]].any() or mask[:, [0, -1]].any()):
            continue
        neighbors = cv2.dilate(mask.astype(np.uint8), cross).astype(bool) & ~mask
        if neighbors.any():
            out[mask] = int(grid[neighbors].sum()) // int(neighbors.sum())
    return out.tolist()


HOLES = Stage(
    "component boundary inpainting",
    """
Find four-connected components of cells <8. Unless B, leave components
touching any image edge unchanged. For each eligible component collect
distinct in-bounds four-neighbor pixels outside it. If nonempty replace
the whole component by their floor mean. Use original inputs throughout.
Leave all other pixels unchanged.""",
    holes,
    holes_cv,
)


PROJECTS = [
    ("Seeded silhouette repair", FLOOD, HOLES, 1),
    ("Component lifetime mosaic", FLOOD, PERSIST, 0),
    ("Contrast-aware cut line", CONTRAST, SEAM, 2),
    ("Clipped feature persistence", CONTRAST, PERSIST, 3),
    ("Motion discontinuity field", MOTION, GEODESIC, 0),
    ("Scanline registration seam", MOTION, SEAM, 1),
    ("Gradient void reconstruction", GRAD, HOLES, 2),
    ("Edge-aware propagation", GRAD, GEODESIC, 3),
]
