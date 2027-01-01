"""Software rendering workloads. The consumer checks both sides of the pass boundary."""

from controller.systems import Workload

SDK = r"""
#pragma once
#include <algorithm>
#include <array>
#include <bit>
#include <deque>
#include <cmath>
#include <cstdint>
#include <limits>
#include <map>
#include <numeric>
#include <queue>
#include <set>
#include <tuple>
#include <utility>
#include <vector>
constexpr int W = 128, H = 96, N = W * H;
using Image = std::vector<int>;
struct Primitive {
    int x, y, w, h, z, a, b, c;
};
inline std::vector<Primitive> generate(unsigned seed, int n) {
    auto pick = [&](unsigned m) {
        seed = 1664525u * seed + 1013904223u;
        return int((seed >> 8) % m);
    };
    std::vector<Primitive> scene;
    while (n--)
        scene.push_back({pick(W + 16) - 8, pick(H + 16) - 8, 3 + pick(18), 3 + pick(18),
                         1 + pick(90), 1 + pick(254), 1 + pick(254), 1 + pick(254)});
    return scene;
}
"""

DRIVER = r"""
#include "types.hpp"
#include "scene.hpp"
#include "geometry.hpp"
#include "composite.hpp"
#include "budget.hpp"
Row solve(const Row &input) {
    int seed = input[0], n = input[1], flags = input[2];
    if (!n)
        return {0};
    auto current = render(generate(seed, n), flags);
    auto previous = render(generate(seed ^ 7919, n), flags);
    if (current.size() != N || previous.size() != N)
        return {-1};
    auto image = composite(current, previous, flags);
    if (image.size() != N)
        return {-2};
    Row result;
    for (const Image *source : {&current, &previous, &image}) {
        long long a = 0, b = 0;
        for (int i = 0; i < N; ++i) {
            if ((*source)[i] < 0 || (*source)[i] > 255)
                return {-3};
            a = (a + (*source)[i]) % 1000000007;
            b = (b * 257 + (*source)[i]) % 1000000007;
            if ((i + 1) % (16 * W) == 0) {
                result.push_back(a);
                result.push_back(b);
            }
        }
    }
    auto allocation = allocate(image, flags);
    result.insert(result.end(), allocation.begin(), allocation.end());
    return result;
}
"""

CLIP = (
    "perspective near clipping",
    """Each primitive is one triangle with screen vertices (x,y),(x+w,y),(x,y+h),
depths z,1+(b%49),1+(c%67), and vertex attributes a,b,c. Test pixel centers,
including edges. Use exact barycentric weights and perspective-correct interpolation
(divide each weight by its vertex depth, then renormalize). Depth is reciprocal
of the weighted sum of reciprocal depths. Clip per sample to depth >=16 (bit 1 sets
the near plane to 34). Resolve minimum depth, earliest input on ties. Floor the
winning attribute only after interpolation, using exact rational arithmetic.""",
    r"""
using I = long long;
std::vector<I> num(N), den(N, 1);
for (auto p : s) {
    int z1 = 1 + p.b % 49, z2 = 1 + p.c % 67;
    I D = 2LL * p.w * p.h * p.z * z1 * z2;
    for (int y = std::max(0, p.y); y < std::min(H, p.y + p.h); ++y)
        for (int x = std::max(0, p.x); x < std::min(W, p.x + p.w); ++x) {
            I b = (2 * (x - p.x) + 1) * p.h, c = (2 * (y - p.y) + 1) * p.w,
              a = 2 * p.w * p.h - b - c;
            if (a < 0)
                continue;
            a *= z1 * z2;
            b *= p.z * z2;
            c *= p.z * z1;
            I sum = a + b + c;
            int k = y * W + x;
            if (D < (policy ? 34 : 16) * sum || (num[k] && num[k] * sum <= D * den[k]))
                continue;
            num[k] = D;
            den[k] = sum;
            out[k] = (p.a * a + p.b * b + p.c * c) / sum;
        }
}
""",
    r"""
using I = long long;
std::vector<std::pair<I, I>> best(N, {0, 1});
for (auto it = s.rbegin(); it != s.rend(); ++it) {
    auto [x, y, w, h, z, r, t, u] = *it;
    I m = 1 + t % 49, q = 1 + u % 67;
    for (int dx = 0; dx < w && x + dx < W; ++dx) {
        if (x + dx < 0)
            continue;
        for (int dy = 0; dy < h && y + dy < H; ++dy) {
            I j = (2 * dx + 1) * h, k = (2 * dy + 1) * w, l = 2 * w * h - j - k;
            if (l < 0)
                break;
            if (y + dy < 0)
                continue;
            I A = l * m * q, B = j * z * q, C = k * z * m, R = A + B + C,
              T = 2 * w * h * z * m * q;
            int at = (y + dy) * W + x + dx;
            auto [prev, d] = best[at];
            if (T >= (policy ? 34 : 16) * R && R * d >= prev * T) {
                best[at] = {R, T};
                out[at] = (A * r + B * t + C * u) / R;
            }
        }
    }
}
""",
    1100,
)

