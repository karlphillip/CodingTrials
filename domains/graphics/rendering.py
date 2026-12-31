"""Fixed-point software rendering pipelines with deterministic tie handling."""

from controller.pipelines import grid_stage


def texture(x, mode):
    h, w = len(x), len(x[0])

    def at(y, n):
        if not mode:
            return y % n
        t = y % (2 * n)
        return min(t, 2 * n - 1 - t)

    def sample(i, j):
        a, b = divmod(5 * i - j - 3, 4)
        c, d = divmod(3 * j + i - 5, 4)
        total = sum(
            x[at(a + r, h)][at(c + s, w)] * u * v
            for r, u in enumerate([4 - b, b])
            for s, v in enumerate([4 - d, d])
        )
        return (total + 8) // 16

    return [[sample(i, j) for j in range(w)] for i in range(h)]


TEX = grid_stage(
    "bilinear atlas sampling",
    """
Sample the input texture at row (5*i-j-3)/4 and column (3*j+i-5)/4
for output (i,j), where integer positions are texel centers. Use bilinear
interpolation with no intermediate rounding. Round final halves up.
Wrap integer taps modulo size on each axis. A selects mirrored repeat
instead, mapping t = index mod (2*size) to min(t,2*size-1-t).""",
    texture,
    """
auto idx = [&](int a, int n) {
    int d = mode ? 2 * n : n;
    a = (a % d + d) % d;
    return mode ? min(a, d - 1 - a) : a;
};
for (int i = 0; i < h; i++)
    for (int j = 0; j < w; j++) {
        int u = 5 * i - j - 3, v = 3 * j + i - 5;
        int a = floor(u / 4.), b = floor(v / 4.), s = 0;
        for (int y = a; y <= a + 1; y++)
            for (int z = b; z <= b + 1; z++)
                s += x[idx(y, h)][idx(z, w)] * (4 - abs(4 * y - u)) * (4 - abs(4 * z - v));
        out[i][j] = (s + 8) / 16;
    }
""",
    """
auto tap = [&](int k, int n) {
    while (k < 0 || k >= n) {
        if (!mode)
            k += k < 0 ? n : -n;
        else
            k = k < 0 ? -k - 1 : 2 * n - k - 1;
    }
    return k;
};
for (int i = 0; i < h; i++)
    for (int j = 0; j < w; j++) {
        int y = 5 * i - j - 3, z = 3 * j + i - 5, fy = (y % 4 + 4) % 4, fx = (z % 4 + 4) % 4;
        int a = (y - fy) / 4, b = (z - fx) / 4;
        auto line = [&](int k) {
            auto &row = x[tap(k, h)];
            return row[tap(b, w)] * (4 - fx) + row[tap(b + 1, w)] * fx;
        };
        out[i][j] = ((4 - fy) * line(a) + fy * line(a + 1) + 8) / 16;
    }
""",
)


