"""Concurrent telemetry ingestion followed by scheduling or allocation."""

from controller.pipelines import grid_stage


def clock(x, mode):
    frames = [-1] * 4
    use = [0] * 4
    hand = 0
    out = []
    for row in x:
        dest = []
        for v in row:
            key = v % 8
            hit = key in frames
            if hit:
                p = frames.index(key)
            else:
                while use[hand]:
                    use[hand] -= 1
                    hand = (hand + 1) % 4
                p = hand
                frames[p] = key
                hand = (hand + 1) % 4
            use[p] = 2 if mode and v >= 8 else 1
            dest.append(p + 4 * hit + 8 * (use[p] == 2))
        out.append(dest)
    return out


CLOCK = grid_stage(
    "clock cache with hot references",
    """
One request per cell in row-major order. Four initially empty frames
numbered 0..3, hand starts at 0. Request v names page v%8. On hit keep
the hand. On miss, while the hand's counter is positive decrement it and
advance modulo 4. Install here and advance once. Counters start at zero.
After either outcome set the accessed counter to 2 for a hot request
(A and v>=8), otherwise 1. Emit frame index + 4 for a hit + 8 for hot
(add the two bonuses independently). Keep state across rows.""",
    clock,
    """
array<int, 4> tag{-1, -1, -1, -1}, ref{};
int p = 0;
for (auto &row : out)
    for (int &v : row) {
        int k = find(tag.begin(), tag.end(), v % 8) - tag.begin();
        bool hit = k != 4, hot = mode && v >= 8;
        if (!hit) {
            while (ref[p]) {
                --ref[p];
                p = (p + 1) % 4;
            }
            k = p;
            tag[k] = v % 8;
            p = (p + 1) % 4;
        }
        ref[k] = hot ? 2 : 1;
        v = k + 4 * hit + 8 * hot;
    }
""",
    """
deque<int> q{0, 1, 2, 3};
map<int, int> location;
int life[4] = {};
for (int i = 0; i < h; i++)
    for (int j = 0; j < w; j++) {
        int v = x[i][j], key = v & 7;
        bool found = location.contains(key);
        if (!found) {
            while (true) {
                int f = q.front();
                q.pop_front();
                q.push_back(f);
                if (life[f]) {
                    --life[f];
                    continue;
                }
                erase_if(location, [&](auto &e) { return e.second == f; });
                location[key] = f;
                break;
            }
        }
        int id = location[key];
        life[id] = 1 + (mode && (v & 8));
        out[i][j] = id + (found ? 4 : 0) + 8 * (life[id] - 1);
    }
""",
)


def lanes(x, mode):
    end = [0] * 4
    result = []
    t = 0
    for row in x:
        dest = []
        for v in row:
            candidates = range(4) if not mode else (v % 4, (v + 1) % 4)
            k = min(candidates, key=lambda k: (max(t, end[k]), (k - v) % 4))
            start = max(t, end[k])
            dest.append(k + 4 * min(3, start - t))
            end[k] = start + 1 + v // 4
            t += v % 2
        result.append(dest)
    return result


LANES = grid_stage(
    "affinity-aware event scheduling",
    """
Four FIFO lanes 0..3 finish at time zero. Scan row-major with arrival
time t initially 0. For job v choose a lane minimizing start=max(t,finish),
then smallest cyclic offset (lane-v) mod 4. A restricts candidates to
offsets 0 and 1, otherwise all lanes qualify. Set the winner's finish to
start+1+floor(v/4). Emit lane + 4*min(3,start-t), then advance t by v%2.
Lanes and t persist across rows.""",
    lanes,
    """
int t = 0;
Vec ends(4);
for (auto &row : out)
    for (int &v : row) {
        pair<int, int> best{100000, 0};
        for (int s = 0; s < (mode ? 2 : 4); s++)
            best = min(best, pair{max(t, ends[(v + s) % 4]), s});
        auto [start, d] = best;
        int lane = (v + d) % 4;
        ends[lane] = start + 1 + v / 4;
        int next = t + v % 2;
        v = lane + 4 * min(3, start - t);
        t = next;
    }
""",
    """
int backlog[4] = {};
for (int i = 0; i < h; i++)
    for (int j = 0; j < w; j++) {
        int v = x[i][j], a = v % 4;
        for (int l = 0; l < 4; l++) {
            int d = (l + 4 - v % 4) % 4;
            if (mode && d >= 2)
                continue;
            if (make_pair(backlog[l], d) < make_pair(backlog[a], (a + 4 - v % 4) % 4))
                a = l;
        }
        out[i][j] = a + 4 * min(3, backlog[a]);
        backlog[a] += 1 + v / 4;
        for (int &b : backlog)
            b = max(0, b - v % 2);
    }
""",
)