BOX = (
    "spatial acceleration and depth ties",
    """Orthographic rays at integer pixels look along +Z. Each axis-aligned box covers
[x,x+w) by [y,y+h), front depth z. Discard boxes with c<128 only when bit 1 is set.
Closest front wins. For equal depths prefer the larger b then smaller input index.
Write a. The largest scenes contain 20,000 boxes. Avoid a full ray/box product.""",
    r"""
Image depth(N, 999), priority(N);
for (auto p : s) {
    if (policy && p.c < 128)
        continue;
    for (int y = std::max(0, p.y); y < std::min(H, p.y + p.h); ++y)
        for (int x = std::max(0, p.x); x < std::min(W, p.x + p.w); ++x) {
            int k = y * W + x;
            if (p.z < depth[k] || (p.z == depth[k] && p.b > priority[k])) {
                depth[k] = p.z;
                priority[k] = p.b;
                out[k] = p.a;
            }
        }
}
""",
    r"""
std::vector<int> order(s.size());
std::iota(order.begin(), order.end(), 0);
std::stable_sort(order.begin(), order.end(), [&](int a, int b) {
    return std::pair{s[a].z, -s[a].b} < std::pair{s[b].z, -s[b].b};
});
for (int id : order) {
    auto p = s[id];
    if (policy && p.c < 128)
        continue;
    for (int j = std::max(0, p.y); j < std::min(p.y + p.h, H); ++j)
        for (int i = std::max(0, p.x); i < std::min(p.x + p.w, W); ++i)
            if (!out[j * W + i])
                out[j * W + i] = p.a;
}
""",
    20000,
)

LAYERS = (
    "order-independent translucency",
    """Use integer pixel positions inside axis-aligned ellipses centered at (x,y),
radii w,h, boundary included. Order fragments nearest first by (z,input index).
Keep only the nearest 3 (bit 1 sets limit 5). Starting with black, visit retained
fragments back to front and replace v by floor((a*b + (255-b)*v + 127)/255)
after each fragment. Equal-depth surfaces remain distinct.""",
    r"""
int count = policy ? 5 : 3;
std::vector<std::vector<std::pair<int, int>>> hits(N);
for (int id = 0; id < int(s.size()); id++) {
    auto p = s[id];
    for (int j = std::max(0, p.y - p.h); j <= std::min(H - 1, p.y + p.h); ++j)
        for (int i = std::max(0, p.x - p.w); i <= std::min(W - 1, p.x + p.w); ++i) {
            int u = (i - p.x) * p.h, v = (j - p.y) * p.w;
            if (u * u + v * v > p.w * p.w * p.h * p.h)
                continue;
            auto &a = hits[j * W + i];
            auto key = std::pair{p.z, id};
            a.insert(std::lower_bound(a.begin(), a.end(), key), key);
            if (int(a.size()) > count)
                a.pop_back();
        }
}
for (int k = 0; k < N; k++)
    for (auto it = hits[k].rbegin(); it != hits[k].rend(); ++it) {
        auto p = s[it->second];
        out[k] = (p.a * p.b + (255 - p.b) * out[k] + 127) / 255;
    }
""",
    r"""
auto scene = s;
std::stable_sort(scene.begin(), scene.end(), [](auto a, auto b) { return a.z < b.z; });
std::vector<std::array<std::pair<int, int>, 5>> layers(N);
Image used(N);
for (auto p : scene) {
    for (int dx = -p.w; dx <= p.w; ++dx) {
        if (p.x + dx < 0 || p.x + dx >= W)
            continue;
        int radius = 0;
        while ((radius + 1) * (radius + 1) * p.w * p.w <= (p.w * p.w - dx * dx) * p.h * p.h)
            ++radius;
        for (int y = std::max(0, p.y - radius); y <= std::min(H - 1, p.y + radius); ++y) {
            int k = y * W + p.x + dx;
            if (used[k] < (policy ? 5 : 3))
                layers[k][used[k]++] = {p.a, p.b};
        }
    }
}
for (int i = 0; i < N; ++i)
    while (used[i]) {
        auto [a, b] = layers[i][--used[i]];
        out[i] = (255 * out[i] + b * (a - out[i]) + 127) / 255;
    }
""",
    650,
)

