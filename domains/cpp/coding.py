"""Independent forward and backward solvers for the planning stage."""

from textwrap import indent

COMMON = """
using namespace std;
constexpr int mod = 1000000007;
struct Score {
    int cost = 1000000000, count = 0;
    void add(int v, long long n) {
        if (v < cost) {
            cost = v;
            count = 0;
        }
        if (v == cost)
            count = (count + n) % mod;
    }
    Vec result() const { return {cost, count}; }
};
"""


def pair(setup, a, b):
    return tuple(
        COMMON
        + "inline Vec FUNCTION(const Grid& x, bool mode){\n"
        + indent((setup + src).strip(), "    ")
        + "\n}"
        for src in (a, b)
    )


STREAM = pair(
    """
Vec a;
for (auto &r : x)
    a.insert(a.end(), r.begin(), r.end());
int n = a.size();
vector<Score> dp(n + 1);
""",
    """
dp[0] = {0, 1};
for (int i = 0; i < n; ++i) {
    for (int k = 1; k <= 8 && i + k <= n; ++k)
        dp[i + k].add(dp[i].cost + 3 + 4 * k, dp[i].count);
    for (int d = 1; d <= min(i, 16); ++d)
        for (int k = 1;
             k <= (mode ? 12 : min(12, d)) && i + k <= n && a[i + k - 1] == a[i + k - 1 - d];
             ++k)
            if (k >= 2)
                dp[i + k].add(dp[i].cost + 6 + bit_width(unsigned(d)), dp[i].count);
}
return dp.back().result();
""",
    """
dp[n] = {0, 1};
for (int i = n - 1; i >= 0; --i) {
    for (int k = 1; k <= min(12, n - i); ++k) {
        auto tail = dp[i + k];
        if (k <= 8)
            dp[i].add(tail.cost + 3 + 4 * k, tail.count);
        if (k >= 2)
            for (int d = mode ? 1 : k; d <= min(i, 16); ++d) {
                if (!equal(a.begin() + i, a.begin() + i + k, a.begin() + i - d))
                    continue;
                int bits = 0;
                for (int u = d; u; u /= 2)
                    ++bits;
                dp[i].add(tail.cost + 6 + bits, tail.count);
            }
    }
}
return dp.front().result();
""",
)

BANDS = pair(
    """
if (x.empty())
    return {0, 1};
int h = x.size(), w = x[0].size();
using Key = tuple<int, int, bool>;
map<Key, Score> dp;
""",
    """
function<Score(int, int, bool)> go = [&](int i, int last, bool locked) -> Score {
    if (i == h)
        return {0, 1};
    Key key{i, last, locked};
    if (dp.contains(key))
        return dp[key];
    Score best;
    for (int p = 0; p < 3; ++p) {
        bool change = last != -1 && p != last;
        if (change && locked)
            continue;
        int residual = 0;
        for (int u = i; u < min(h, i + 4); ++u) {
            for (int j = 0; j < w; ++j) {
                int pred = p == 1 && j ? x[u][j - 1] : p == 2 && u ? x[u - 1][j] : 0;
                residual = max(residual, x[u][j] ^ pred);
            }
            int fee = 5 + 3 * change + bit_width(unsigned(residual)) * w * (u - i + 1);
            if (mode && u + 1 == h)
                fee = (fee + 7) / 8 * 8;
            auto next = go(u + 1, p, change);
            best.add(fee + next.cost, next.count);
        }
    }
    return dp[key] = best;
};
return go(0, -1, false).result();
""",
    """
dp[{0, 3, false}] = {0, 1};
Score answer;
for (auto it = dp.begin(); it != dp.end(); ++it) {
    auto [i, prev, lock] = it->first;
    Score src = it->second;
    if (i == h) {
        answer.add(src.cost, src.count);
        continue;
    }
    for (int end = i + 1; end <= min(i + 4, h); ++end)
        for (int p = 0; p < 3; ++p) {
            bool changed = prev != 3 && p != prev;
            if (changed && lock)
                continue;
            int mask = 0;
            for (int r = i; r < end; r++)
                for (int c = 0; c < w; c++) {
                    int v = x[r][c];
                    if (p == 2 && r)
                        v ^= x[r - 1][c];
                    if (p == 1 && c)
                        v ^= x[r][c - 1];
                    mask |= v;
                }
            int unit = (mode && end == h) ? 8 : 1;
            int raw = 5 + 3 * changed + w * (end - i) * bit_width(unsigned(mask));
            dp[{end, p, changed}].add(src.cost + (raw + unit - 1) / unit * unit, src.count);
        }
}
return answer.result();
""",
)