def arena(x, mode):
    occupied = [0] * 12
    t = 0
    result = []
    for row in x:
        dest = []
        for v in row:
            size = 1 + v % 4
            choices = [
                i
                for i in range(13 - size)
                if (not mode or i % size == 0) and max(occupied[i : i + size]) <= t
            ]
            if choices:
                p = choices[0]
                occupied[p : p + size] = [t + 2 + v // 4] * size
                dest.append(p)
            else:
                dest.append(15)
            t += 1
        result.append(dest)
    return result


ARENA = grid_stage(
    "aligned lifetime allocation",
    """
A 12-slot arena numbered 0..11 starts free. At each row-major index t
expire allocations whose end is <=t. Allocate 1+v%4 consecutive slots
at the lowest free start, requiring start divisible by length if A. End
time is t+2+floor(v/4), exclusive. Emit start or 15 on failure. No wrap,
no relocation. Time advances on failure too.""",
    arena,
    """
int used[12] = {}, t = 0;
for (auto &line : out)
    for (auto &v : line) {
        int n = v % 4 + 1, deadline = t + 2 + v / 4;
        v = 15;
        for (int k = 0; k + n <= 12; k += mode ? n : 1) {
            if (*max_element(used + k, used + k + n) > t)
                continue;
            fill(used + k, used + k + n, deadline);
            v = k;
            break;
        }
        ++t;
    }
""",
    """
deque<pair<int, unsigned>> live;
for (int t = 0; t < h * w; t++) {
    int v = x[t / w][t % w], len = (v & 3) + 1;
    unsigned busy = 0;
    for (auto [until, bits] : live)
        if (until > t)
            busy |= bits;
    int pos = 15;
    for (int k = 12 - len; k >= 0; k--)
        if ((!mode || k % len == 0) && !(busy & (((1u << len) - 1) << k)))
            pos = k;
    if (pos != 15)
        live.emplace_back(t + 2 + (v >> 2), ((1u << len) - 1) << pos);
    out[t / w][t % w] = pos;
}
""",
)


def dependency(x, mode):
    w = len(x[0])
    adj = [set() for _ in range(w)]
    out = []
    for row in x:
        for i, v in enumerate(row):
            dest = (i + 1 + v % 8) % w
            if v < 8:
                adj[i].add(dest)
            else:
                adj[i].discard(dest)
        result = []
        for i in range(w):
            seen = set()
            stack = list(adj[i])
            while stack:
                u = stack.pop()
                if u not in seen:
                    seen.add(u)
                    stack.extend(adj[u])
            result.append(15 if mode and i in seen else len(seen))
        out.append(result)
    return out


GRAPH = grid_stage(
    "mutable wait-for graph",
    """
Maintain a directed graph on W columns, initially no edges. Per row,
column j with value v names edge j -> (j+1+v%8)%W. Insert if v<8,
otherwise erase if present. Apply the whole row before emitting for each
source the number of vertices reachable by positive-length paths. Include
itself only on a cycle. When A, replace the count by 15 on such cycles.
Edges persist until erased.""",
    dependency,
    """
Vec adj(w);
for (int i = 0; i < h; i++) {
    for (int j = 0; j < w; j++) {
        int v = x[i][j], bit = 1 << ((j + 1 + v % 8) % w);
        if (v < 8)
            adj[j] |= bit;
        else
            adj[j] &= ~bit;
    }
    Vec reach = adj;
    for (int k = 0; k < w; k++)
        for (int j = 0; j < w; j++)
            if (reach[j] & (1 << k))
                reach[j] |= reach[k];
    for (int j = 0; j < w; j++)
        out[i][j] = mode && (reach[j] & (1 << j)) ? 15 : popcount(unsigned(reach[j]));
}
""",
    """
vector<set<int>> adj(w);
for (auto &line : out) {
    for (int j = 0; j < w; j++) {
        int v = line[j], d = (j + v % 8 + 1) % w;
        if (v < 8)
            adj[j].insert(d);
        else
            adj[j].erase(d);
    }
    for (int j = 0; j < w; j++) {
        Vec q(adj[j].begin(), adj[j].end());
        set<int> seen;
        while (!q.empty()) {
            int u = q.back();
            q.pop_back();
            if (seen.insert(u).second)
                q.insert(q.end(), adj[u].begin(), adj[u].end());
        }
        line[j] = mode && seen.contains(j) ? 15 : int(seen.size());
    }
}
""",
)


def assign(x, mode):
    from functools import lru_cache

    w = len(x[0])
    out = []
    for row in x:

        @lru_cache(None)
        def f(i, mask):
            if i == w:
                return 0, ()
            opts = []
            for j in range(w):
                if mask >> j & 1 or (mode and i == j):
                    continue
                v, p = f(i + 1, mask | 1 << j)
                opts.append((v + abs(row[i] - j) + ((i + j) % 3), (j,) + p))
            return min(opts, default=(10**6, ()))

        out.append(list(f(0, 0)[1]))
    return out


ASSIGN = grid_stage(
    "stable minimum-cost remapping",
    """
For each row choose a permutation p of columns 0..W-1 minimizing the sum
of abs(value[j]-p[j]) + (j+p[j])%3. If B disallow fixed points p[j]=j.
Emit the lexicographically smallest optimal permutation.""",
    assign,
    """
for (auto &row : out) {
    int full = (1 << w) - 1;
    Vec dp(full + 1, 100000);
    dp[full] = 0;
    auto fee = [&](int i, int j) { return abs(row[i] - j) + (i + j) % 3; };
    for (int mask = full - 1; mask >= 0; --mask) {
        int i = popcount(unsigned(mask));
        for (int j = 0; j < w; j++)
            if (!(mask >> j & 1) && (!mode || i != j))
                dp[mask] = min(dp[mask], fee(i, j) + dp[mask | 1 << j]);
    }
    int mask = 0;
    Vec answer;
    for (int i = 0; i < w; i++)
        for (int j = 0; j < w; j++) {
            if ((mask >> j & 1) || (mode && i == j))
                continue;
            if (dp[mask] == fee(i, j) + dp[mask | 1 << j]) {
                mask |= 1 << j;
                answer.push_back(j);
                break;
            }
        }
    row = answer;
}
""",
    """
for (auto &row : out) {
    using Item = pair<int, Vec>;
    map<int, Item> layer{{0, {0, {}}}};
    for (int i = 0; i < w; i++) {
        map<int, Item> next;
        for (auto &[mask, best] : layer)
            for (int j = 0; j < w; j++) {
                if (mask & (1 << j))
                    continue;
                if (mode && j == i)
                    continue;
                int k = mask | (1 << j);
                Item v = best;
                v.first += abs(j - row[i]) + (j + i) % 3;
                v.second.push_back(j);
                if (!next.contains(k) || v < next[k])
                    next[k] = v;
            }
        layer.swap(next);
    }
    row = layer.begin()->second.second;
}
""",
)


def isotonic(x, mode):
    out = []
    for row in x:
        dp = {0: (0, ())}
        for v in row:
            dp = {
                k: min((a + (v - k) ** 2, b + (k,)) for last, (a, b) in dp.items() if last <= k)
                for k in range(0, 16, 2 if mode else 1)
            }
        out.append(list(min(dp.values())[1]))
    return out


ORDER = grid_stage(
    "integer isotonic correction",
    """
Replace each row by a nondecreasing sequence of W integers in 0..15
minimizing the sum of squared changes. If B require all outputs even.
Break ties by the lexicographically smallest whole sequence.""",
    isotonic,
    """
for (auto &row : out) {
    Grid dp(w + 1, Vec(17));
    int step = mode ? 2 : 1;
    for (int i = w - 1; i >= 0; i--) {
        dp[i][16] = 100000;
        for (int k = 16 - step; k >= 0; k -= step)
            dp[i][k] = min(dp[i][k + step], dp[i + 1][k] + (row[i] - k) * (row[i] - k));
    }
    int k = 0;
    for (int i = 0; i < w; i++) {
        while (dp[i][k] != dp[i + 1][k] + (row[i] - k) * (row[i] - k))
            k += step;
        row[i] = k;
    }
}
""",
    """
for (auto &line : out) {
    vector<pair<int, Vec>> best(16);
    for (int v : line) {
        partial_sum(best.begin(), best.end(), best.begin(),
                    [](auto a, auto b) { return min(a, b); });
        for (int k = 0; k < 16; k++) {
            best[k].first += (k - v) * (k - v) + (mode && k % 2 ? 100000 : 0);
            best[k].second.push_back(k);
        }
    }
    line = min_element(best.begin(), best.end())->second;
}
""",
)


def throttled(x, mode):
    balance = 12
    out = []
    for row in x:
        balance = min(20, balance + 6)
        feasible = [
            (sum(row[j] for j in range(len(row)) if m >> j & 1), m)
            for m in range(1 << len(row))
            if not mode or not (m & (m << 1))
        ]
        score, mask = max((v, m) for v, m in feasible if v <= balance)
        balance -= score
        out.append([v if mask >> j & 1 else 0 for j, v in enumerate(row)])
    return out


LIMIT = grid_stage(
    "token-bucket admission",
    """
Balance starts at 12. Before each row add 6 capped at 20. Select a subset
of columns of maximum total value within the balance. B forbids adjacent
selections (no wrap). On ties maximize the numeric bitmask with column j
at bit j, including zero-value columns. Deduct the sum. Emit selected
values unchanged and zero elsewhere.""",
    throttled,
    """
int cash = 12;
for (auto &line : out) {
    cash = min(cash + 6, 20);
    pair<int, int> best{};
    for (int m = 0; m < (1 << w); m++) {
        if (mode && (m & (m << 1)))
            continue;
        int cost = 0;
        for (int i = 0; i < w; i++)
            if (m & (1 << i))
                cost += line[i];
        if (cost <= cash)
            best = max(best, pair{cost, m});
    }
    cash -= best.first;
    for (int i = 0; i < w; i++)
        if (!(best.second & (1 << i)))
            line[i] = 0;
}
""",
    """
int tokens = 12;
for (auto &line : out) {
    tokens = min(20, tokens + 6);
    map<pair<int, bool>, int> dp{{{0, false}, 0}};
    for (int j = 0; j < w; ++j) {
        map<pair<int, bool>, int> next;
        for (auto [k, m] : dp) {
            auto [v, prev] = k;
            int &skip = next[{v, false}];
            skip = max(skip, m);
            if ((!prev || !mode) && v + line[j] <= tokens) {
                int &use = next[{v + line[j], true}];
                use = max(use, m | (1 << j));
            }
        }
        dp.swap(next);
    }
    int cost = dp.rbegin()->first.first, mask = max(dp[{cost, false}], dp[{cost, true}]);
    tokens -= cost;
    for (int j = 0; j < w; ++j)
        if (!(mask >> j & 1))
            line[j] = 0;
}
""",
)


def bottleneck(x, mode):
    out = []
    for row in x:
        dist = [15] * len(row)
        start = -1 if mode else 0
        dist[start] = row[start]
        for _ in row:
            for i, v in enumerate(row):
                for j in ((i + 1) % len(row), (i + 1 + v) % len(row)):
                    if j <= i and not mode:
                        continue
                    dist[j] = min(dist[j], max(dist[i], row[j]))
        out.append(dist)
    return out


RISK = grid_stage(
    "minimum bottleneck routing",
    """
Interpret each row as a graph on columns. From j add edges to (j+1)%W
and (j+1+value[j])%W. If B is false discard all edges to columns <=j.
Emit for each vertex the minimum over paths from column 0 of the largest
value visited, counting both endpoints. With B true instead start at
the last column and keep all edges.""",
    bottleneck,
    """
for (int r = 0; r < h; ++r) {
    int start = mode ? w - 1 : 0;
    Vec best(w, 16);
    best[start] = x[r][start];
    priority_queue<pair<int, int>> q;
    q.push({-best[start], start});
    while (!q.empty()) {
        auto [neg, i] = q.top();
        q.pop();
        if (-neg != best[i])
            continue;
        for (int j : {(i + 1) % w, (i + x[r][i] + 1) % w}) {
            if (!mode && j <= i)
                continue;
            int v = max(best[i], x[r][j]);
            if (v < best[j]) {
                best[j] = v;
                q.push({-v, j});
            }
        }
    }
    out[r] = best;
}
""",
    """
for (int i = 0; i < h; i++) {
    Grid d(w, Vec(w, 16));
    for (int j = 0; j < w; j++) {
        d[j][j] = x[i][j];
        for (int k : {(j + 1) % w, (j + 1 + x[i][j]) % w})
            if (mode || k > j)
                d[j][k] = max(x[i][j], x[i][k]);
    }
    for (int k = 0; k < w; k++)
        for (int u = 0; u < w; u++)
            for (int v = 0; v < w; v++)
                d[u][v] = min(d[u][v], max(d[u][k], d[k][v]));
    out[i] = d[mode ? w - 1 : 0];
}
""",
)

PROJECTS = [
    ("Versioned page remapping", CLOCK, ASSIGN, 1),
    ("Cache bandwidth broker", CLOCK, LIMIT, 2),
    ("Affinity queue shaping", LANES, ORDER, 0),
    ("Failover lane planner", LANES, RISK, 3),
    ("Fragmentation-aware relocation", ARENA, ASSIGN, 3),
    ("Monotone address compaction", ARENA, ORDER, 1),
    ("Wait-chain load shedding", GRAPH, LIMIT, 0),
    ("Cycle-aware forwarding", GRAPH, RISK, 2),
]