GBUFFER = (
    "deferred shading and contact shadows",
    """At integer pixels rasterize diamonds |dx|*h+|dy|*w<=w*h around (x,y).
Use the nearest depth z (earlier input wins ties), storing albedo a. For each
covered pixel derive gx=depth(right)-depth(left) and gy=depth(down)-depth(up),
substituting center depth for missing samples. Illumination is clamp(160+3gx-2gy,
32,255). When bit 1 is set, halve illumination (floor) if any occupied sample
at offset (-d,-d), d=1..12 has depth strictly less than center depth minus 2*d.
Write floor(albedo*illumination/255).""",
    r"""
Image z(N, 999), albedo(N);
for (auto p : s) {
    for (int j = std::max(0, p.y - p.h); j <= std::min(H - 1, p.y + p.h); j++)
        for (int i = std::max(0, p.x - p.w); i <= std::min(W - 1, p.x + p.w); i++) {
            if (std::abs(i - p.x) * p.h + std::abs(j - p.y) * p.w > p.w * p.h)
                continue;
            int k = j * W + i;
            if (z[k] > p.z) {
                z[k] = p.z;
                albedo[k] = p.a;
            }
        }
}
for (int k = 0; k < N; k++)
    if (albedo[k]) {
        int x = k % W, y = k / W;
        auto at = [&](int i, int j) {
            return i < 0 || i >= W || j < 0 || j >= H || !albedo[j * W + i] ? z[k]
                                                                            : z[j * W + i];
        };
        int I = std::clamp(160 + 3 * (at(x + 1, y) - at(x - 1, y)) -
                               2 * (at(x, y + 1) - at(x, y - 1)),
                           32, 255);
        if (policy)
            for (int d = 1; d <= 12; d++)
                if (at(x - d, y - d) < z[k] - 2 * d) {
                    I /= 2;
                    break;
                }
        out[k] = albedo[k] * I / 255;
    }
""",
    r"""
Image depth(N), value(N);
for (auto it = s.rbegin(); it != s.rend(); ++it) {
    auto p = *it;
    for (int dy = -p.h; dy <= p.h; dy++) {
        int y = p.y + dy;
        if (y < 0 || y >= H)
            continue;
        int half = (p.h - std::abs(dy)) * p.w / p.h;
        for (int x = std::max(0, p.x - half); x <= std::min(W - 1, p.x + half); x++) {
            int k = y * W + x;
            if (!depth[k] || p.z <= depth[k]) {
                depth[k] = p.z;
                value[k] = p.a;
            }
        }
    }
}
for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++) {
        int k = y * W + x, z = depth[k];
        if (!z)
            continue;
        auto delta = [&](int j) { return depth[j] ? depth[j] - z : 0; };
        int light = 160 + (x < W - 1 ? 3 * delta(k + 1) : 0) - (x ? 3 * delta(k - 1) : 0) -
                    (y < H - 1 ? 2 * delta(k + W) : 0) + (y ? 2 * delta(k - W) : 0);
        int scale = 1;
        if (policy)
            for (int d = 1; d <= std::min({x, y, 12}); d++)
                if (delta(k - d * (W + 1)) < -2 * d)
                    scale = 2;
        out[k] = value[k] * (std::clamp(light, 32, 255) / scale) / 255;
    }
""",
    980,
)