def layers(x, mode):
    result = []
    for row in x:
        dest = []
        for j in range(len(row)):
            indices = [k for k, v in enumerate(row) if abs(k - j) <= v % 4]
            val = 0
            for k in sorted(indices, key=lambda k: (row[k] // 4, k), reverse=not mode):
                alpha = 1 + row[k] % 4
                val = (val * (4 - alpha) + row[k] * alpha + 2) // 4
            dest.append(val)
        result.append(dest)
    return result


OVER = grid_stage(
    "depth-sorted splat compositing",
    """
Independently per row, sample v at column k covers every in-bounds
column within distance v%4 inclusive. At each covered pixel composite
all splats onto black in descending lexicographic (v//4,k) order, or
ascending order when A. Each step sets intensity to
floor((old*(4-a)+v*a+2)/4), a=1+v%4. Rounding occurs after EACH splat.""",
    layers,
    """
for (int i = 0; i < h; i++) {
    Vec ids(w);
    iota(ids.begin(), ids.end(), 0);
    sort(ids.begin(), ids.end(),
         [&](int a, int b) { return pair{x[i][a] / 4, a} < pair{x[i][b] / 4, b}; });
    if (!mode)
        reverse(ids.begin(), ids.end());
    out[i].assign(w, 0);
    for (int k : ids) {
        int v = x[i][k], a = 1 + v % 4;
        for (int j = max(0, k - a + 1); j < min(w, k + a); ++j)
            out[i][j] = (out[i][j] * (4 - a) + v * a + 2) / 4;
    }
}
""",
    """
for (int i = 0; i < h; i++)
    for (int j = 0; j < w; j++) {
        int s = 0;
        for (int z = 0; z < 4; z++)
            for (int p = 0; p < w; p++) {
                int k = mode ? p : w - p - 1, v = x[i][k];
                if (v / 4 != (mode ? z : 3 - z) || abs(k - j) > v % 4)
                    continue;
                s += (int)floor(((v - s) * (1 + v % 4) + 2) / 4.);
            }
        out[i][j] = s;
    }
""",
)


def coverage(x, mode):
    h, w = len(x), len(x[0])
    out = []
    for i in range(h):
        line = []
        for j in range(w):
            count = 0
            for dy in (1, 3):
                for dx in (1, 3):
                    a, b = 4 * j + dx, 4 * i + dy
                    hits = sum(
                        4 * r < b < 4 * r + 8
                        and a > 4 * c
                        and (a - 4 * c) * 8 + (b - 4 * r) * (1 + v) < 8 * (1 + v)
                        for r in range(max(0, i - 1), i + 1)
                        for c, v in enumerate(x[r])
                    )
                    count += hits % 2 if mode else hits > 0
            line.append((15 * count + 2) // 4)
        out.append(line)
    return out


MASK = grid_stage(
    "multisample stencil rasterization",
    """
In quarter-pixel units emit a right triangle per input (r,c) of value v.
Vertices are (4c,4r), (4c+1+v,4r), (4c,4r+8). Sample pixel (i,j) at
(4j+dx,4i+dy) for dx,dy independently in {1,3}. Count only strict interior
hits, excluding all edges. A sample is lit by at least one triangle,
or by an odd number when A. With k lit samples output (15*k+2)//4.""",
    coverage,
    """
Grid hits(2 * h, Vec(2 * w));
for (int i = 0; i < h; i++)
    for (int j = 0; j < w; j++) {
        int base = x[i][j] + 1;
        for (int r = i * 2; r < min(2 * h, i * 2 + 4); r++)
            for (int c = j * 2; c < min(2 * w, j * 2 + 8); c++)
                if ((2 * c + 1 - j * 4) * 8 + (2 * r + 1 - i * 4) * base < base * 8)
                    ++hits[r][c];
    }
for (int i = 0; i < h; i++)
    for (int j = 0; j < w; j++) {
        int k = 0;
        for (int a : {0, 1})
            for (int b : {0, 1}) {
                int v = hits[2 * i + a][2 * j + b];
                k += mode ? v % 2 : v != 0;
            }
        out[i][j] = (15 * k + 2) / 4;
    }
""",
    """
for (int i = 0; i < h; i++)
    for (int j = 0; j < w; j++) {
        int lit = 0;
        for (int dy : {1, 3})
            for (int dx : {1, 3}) {
                int n = 0;
                for (int r = max(0, i - 1); r <= i; r++)
                    for (int c = 0; c <= j; c++)
                        if ((x[r][c] + 1) * (8 - 4 * (i - r) - dy) > 8 * (4 * (j - c) + dx))
                            n++;
                lit += mode ? (n & 1) : (n > 0);
            }
        out[i][j] = array{0, 4, 8, 11, 15}[lit];
    }
""",
)


def horizon(x, mode):
    h, w = len(x), len(x[0])
    dest = []
    for i in range(h):
        row = []
        for j in range(w):
            occ = 0
            for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                maximum = 0
                for d in range(1, 5):
                    a, b = i + d * dy, j + d * dx
                    if 0 <= a < h and 0 <= b < w:
                        maximum = max(maximum, (x[a][b] - x[i][j] + d - 1) // d)
                occ += min(4, maximum)
            row.append(min(15, occ) if mode else max(0, 15 - occ))
        dest.append(row)
    return dest


AO = grid_stage(
    "horizon occlusion",
    """
For each height v scan up to four cells along each cardinal direction,
stopping at the border. The horizon in a direction is the maximum of
ceil((other-v)/distance) and 0 across those cells, capped at 4. Sum
the four horizons and clamp to 15. Output 15 minus the sum, or the
clamped sum itself if A (occlusion channel).""",
    horizon,
    """
for (int i = 0; i < h; i++)
    for (int j = 0; j < w; j++) {
        int total = 0;
        for (auto [a, b] : {pair{1, 0}, pair{-1, 0}, pair{0, 1}, pair{0, -1}}) {
            int m = 0;
            for (int d = 1; d <= 4; d++) {
                int y = i + d * a, z = j + d * b;
                if (y < 0 || y >= h || z < 0 || z >= w)
                    break;
                m = max(m, (x[y][z] - x[i][j] + d - 1) / d);
            }
            total += min(4, m);
        }
        out[i][j] = mode ? min(total, 15) : max(0, 15 - total);
    }
""",
    """
for (int i = 0; i < h; i++)
    for (int j = 0; j < w; j++) {
        array<int, 4> levels{};
        for (int a = 0; a < h; a++)
            for (int b = 0; b < w; b++) {
                if ((a == i) == (b == j))
                    continue;
                int d = abs(a - i) + abs(b - j);
                if (d > 4)
                    continue;
                int v = a < i ? 0 : a > i ? 1 : b < j ? 2 : 3;
                for (int k = 1; k <= 4; k++)
                    if (x[a][b] > x[i][j] + d * (k - 1))
                        levels[v] = max(levels[v], k);
            }
        int z = min(15, accumulate(levels.begin(), levels.end(), 0));
        out[i][j] = mode ? z : 15 - z;
    }
""",
)


def history(x, mode):
    out = []
    w = len(x[0])
    for i, row in enumerate(x):
        dest = []
        for j, v in enumerate(row):
            a, r = divmod(4 * j + v % 7 - 3, 4)
            if not i or (mode and i % 3 == 0) or a < 0 or a + (r > 0) >= w:
                dest.append(v)
            else:
                last = out[-1]
                hist = (last[a] * (4 - r) + last[min(w - 1, a + 1)] * r + 2) // 4
                taps = row[max(j - 1, 0) : j + 2]
                dest.append((v + 3 * min(max(hist, min(taps)), max(taps)) + 2) // 4)
        out.append(dest)
    return out


TAA = grid_stage(
    "temporal feedback with scene cuts",
    """
Treat rows as successive scanline frames. The first is unchanged. B is a
Boolean scene-cut schedule. When enabled, rows 3,6,9,... discard ALL
history and output their input unchanged. Otherwise for pixel j of value v
linearly sample the previous OUTPUT row at j+((v%7)-3)/4. If outside
[0,W-1] keep v. Round sampled history half up then clamp to the min/max
of current INPUT values at j and existing immediate neighbors. Emit
(v+3*clamped+2)//4. The next frame always uses this row's output.""",
    history,
    """
for (int i = 1; i < h; i++) {
    if (mode && i % 3 == 0)
        continue;
    for (int j = 0; j < w; j++) {
        int v = x[i][j], u = j * 4 + v % 7 - 3;
        if (u < 0 || u > 4 * (w - 1))
            continue;
        int a = u / 4, t = u % 4;
        int s = ((4 - t) * out[i - 1][a] + t * out[i - 1][min(w - 1, a + 1)] + 2) / 4;
        auto [lo, hi] =
            minmax_element(x[i].begin() + max(0, j - 1), x[i].begin() + min(w, j + 2));
        out[i][j] = (v + 3 * clamp(s, *lo, *hi) + 2) / 4;
    }
}
""",
    """
Vec prior;
for (int y = 0; y < h; y++) {
    if (y && !(mode && y % 3 == 0))
        for (int j = 0; j < w; j++) {
            int v = x[y][j];
            double p = j + (v % 7 - 3) * 0.25;
            if (p < 0 || p > w - 1)
                continue;
            int left = floor(p), right = ceil(p);
            int hist = lround(prior[left] + (p - left) * (prior[right] - prior[left]));
            int a = x[y][max(0, j - 1)], b = x[y][min(w - 1, j + 1)];
            out[y][j] = lround(0.25 * v + 0.75 * clamp(hist, min({v, a, b}), max({v, a, b})));
        }
    prior = out[y];
}
""",
)


def distance(x, mode):
    h, w = len(x), len(x[0])

    def at(i, j):
        d = min(
            (
                abs(i - u) + abs(j - v)
                for u in range(h)
                for v in range(w)
                if (x[i][j] >= 8) != (x[u][v] >= 8)
            ),
            default=8,
        )
        return min(15, 8 + d) if (x[i][j] >= 8) ^ mode else max(0, 8 - d)

    return [[at(i, j) for j in range(w)] for i in range(h)]


DIST = grid_stage(
    "signed mask distance",
    """
Threshold at >=8 for inside. Compute Manhattan distance d to the nearest
opposite-class pixel, 8 if none. Use 8+d inside, 8-d outside. B reverses
the sign of the distance BEFORE adding 8. Saturate to [0,15].""",
    distance,
    """
for (int t = 0; t < 2; t++) {
    queue<pair<int, int>> q;
    Grid d(h, Vec(w, 8));
    for (int i = 0; i < h; i++)
        for (int j = 0; j < w; j++)
            if ((x[i][j] >= 8) == t) {
                q.emplace(i, j);
                d[i][j] = 0;
            }
    while (!q.empty()) {
        auto [i, j] = q.front();
        q.pop();
        for (auto [a, b] : {pair{i + 1, j}, pair{i - 1, j}, pair{i, j + 1}, pair{i, j - 1}})
            if (a >= 0 && a < h && b >= 0 && b < w && d[a][b] > d[i][j] + 1) {
                d[a][b] = d[i][j] + 1;
                q.emplace(a, b);
            }
    }
    for (int i = 0; i < h; i++)
        for (int j = 0; j < w; j++)
            if ((x[i][j] >= 8) != t)
                out[i][j] = min(15, 8 + (mode == t ? 1 : -1) * d[i][j]);
}
""",
    """
for (int i = 0; i < h; i++)
    for (int j = 0; j < w; j++) {
        bool inside = x[i][j] >= 8;
        int d = 8;
        for (int a = 0; a < h; a++)
            for (int b = 0; b < w; b++)
                if ((x[a][b] >= 8) != inside)
                    d = min(d, abs(a - i) + abs(b - j));
        out[i][j] = clamp(8 + (inside != mode ? d : -d), 0, 15);
    }
""",
)


def bloom(x, mode):
    y = [[max(0, v - 7) for v in row] for row in x]
    for _ in range(2 if mode else 1):
        for _ in range(2):
            y = [
                [(a + 2 * b + c + 2) // 4 for a, b, c in zip((r[0],) + r, r, r[1:] + (r[-1],))]
                for r in map(tuple, y)
            ]
            y = list(zip(*y))
    return [[min(15, a + b) for a, b in zip(u, v)] for u, v in zip(x, y)]


GLOW = grid_stage(
    "separable HDR bloom",
    """
Extract max(0,v-7), then blur horizontally and then vertically using
(left+2*center+right+2)//4 in each pass with replicated border. Each
pass reads the prior result. B adds a second horizontal/vertical pair.
Add the blurred plane to the original input with saturation at 15.""",
    bloom,
    """
Grid glow = x;
for (auto &r : glow)
    for (auto &v : r)
        v = max(0, v - 7);
for (int pass = 0; pass < (mode ? 4 : 2); ++pass) {
    Grid prev = glow;
    for (int i = 0; i < h; i++)
        for (int j = 0; j < w; j++) {
            int a = pass % 2, b = 1 - a;
            glow[i][j] = (prev[max(0, i - a)][max(0, j - b)] + 2 * prev[i][j] +
                          prev[min(h - 1, i + a)][min(w - 1, j + b)] + 2) /
                         4;
        }
}
for (int i = 0; i < h; i++)
    for (int j = 0; j < w; j++)
        out[i][j] = min(15, x[i][j] + glow[i][j]);
""",
    """
Grid a = x;
for (auto &r : a)
    for (int &v : r)
        v = v > 7 ? v - 7 : 0;
for (int z = 2 + 2 * mode; z > 0; --z) {
    Grid next(w, Vec(h));
    for (int i = 0; i < h; i++)
        for (int j = 0; j < w; j++) {
            int v = a[i][j] * 2 + (j ? a[i][j - 1] : a[i][j]) +
                    (j == w - 1 ? a[i][j] : a[i][j + 1]);
            next[j][i] = (v + 2) >> 2;
        }
    a.swap(next);
    swap(w, h);
}
for (int i = 0; i < h; i++)
    for (int j = 0; j < w; j++)
        out[i][j] = min(15, out[i][j] + a[i][j]);
""",
)


def resolve(x, mode):
    dest = []
    for i, row in enumerate(x):
        line = []
        for j, v in enumerate(row):
            values = sorted(
                x[a][b]
                for a in range(max(i - 1, 0), min(i + 2, len(x)))
                for b in range(max(j - 1, 0), min(j + 2, len(row)))
                if abs(x[a][b] - v) <= (15 if mode else 4)
            )
            line.append(values[(len(values) - 1) // 2])
        dest.append(line)
    return dest


DENOISE = grid_stage(
    "edge-aware reconstruction",
    """
For each center gather in-bounds cells of its 3 by 3 neighborhood,
including itself. Reject taps differing from the center by more than
4 unless B enables unrestricted filtering. Emit lower median of the
remaining multiset. Use the same input for every center.""",
    resolve,
    """
for (int i = 0; i < h; i++)
    for (int j = 0; j < w; j++) {
        Vec a;
        for (int u = max(0, i - 1); u <= min(h - 1, i + 1); u++)
            for (int v = max(j - 1, 0); v < min(w, j + 2); v++)
                if (mode || abs(x[u][v] - x[i][j]) <= 4)
                    a.push_back(x[u][v]);
        sort(a.begin(), a.end());
        out[i][j] = a[(a.size() - 1) / 2];
    }
""",
    """
for (int i = 0; i < h; i++)
    for (int j = 0; j < w; j++) {
        int count[16] = {}, n = 0;
        for (int u = 0; u < h; u++)
            for (int v = 0; v < w; v++)
                if (abs(u - i) <= 1 && abs(v - j) <= 1) {
                    int k = x[u][v];
                    if (mode || abs(k - x[i][j]) <= 4) {
                        count[k]++;
                        n++;
                    }
                }
        for (int p = 0; p < 16; p++)
            if ((n -= 2 * count[p]) <= 0) {
                out[i][j] = p;
                break;
            }
    }
""",
)

PROJECTS = [
    ("Temporal atlas streaming", TEX, TAA, 1),
    ("Filtered texture residency", TEX, DENOISE, 2),
    ("Transparent layer history", OVER, TAA, 3),
    ("Emissive sprite compression", OVER, GLOW, 0),
    ("Vector glyph atlas", MASK, DIST, 2),
    ("Stencil highlight transport", MASK, GLOW, 1),
    ("Horizon shadow boundaries", AO, DIST, 0),
    ("Adaptive occlusion seams", AO, DENOISE, 3),
]