CUTS = pair(
    """
if (x.empty())
    return {0, 1};
int h = x.size(), w = x[0].size();
vector<Score> table(h * w * (h + 1) * (w + 1));
auto at = [&](int i, int j, int a, int b) -> Score & {
    return table[((i * w + j) * (h + 1) + a) * (w + 1) + b];
};
""",
    """
function<Score(int, int, int, int)> go = [&](int i, int j, int u, int v) -> Score {
    auto &ans = at(i, j, u, v);
    if (ans.cost < 1000000000)
        return ans;
    int lo = 16, hi = -1;
    for (int a = i; a < u; ++a)
        for (int b = j; b < v; ++b) {
            lo = min(lo, x[a][b]);
            hi = max(hi, x[a][b]);
        }
    ans.add(7 + (u - i) * (v - j) * bit_width(unsigned(hi - lo)), 1);
    auto split = [&](Score left, Score right, int fee) {
        ans.add(left.cost + right.cost + fee, 1LL * left.count * right.count);
    };
    for (int a = i + 1; a < u; a++)
        split(go(i, j, a, v), go(a, j, u, v), mode ? 1 : 4);
    for (int b = j + 1; b < v; b++)
        split(go(i, j, u, b), go(i, b, u, v), mode ? 2 : 5);
    return ans;
};
return go(0, 0, h, w).result();
""",
    """
for (int a = 1; a <= h; a++)
    for (int b = 1; b <= w; b++)
        for (int i = 0; i + a <= h; ++i)
            for (int j = 0; j + b <= w; ++j) {
                auto &dst = at(i, j, a, b);
                int l = 16, r = 0;
                for (int y = i; y < i + a; ++y) {
                    auto bounds = minmax_element(x[y].begin() + j, x[y].begin() + j + b);
                    l = min(l, *bounds.first);
                    r = max(r, *bounds.second);
                }
                int bits = 0;
                while ((1 << bits) <= r - l)
                    ++bits;
                dst.add(7 + bits * a * b, 1);
                for (int axis = 0; axis < 2; ++axis)
                    for (int z = 1; z < (axis ? b : a); ++z) {
                        auto left = axis ? at(i, j, a, z) : at(i, j, z, b);
                        auto right = axis ? at(i, j + z, a, b - z) : at(i + z, j, a - z, b);
                        dst.add(left.cost + right.cost + axis + 4 - 3 * mode,
                                1LL * left.count * right.count);
                    }
            }
return at(0, 0, h, w).result();
""",
)

RAILS = pair(
    """
if (x.empty())
    return {0, 1};
int w = x[0].size();
""",
    """
vector<Score> dp(w *w);
dp[w - 1] = {0, 1};
for (auto &row : x) {
    vector<Score> next(w * w);
    for (int l = 0; l < w; l++)
        for (int r = l + 1; r < w; r++) {
            auto prev = dp[l * w + r];
            for (int i = max(l - 1, 0); i <= min(l + 1, w - 1); i++)
                for (int j = max(i + 1, r - 1); j <= min(w - 1, r + 1); j++) {
                    int cost = row[i] + row[j] + 2 * abs(j - i - r + l) +
                               (mode && (l != i || r != j) ? 3 : 0);
                    next[i * w + j].add(prev.cost + cost, prev.count);
                }
        }
    dp.swap(next);
}
Score ans;
for (auto v : dp)
    ans.add(v.cost, v.count);
return ans.result();
""",
    """
map<pair<int, int>, Score> tail;
for (int a = 0; a < w; a++)
    for (int b = a + 1; b < w; b++)
        tail[{a, b}] = {0, 1};
for (auto row = x.rbegin(); row != x.rend(); ++row) {
    map<pair<int, int>, Score> cur;
    for (auto [pos, s] : tail) {
        auto [l, r] = pos;
        for (int a = -1; a <= 1; a++)
            for (int b = -1; b <= 1; b++) {
                if (l + a < 0 || r + b >= w || l + a >= r + b)
                    continue;
                int extra = 2 * abs(a - b) + 3 * (mode && (a || b));
                cur[{l + a, r + b}].add(s.cost + (*row)[l] + (*row)[r] + extra, s.count);
            }
    }
    tail.swap(cur);
}
return tail[{0, w - 1}].result();
""",
)