TEMPORAL = (
    "motion compensated history",
    """For current intensity v at (x,y) fetch previous at (x+v%5-2,y+(v/5)%5-2).
Reject outside samples. Under bit 2 also reject absolute disagreement >32.
Clamp accepted history to the min and max in a clipped 3x3 current neighborhood.
Bit 4 expands that to 5x5 and uses history weight 5 instead of 3 out of 8.
Round the blend to nearest with halves up. Rejected pixels keep v.""",
    r"""
for (int k = 0; k < N; k++) {
    int x = k % W, y = k / W, v = a[k], u = x + v % 5 - 2, t = y + v / 5 % 5 - 2;
    out[k] = v;
    if (u < 0 || u >= W || t < 0 || t >= H)
        continue;
    int p = b[t * W + u];
    if (tight && std::abs(v - p) > 32)
        continue;
    int r = second ? 2 : 1, lo = v, hi = v;
    for (int j = std::max(0, y - r); j <= std::min(H - 1, y + r); j++)
        for (int i = std::max(0, x - r); i <= std::min(W - 1, x + r); i++) {
            lo = std::min(lo, a[j * W + i]);
            hi = std::max(hi, a[j * W + i]);
        }
    int w = second ? 5 : 3;
    out[k] = ((8 - w) * v + w * std::clamp(p, lo, hi) + 4) / 8;
}
""",
    r"""
Image low = a, high = a;
for (int step : {1, W}) {
    auto l = low, h = high;
    int r = 1 + int(second);
    for (int k = 0; k < N; ++k)
        for (int d = -r; d <= r; d++) {
            int id = k + d * step;
            if (id < 0 || id >= N || (step == 1 && id / W != k / W))
                continue;
            low[k] = std::min(low[k], l[id]);
            high[k] = std::max(high[k], h[id]);
        }
}
for (int i = 0; i < N; i++) {
    int v = a[i], y = i / W + v % 25 / 5 - 2, x = i % W + v % 5 - 2;
    int z = x < 0 || x >= W || y < 0 || y >= H ? v : b[y * W + x];
    if (tight && std::abs(z - v) > 32)
        z = v;
    z = std::clamp(z, low[i], high[i]);
    out[i] = ((second ? 3 : 5) * v + (second ? 5 : 3) * z + 4) >> 3;
}
""",
)

DISTANCE = (
    "exact distance transform",
    """Seeds have current >=128. Under bit 2 seeds must additionally differ from
previous by at least 48. Find squared Euclidean distance to the nearest seed,
capped at 4096 including when no seed exists. Output min(255,floor(sqrt(16*d2))).
Bit 4 changes horizontal distance scale to 2 before squaring and inverts the
final byte (255 minus result). No wraparound.""",
    r"""
Image cost(N, 4096);
int scale = second ? 4 : 1;
for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++) {
        int k = y * W + x;
        if (a[k] < 128 || (tight && std::abs(a[k] - b[k]) < 48))
            continue;
        for (int i = 0; i < W; i++)
            cost[y * W + i] = std::min(cost[y * W + i], scale * (x - i) * (x - i));
    }
for (int x = 0; x < W; x++)
    for (int y = 0; y < H; y++) {
        int d = 4096;
        for (int j = 0; j < H; ++j)
            d = std::min(d, cost[j * W + x] + (j - y) * (j - y));
        int q = std::min(255, int(std::sqrt(d * 16)));
        out[y * W + x] = second ? 255 - q : q;
    }
""",
    r"""
Image height(N, 100);
for (int x = 0; x < W; x++) {
    int last = -200;
    for (int k = x; k < N; k += W) {
        if (a[k] >= 128 && (!tight || std::abs(b[k] - a[k]) >= 48))
            last = k / W;
        height[k] = k / W - last;
    }
    for (int k = N - W + x; k >= W; k -= W)
        height[k - W] = std::min(height[k - W], height[k] + 1);
}
for (int k = 0; k < N; k++) {
    int best = 4096;
    for (int j = k / W * W; j < k / W * W + W; j++) {
        int delta = (j - k) * (second ? 2 : 1);
        best = std::min(best, height[j] * height[j] + delta * delta);
    }
    int value = std::min(255, int(4 * std::sqrt(best)));
    out[k] = second ? 255 - value : value;
}
""",
)

PYRAMID = (
    "hierarchical occlusion queries",
    """Build a max pyramid of the current image, ignoring missing children. Bit 2
uses min instead of max. At each pixel form a clipped inclusive square in the
original resolution of radius 1+(previous%13), or 1+(previous%41) for bit 4.
Query the exact extremum over the square, including partial tiles. Output the
absolute difference of previous and that extremum. A full pyramid is optional
if the exact same visibility test fits the budget.""",
    r"""
auto op = [&](int u, int v) { return tight ? std::min(u, v) : std::max(u, v); };
std::array<Image, 7> levels;
levels[0] = a;
for (int p = 1; p < 7; p++) {
    int jump = 1 << (p - 1);
    auto &old = levels[p - 1];
    auto &l = levels[p];
    l = old;
    for (int y = 0; y < H; y++)
        for (int x = 0; x < W; x++) {
            int i = y * W + x, j = y * W + std::min(W - 1, x + jump),
                d = (std::min(y + jump, H - 1) - y) * W;
            l[i] = op(op(old[i], old[j]), op(old[i + d], old[j + d]));
        }
}
for (int k = 0; k < N; ++k) {
    int r = 1 + b[k] % (second ? 41 : 13), x = k % W, y = k / W;
    int l = std::max(0, x - r), t = std::max(0, y - r), u = std::min(W, x + r + 1),
        v = std::min(H, y + r + 1);
    int p = std::bit_width(unsigned(std::min(u - l, v - t))) - 1, g = 1 << p;
    int value = a[k];
    for (int j = t; j < v; j += g)
        for (int i = l; i < u; i += g)
            value = op(value, levels[p][std::min(j, v - g) * W + std::min(i, u - g)]);
    out[k] = std::abs(b[k] - value);
}
""",
    r"""
Image xwise(N);
for (int radius = 1; radius <= (second ? 41 : 13); ++radius) {
    for (int y = 0; y < H; ++y) {
        std::deque<int> q;
        for (int i = 0; i < W + radius; ++i) {
            if (i < W) {
                int j = y * W + i;
                while (!q.empty() && (tight ? a[q.back()] >= a[j] : a[q.back()] <= a[j]))
                    q.pop_back();
                q.push_back(j);
            }
            while (q.front() % W < i - 2 * radius)
                q.pop_front();
            if (i >= radius)
                xwise[y * W + i - radius] = a[q.front()];
        }
    }
    for (int k = 0; k < N; ++k)
        if (radius == 1 + b[k] % (second ? 41 : 13)) {
            int v = a[k];
            for (int y = std::max(0, k / W - radius); y <= std::min(H - 1, k / W + radius);
                 y++) {
                int next = xwise[y * W + k % W];
                v = tight ? std::min(v, next) : std::max(v, next);
            }
            out[k] = std::abs(b[k] - v);
        }
}
""",
)

BLOOM = (
    "exposure and history rejection",
    """Extract max(current-112,0). Apply two 1D passes in order horizontal then
vertical with weights 1,4,6,4,1. Clamp coordinates to edge, or reflect without
edge repetition under bit 2. Round each pass by adding 8 before dividing by 16.
Add the result to current, saturating to 255. Under bit 4, for previous>current
take the larger of that result and floor(7*previous/8).""",
    r"""
Image val(N);
for (int k = 0; k < N; k++)
    val[k] = std::max(0, a[k] - 112);
for (int stride : {1, W}) {
    Image prev = val;
    for (int k = 0; k < N; k++) {
        int pos = stride == 1 ? k % W : k / W, limit = (stride == 1 ? W : H) - 1;
        int sum = 8;
        for (int d = -2; d <= 2; d++) {
            int t = pos + d;
            if (tight)
                t = t < 0 ? -t : (t > limit ? 2 * limit - t : t);
            t = std::clamp(t, 0, limit);
            sum += (d == 0 ? 6 : std::abs(d) == 1 ? 4 : 1) * prev[k + (t - pos) * stride];
        }
        val[k] = sum / 16;
    }
}
for (int k = 0; k < N; k++)
    out[k] = std::max(std::min(255, a[k] + val[k]), second &&b[k] > a[k] ? 7 * b[k] / 8 : 0);
""",
    r"""
auto address = [&](int j, int n) {
    int i = std::clamp(j, 0, n - 1);
    return tight ? 2 * i - j : i;
};
auto blur = [](auto fetch) {
    return (fetch(-2) + 4 * fetch(-1) + 6 * fetch(0) + 4 * fetch(1) + fetch(2) + 8) >> 4;
};
for (int k = 0; k < N; k++) {
    int glow = blur([&](int y) {
        int row = W * address(k / W + y, H);
        return blur([&](int x) { return std::max(0, a[row + address(k % W + x, W)] - 112); });
    });
    int v = std::min(255, a[k] + glow);
    if (second && b[k] > a[k])
        v = std::max(v, b[k] * 7 / 8);
    out[k] = v;
}
""",
)

SCENES = [
    ("Clipped surface reprojection", CLIP, TEMPORAL),
    ("Accelerated box visibility", BOX, PYRAMID),
    ("Translucent silhouette field", LAYERS, DISTANCE),
    ("Deferred contact illumination", GBUFFER, BLOOM),
    ("Perspective atlas halos", CLIP, DISTANCE),
    ("Temporal box reconstruction", BOX, TEMPORAL),
    ("Depth peel afterglow", LAYERS, BLOOM),
    ("Deferred occlusion pyramid", GBUFFER, PYRAMID),
]


def geometry(code):
    return """#pragma once
#include "scene.hpp"
inline Image render(const std::vector<Primitive>& s, int flags) {
    Image out(N);
    bool policy=flags&1;
""" + code + "\n    return out;\n}\n"


def composite(code):
    return """#pragma once
#include "scene.hpp"
inline Image composite(const Image& a,const Image& b,int flags) {
    Image out(N);
    bool tight=flags&2,second=flags&4;
""" + code + "\n    return out;\n}\n"


def jobs():
    for title, front, post in SCENES:
        f, contract, main, alt, scale = front
        g, rules, finish, reference = post
        yield Workload(
            title,
            "Replace the point preview with a full two-frame rendering pipeline.",
            (f, g, "intermediate framebuffer validation"),
            """Output one unsigned intensity in 0..255 per pixel in row-major order. Origin top left,
x right, y down. Clip to the viewport. Uncovered geometry is zero. Use floor division for
nonnegative integers. In composite, a is current and b is previous.
geometry.hpp
"""
            + contract
            + "\ncomposite.hpp\n"
            + rules
            + RATE_SPEC,
            {"scene.hpp": SDK, "main.cpp": DRIVER},
            {
                "geometry.hpp": geometry(
                    "for(auto p:s)if(p.x>=0&&p.x<W&&p.y>=0&&p.y<H)out[p.y*W+p.x]=p.a;"
                ),
                "composite.hpp": composite("for(int i=0;i<N;++i)out[i]=(a[i]+b[i])/2;"),
                "budget.hpp": '#pragma once\n#include "scene.hpp"\ninline Image allocate(const Image&,int){return {0,0,1};}',
            },
            {
                "geometry.hpp": geometry(main),
                "composite.hpp": composite(finish),
                "budget.hpp": RATE,
            },
            {
                "geometry.hpp": geometry(alt),
                "composite.hpp": composite(reference),
                "budget.hpp": REVERSE,
            },
            scale,
            (
                ("geometry.hpp", "policy=flags&1", "policy=false"),
                ("composite.hpp", "tight=flags&2", "tight=false"),
                ("composite.hpp", "second=flags&4", "second=false"),
            ),
        )


RATE_SPEC = """
budget.hpp receives the composite frame. Divide it into 192 nonoverlapping 8x8
tiles in raster order. Encode every tile with one of three modes. Mode 0 costs
0 units and fills the tile with floor(mean intensity). Mode 1 costs 1 unit and
uses four independent 4x4 floor means. Mode 2 costs 3 units and is lossless.
Minimize the sum of absolute reconstruction errors plus 23 per mode change
between consecutive tiles of the same tile row, including no penalty across rows.
Under bit 2 forbid horizontally adjacent mode 2 tiles in the same row.
Use at most 175 units, or 248 under bit 4. Return a vector of three integers:
the minimum cost, the fewest units among optimal allocations, and the number
of allocations attaining BOTH minima modulo 1000003. Count mode sequences
separately even when they reconstruct identical bytes.
"""

RATE = r"""
#pragma once
#include "scene.hpp"
inline Image allocate(const Image &image, int flags) {
    int limit = (flags & 4) ? 248 : 175;
    using P = std::pair<int, int>;
    using State = std::array<P, 3>;
    State none = {P{1000000000, 0}, P{1000000000, 0}, P{1000000000, 0}};
    std::vector<State> prev(limit + 1, none);
    prev[0][0] = {0, 1};
    for (int y = 0; y < H; y += 8)
        for (int x = 0; x < W; x += 8) {
            auto block = [&](int a, int b, int side) {
                int sum = 0, cost = 0;
                for (int j = b; j < b + side; j++)
                    for (int i = a; i < a + side; i++)
                        sum += image[j * W + i];
                int mean = sum / (side * side);
                for (int j = b; j < b + side; j++)
                    for (int i = a; i < a + side; i++)
                        cost += std::abs(image[j * W + i] - mean);
                return cost;
            };
            int loss[] = {block(x, y, 8),
                          block(x, y, 4) + block(x + 4, y, 4) + block(x, y + 4, 4) +
                              block(x + 4, y + 4, 4),
                          0};
            std::vector<State> next(limit + 1, none);
            for (int used = 0; used <= limit; used++)
                for (int a = 0; a < 3; a++) {
                    auto [base, n] = prev[used][a];
                    if (base == 1000000000)
                        continue;
                    for (int b = 0; b < 3; b++) {
                        if (x && (flags & 2) && a == 2 && b == 2)
                            continue;
                        int total = used + (b == 2 ? 3 : b);
                        if (total > limit)
                            continue;
                        int cost = base + loss[b] + (x && a != b ? 23 : 0);
                        auto &dest = next[total][b];
                        if (cost < dest.first)
                            dest = {cost, n};
                        else if (cost == dest.first)
                            dest.second = (dest.second + n) % 1000003;
                    }
                }
            prev.swap(next);
        }
    Image answer{1000000000, 0, 0};
    for (int u = 0; u <= limit; ++u)
        for (auto [score, n] : prev[u]) {
            if (score < answer[0])
                answer = {score, u, n};
            else if (score == answer[0] && u == answer[1])
                answer[2] = (answer[2] + n) % 1000003;
        }
    return answer;
}
"""

REVERSE = r"""
#pragma once
#include "scene.hpp"
inline Image allocate(const Image &image, int flags) {
    int B = (flags & 4) ? 248 : 175;
    using Cell = std::array<int, 3>;
    auto merge = [](Cell &best, Cell v) {
        if (v[0] < best[0] || (v[0] == best[0] && v[1] < best[1]))
            best = v;
        else if (v[0] == best[0] && v[1] == best[1])
            best[2] = (best[2] + v[2]) % 1000003;
    };
    std::vector<Cell> dp(3 * (B + 1), Cell{0, 0, 1});
    for (int tile = N / 64 - 1; tile >= 0; tile--) {
        int x = tile % (W / 8) * 8, y = tile / (W / 8) * 8;
        std::array<int, 64> values;
        int mean[4] = {}, sum = 0;
        for (int i = 0; i < 64; i++) {
            values[i] = image[(y + i / 8) * W + x + i % 8];
            sum += values[i];
            mean[2 * (i / 32) + i % 8 / 4] += values[i];
        }
        int loss[3] = {};
        for (int j = 0; j < 64; j++) {
            loss[0] += std::abs(sum / 64 - values[j]);
            loss[1] += std::abs(mean[2 * (j / 32) + j % 8 / 4] / 16 - values[j]);
        }
        std::vector<Cell> now(dp.size(), Cell{1000000000, 0, 0});
        for (int left = 0; left <= B; left++)
            for (int current = 0; current < 3; current++) {
                int spend = (1 << current) - 1;
                if (spend > left)
                    continue;
                auto next = dp[3 * (left - spend) + current];
                next[0] += loss[current];
                next[1] += spend;
                for (int last = 0; last < 3; last++) {
                    if (x && (flags & 2) && current + last == 4)
                        continue;
                    auto option = next;
                    if (x && current != last)
                        option[0] += 23;
                    merge(now[3 * left + last], option);
                }
            }
        dp.swap(now);
    }
    const auto &solution = dp[3 * B];
    return {solution[0], solution[1], solution[2]};
}
"""
