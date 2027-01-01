"""Exact discrete graphics passes. No GPU, display server or floating-point tolerance."""

from controller.systems import Workload

SDK = r"""
#pragma once
#include <algorithm>
#include <array>
#include <iterator>
#include <cstdlib>
#include <map>
#include <numeric>
#include <queue>
#include <set>
#include <tuple>
#include <vector>
constexpr int W = 12, H = 10, N = W * H;
using Image = std::array<int, N>;
using Film = std::vector<Image>;
struct Light {
    int x, y, z, r, c;
};
struct Scene {
    Image tex;
    std::array<Light, 24> lights;
};
inline Scene scene(unsigned seed, int t) {
    seed += 719u * t;
    auto rand = [&](int m) {
        seed = seed * 1664525u + 1013904223u;
        return int(seed >> 8) % m;
    };
    Scene s;
    for (int &v : s.tex)
        v = rand(256);
    for (auto &q : s.lights)
        q = {rand(56) - 4, rand(48) - 4, rand(12) + 1, rand(12) + 3, rand(220) + 25};
    return s;
}
"""
DRIVER = r"""
#include "types.hpp"
#include "scene.hpp"
#include "render.hpp"
#include "resolve.hpp"
Row solve(const Row &input) {
    int n = input[1], flags = input[2];
    if (!n)
        return {0};
    Film a;
    for (int t = 0; t < n; ++t)
        a.push_back(render(scene(input[0], t), flags));
    const Film &raw = a;
    const auto b = resolve(raw, flags);
    if (int(b.size()) != n)
        return {-1};
    Row row{double(n * N), double(n * N)};
    for (const Film *film : {&raw, &b}) {
        long long u = 0, v = 0;
        for (const auto &frame : *film)
            for (int c : frame) {
                if (!flags)
                    row.push_back(c);
                u = (u * 65537 + c) % 1000000007;
                v = (v * 263 + c) % 1000000009;
            }
        if (flags) {
            row.push_back(u);
            row.push_back(v);
        }
    }
    return row;
}
"""

SPLAT = """
Each light q is a splat at (q.x,q.y) with support weight
q.r^2 - squared distance to P. Discard nonpositive weights. Find the smallest
z at the pixel. Average c with those weights over splats within 1 (bit 1: 3)
depth units of that minimum. Use zero for empty support.
"""
SPLAT_A = r"""
    for (int p = 0; p < N; ++p) {
        int front = 99, sum = 0, total = 0;
        for (auto q : s.lights) {
            int dx = q.x - 4 * (p % W) - 2, dy = q.y - 4 * (p / W) - 2;
            if (dx * dx + dy * dy < q.r * q.r)
                front = std::min(front, q.z);
        }
        for (auto q : s.lights)
            if (q.z <= front + ((flags & 1) ? 3 : 1)) {
                int dx = q.x - 4 * (p % W) - 2, dy = q.y - 4 * (p / W) - 2;
                int w = std::max(0, q.r * q.r - dx * dx - dy * dy);
                sum += w * q.c;
                total += w;
            }
        out[p] = sum / std::max(total, 1);
    }
"""
SPLAT_B = r"""
    auto lights = s.lights;
    std::sort(lights.begin(), lights.end(), [](Light a, Light b) { return a.z < b.z; });
    Image limit{}, weight{};
    for (auto l : lights)
        for (int y = 0; y < H; ++y)
            for (int x = 0; x < W; ++x) {
                int u = x * 4 + 2 - l.x, v = y * 4 + 2 - l.y, k = x + y * W,
                    a = l.r * l.r - u * u - v * v;
                if (a <= 0)
                    continue;
                if (!weight[k])
                    limit[k] = l.z + 1 + 2 * (flags % 2);
                if (l.z <= limit[k]) {
                    out[k] += a * l.c;
                    weight[k] += a;
                }
            }
    for (int i = 0; i < N; ++i)
        if (weight[i])
            out[i] /= weight[i];
"""

PARALLAX = """
Treat tex as heights tex[i]/16. From each pixel cast a ray through integer
layers z=15 down to 0. At z sample column x+floor((15-z)*3/4), row
y-floor((15-z)/3). Outside is empty (under bit 1 wrap both coordinates).
On the first height >=z emit 16*z + tex[sample]%16, else zero.
"""
PARALLAX_A = r"""
    for (int i = 0; i < N; ++i)
        for (int z = 15; z >= 0; --z) {
            int x = i % W + 3 * (15 - z) / 4, y = i / W - (15 - z) / 3;
            if (flags & 1) {
                x %= W;
                y = (y + H) % H;
            }
            if (x >= W || y < 0)
                continue;
            int a = s.tex[x + y * W];
            if (a / 16 >= z) {
                out[i] = 16 * z + a % 16;
                break;
            }
        }
"""
PARALLAX_B = r"""
    for (int j = 0; j < N; ++j)
        for (int d = 15 - s.tex[j] / 16; d <= 15; ++d) {
            int x = j % W - d * 3 / 4, y = j / W + d / 3;
            if (!(flags % 2) && (x < 0 || y >= H))
                continue;
            int k = (x + W) % W + (y % H) * W;
            out[k] = std::max(out[k], (15 - d) * 16 + s.tex[j] % 16);
        }
"""

WIND = """
Use light xy in order as vertices of one closed path (last joins first).
A point on any segment, including a zero-length segment, is 255. Else fill
nonzero winding (odd winding under bit 1) with tex[p], zero outside.
Use a half-open crossing rule to count shared vertices exactly once.
"""
WIND_A = r"""
    for (int p = 0; p < N; ++p) {
        int x = 4 * (p % W) + 2, y = 4 * (p / W) + 2, w = 0;
        bool edge = false;
        auto a = s.lights.back();
        for (auto b : s.lights) {
            int cross = (b.x - a.x) * (y - a.y) - (b.y - a.y) * (x - a.x);
            if (!cross && (x - a.x) * (x - b.x) <= 0 && (y - a.y) * (y - b.y) <= 0)
                edge = true;
            if (a.y <= y && b.y > y && cross > 0)
                ++w;
            if (a.y > y && b.y <= y && cross < 0)
                --w;
            a = b;
        }
        out[p] = edge ? 255 : ((flags & 1) ? w % 2 : w) ? s.tex[p] : 0;
    }
"""
WIND_B = r"""
    Image counts{}, boundary{};
    for (int i = 0; i < 24; ++i) {
        auto a = s.lights[i], b = s.lights[(i + 1) % 24];
        int sign = 1;
        if (a.x > b.x) {
            std::swap(a, b);
            sign = -1;
        }
        for (int j = 0; j < N; ++j) {
            int x = j % W * 4 + 2, y = j / W * 4 + 2;
            if (x < a.x || x > b.x)
                continue;
            int d = (b.y - a.y) * (x - a.x) + (a.y - y) * (b.x - a.x);
            if (!d && (a.y - y) * (b.y - y) <= 0)
                boundary[j] = 1;
            if (x < b.x && d > 0)
                counts[j] += sign;
        }
    }
    for (int i = 0; i < N; ++i)
        if (boundary[i])
            out[i] = 255;
        else if (counts[i] % (flags % 2 ? 2 : 100))
            out[i] = s.tex[i];
"""

FOG = """
Each light covers a closed xy disk radius r and depth interval [z,z+r).
For each integer depth along a pixel ray find active disks. Their density
is the maximum (bit 1: sum capped at 15) of 1+c%15. Start with tex[p],
then for increasing depth replace intensity by intensity*(16-density)/16
once per occupied layer. Empty layers are transparent.
"""
FOG_A = r"""
    for (int i = 0; i < N; ++i) {
        int v = s.tex[i], levels[27]{};
        for (auto q : s.lights) {
            int dx = 4 * (i % W) + 2 - q.x, dy = 4 * (i / W) + 2 - q.y;
            if (dx * dx + dy * dy > q.r * q.r)
                continue;
            for (int z = q.z; z < q.z + q.r; ++z) {
                int d = q.c % 15 + 1;
                levels[z] =
                    (flags & 1) ? std::min(15, levels[z] + d) : std::max(d, levels[z]);
            }
        }
        for (int a : levels)
            v = v * (16 - a) / 16;
        out[i] = v;
    }
"""
FOG_B = r"""
    out = s.tex;
    for (int p = 0; p < N; ++p) {
        std::map<int, std::vector<int>> events;
        for (auto a : s.lights) {
            int x = a.x - p % W * 4 - 2, y = a.y - p / W * 4 - 2;
            if (x * x + y * y <= a.r * a.r) {
                events[a.z].push_back(1 + a.c % 15);
                events[a.z + a.r].push_back(-1 - a.c % 15);
            }
        }
        std::multiset<int> active{0};
        int prev = 0;
        for (auto &[z, list] : events) {
            int m = flags % 2 ? std::min(15, std::accumulate(active.begin(), active.end(), 0))
                              : *active.rbegin();
            for (; prev < z; ++prev)
                out[p] = out[p] * (16 - m) / 16;
            for (int d : list)
                if (d < 0)
                    active.erase(active.find(-d));
                else
                    active.insert(d);
        }
    }
"""

CUBE = """
Each texel v at (x,y) produces a direction (2*x-11,2*y-9,v%23-11).
Choose the largest absolute component, ties X,Y,Z (reverse under bit 1).
For major axis a of magnitude m take u,v' from the next two axes cyclically.
Negate u for a negative major component. Map each coordinate h to
min(7,floor(4*(h+m)/m)). Let face=2*a+(major<0) with X=0. Sample tex at
linear index (face*64+8*mapped_v'+mapped_u)%N.
"""
CUBE_A = r"""
    for (int i = 0; i < N; ++i) {
        int d[]{2 * (i % W) - 11, 2 * (i / W) - 9, s.tex[i] % 23 - 11}, a = 0;
        for (int j = 1; j < 3; ++j)
            if (std::abs(d[j]) > std::abs(d[a]) ||
                ((flags & 1) && std::abs(d[j]) == std::abs(d[a])))
                a = j;
        int m = std::abs(d[a]);
        auto at = [m](int h) { return std::min(7, 4 * (h + m) / m); };
        int face = 2 * a + (d[a] < 0);
        out[i] = s.tex[(64 * face + 8 * at(d[(a + 2) % 3]) +
                        at(d[(a + 1) % 3] * (d[a] < 0 ? -1 : 1))) %
                       N];
    }
"""
CUBE_B = r"""
    for (int i = 0; i < N; ++i) {
        std::array<int, 3> xyz{i % W * 2 - 11, i / W * 2 - 9, s.tex[i] % 23 - 11};
        int m = 0;
        for (int v : xyz)
            m = std::max(m, std::abs(v));
        int a = flags % 2 ? 2 : 0;
        while (std::abs(xyz[a]) != m)
            a += flags % 2 ? -1 : 1;
        std::rotate(xyz.begin(), xyz.begin() + a, xyz.end());
        if (xyz[0] < 0)
            xyz[1] = -xyz[1];
        int index = 2 * a + (xyz[0] < 0);
        for (int j : {2, 1}) {
            int texel = 0;
            while (texel < 7 && (texel + 1) * m <= 4 * (xyz[j] + m))
                ++texel;
            index = index * 8 + texel;
        }
        out[i] = s.tex[index % N];
    }
"""

STROKE = """
Treat successive pairs of lights (0,1),(2,3),... as independent closed
line segments in xy. The first endpoint gives c,z,r. If squared Euclidean
distance to the segment is <= (r/2)^2 (under bit 1: (r/3)^2), the stroke
covers P. Radii here are rational. Emit c of nearest covering stroke by
smallest z then smallest pair index, zero on a miss. Handle coincident ends.
"""
STROKE_A = r"""
    Image depth;
    depth.fill(999);
    for (int j = 0; j < 24; j += 2) {
        auto a = s.lights[j], b = s.lights[j + 1];
        int u = b.x - a.x, v = b.y - a.y, len = u * u + v * v;
        for (int i = 0; i < N; ++i) {
            int x = i % W * 4 + 2 - a.x, y = i / W * 4 + 2 - a.y, dot = x * u + y * v;
            int sq = x * x + y * y, den = 1;
            if (dot >= len)
                sq = (x - u) * (x - u) + (y - v) * (y - v);
            else if (dot > 0) {
                sq = sq * len - dot * dot;
                den = len;
            }
            if (sq * ((flags & 1) ? 9 : 4) <= a.r * a.r * den && a.z < depth[i]) {
                out[i] = a.c;
                depth[i] = a.z;
            }
        }
    }
"""
STROKE_B = r"""
    for (int i = 0; i < N; ++i) {
        int front = 100;
        for (int j = 22; j >= 0; j -= 2) {
            auto a = s.lights[j], b = s.lights[j + 1];
            long long dx = b.x - a.x, dy = b.y - a.y, L = std::max(1LL, dx * dx + dy * dy);
            long long x = i % W * 4 + 2 - a.x, y = i / W * 4 + 2 - a.y;
            long long t = std::clamp(x * dx + y * dy, 0LL, L);
            x = (x * L - t * dx) * (2 + flags % 2);
            y = (y * L - t * dy) * (2 + flags % 2);
            if (x * x + y * y <= a.r * a.r * L * L && a.z <= front) {
                front = a.z;
                out[i] = a.c;
            }
        }
    }
"""

MIP = """
Make a second level of 6x5 texels by averaging disjoint 2x2 blocks of tex.
At pixel i=(x,y) let U=11*x-5*y-17,V=7*y-3*x-5,k=tex[i]%9.
Bilinearly sample both levels at (U/8,V/8) and (U/16,V/16) respectively,
where integers are texel centers. Wrap individual taps, or clamp each under
bit 1. Floor each bilinear result once. Emit ((8-k)*fine+k*coarse)/8.
"""
MIP_A = r"""
    for (int i = 0; i < N; ++i) {
        int x = i % W, y = i / W, u = 11 * x - 5 * y - 17, v = 7 * y - 3 * x - 5,
            k = s.tex[i] % 9;
        auto sample = [&](int r) {
            int d = 8 * r, sum = 0;
            auto at = [&](int a, int m) {
                return (flags & 1) ? std::clamp(a, 0, m - 1) : (a % m + m) % m;
            };
            int f = (u % d + d) % d, g = (v % d + d) % d;
            for (int a : {0, 1})
                for (int b : {0, 1}) {
                    int l = at((u - f) / d + a, W / r), t = at((v - g) / d + b, H / r), c = 0;
                    for (int j = 0; j < r; ++j)
                        for (int h = 0; h < r; ++h)
                            c += s.tex[r * l + j + W * (r * t + h)];
                    sum += (c / (r * r)) * (a ? f : d - f) * (b ? g : d - g);
                }
            return sum / (d * d);
        };
        out[i] = ((8 - k) * sample(1) + k * sample(2)) / 8;
    }
"""
MIP_B = r"""
    for (int r : {1, 2}) {
        int w = W / r, h = H / r, d = 8 * r;
        Image level{};
        for (int i = 0; i < N; ++i)
            level[i % W / r + w * (i / W / r)] += s.tex[i];
        for (int i = 0; i < N; ++i) {
            int u = i % W * 11 - i / W * 5 - 17, v = i / W * 7 - i % W * 3 - 5;
            auto map = [&](int p, int m) {
                return flags % 2 ? std::clamp(p, 0, m - 1) : (p + 16 * m) % m;
            };
            int a = (u + d * 16) / d - 16, b = (v + d * 16) / d - 16;
            int sum = 0;
            for (int j = a; j <= a + 1; ++j)
                for (int l = b; l <= b + 1; ++l)
                    sum += level[map(j, w) + w * map(l, h)] / (r * r) *
                           (d - std::abs(u - j * d)) * (d - std::abs(v - l * d));
            int k = s.tex[i] % 9;
            out[i] += (r == 1 ? 8 - k : k) * (sum / (d * d));
        }
    }
    for (int &v : out)
        v /= 8;
"""

DEPTH = """
For each pixel with depth d=tex[p]%13+1, compute ambient occlusion in
eight compass directions (including diagonals). Along each direction
test steps k=1..4 in bounds. Let h=d-neighborDepth. The direction's
penalty is max(0,max floor(12*h/k)) over these steps. Under bit 1 ignore
occluders with h>6. Emit max(0,255-sum of penalties).
"""
DEPTH_A = r"""
    for (int i = 0; i < N; ++i) {
        int v = 255;
        for (int u = -1; u <= 1; ++u)
            for (int w = -1; w <= 1; ++w)
                if (u || w) {
                    int peak = 0;
                    for (int k = 1; k <= 4; ++k) {
                        int x = i % W + u * k, y = i / W + w * k;
                        if (x < 0 || y < 0 || x >= W || y >= H)
                            break;
                        int h = s.tex[i] % 13 - s.tex[x + y * W] % 13;
                        if (!(flags & 1) || h <= 6)
                            peak = std::max(peak, 12 * h / k);
                    }
                    v -= peak;
                }
        out[i] = std::max(v, 0);
    }
"""
DEPTH_B = r"""
    for (int i = 0; i < N; ++i) {
        std::map<std::pair<int, int>, int> horizon;
        for (int j = 0; j < N; ++j) {
            int a = j % W - i % W, b = j / W - i / W, k = std::max(std::abs(a), std::abs(b));
            if (!k || k > 4 || a % k || b % k)
                continue;
            int dz = s.tex[i] % 13 - s.tex[j] % 13;
            if (dz > 0 && dz <= (flags % 2 ? 6 : 12)) {
                auto &v = horizon[{a / k, b / k}];
                v = std::max(v, dz * 12 / k);
            }
        }
        int light = 255;
        for (auto p : horizon)
            light -= p.second;
        out[i] = std::max(0, light);
    }
"""

GATHER = """
Fill every zero using the nearest nonzero pixels by Manhattan distance
(Chebyshev under bit 2). Take the lower median of their intensities
(upper under bit 4). If none, leave black. Keep original nonzeros.
"""
GATHER_A = r"""
    for (int t = 0; t < n; ++t)
        for (int p = 0; p < N; ++p)
            if (!raw[t][p]) {
                int best = N;
                std::vector<int> values;
                for (int q = 0; q < N; ++q)
                    if (raw[t][q]) {
                        int dx = std::abs(p % W - q % W), dy = std::abs(p / W - q / W);
                        int d = (flags & 2) ? std::max(dx, dy) : dx + dy;
                        if (d < best) {
                            best = d;
                            values.clear();
                        }
                        if (d == best)
                            values.push_back(raw[t][q]);
                    }
                if (!values.empty()) {
                    std::sort(values.begin(), values.end());
                    out[t][p] = values[(values.size() - 1 + bool(flags & 4)) / 2];
                }
            }
"""
GATHER_B = r"""
    for (int t = 0; t < n; ++t) {
        std::array<std::multiset<int>, N> bins;
        Image dist;
        dist.fill(1000);
        for (int j = 0; j < N; ++j)
            if (raw[t][j])
                for (int i = 0; i < N; ++i) {
                    int a = std::abs(j % W - i % W), b = std::abs(j / W - i / W), d = a + b;
                    if (flags & 2)
                        d -= std::min(a, b);
                    if (d < dist[i]) {
                        bins[i].clear();
                        dist[i] = d;
                    }
                    if (d == dist[i])
                        bins[i].insert(raw[t][j]);
                }
        for (int i = 0; i < N; ++i)
            if (bins[i].size())
                out[t][i] =
                    *std::next(bins[i].begin(), (int(bins[i].size()) - 1 + flags / 4) / 2);
    }
"""

HISTORY = """
From frame 1 onward, reproject each pixel to the previous resolved frame
at (x+raw[p]%3-1,y) (under bit 2 also move down one row, wrapping both axes
under this bit only). Outside means no change. Clamp history to current
raw 3x3 min and max, ignoring out-of-bounds neighbors. Blend current raw
and clamped history with weights 3:1 (bit 4: 1:3).
"""
HISTORY_A = r"""
    for (int t = 1; t < n; ++t)
        for (int i = 0; i < N; ++i) {
            int x = i % W, y = i / W, u = x + raw[t][i] % 3 - 1, v = y;
            if (flags & 2) {
                u = (u + W) % W;
                v = (v + 1) % H;
            }
            if (u < 0 || u >= W)
                continue;
            int a = 255, b = 0;
            for (int j = 0; j < N; ++j)
                if (std::abs(x - j % W) <= 1 && std::abs(y - j / W) <= 1) {
                    a = std::min(a, raw[t][j]);
                    b = std::max(b, raw[t][j]);
                }
            int w = (flags & 4) ? 3 : 1;
            out[t][i] =
                ((4 - w) * raw[t][i] + w * std::clamp(out[t - 1][v * W + u], a, b)) / 4;
        }
"""
HISTORY_B = r"""
    for (int t = 1; t < n; ++t)
        for (int y = 0; y < H; ++y)
            for (int x = 0; x < W; ++x) {
                int i = y * W + x, c = raw[t][i], s = x + c % 3 - 1;
                if (!(flags & 2) && (s < 0 || s >= W))
                    continue;
                std::vector<int> box;
                for (int r = std::max(0, y - 1); r <= std::min(H - 1, y + 1); ++r)
                    for (int q = std::max(0, x - 1); q <= std::min(W - 1, x + 1); ++q)
                        box.push_back(raw[t][r * W + q]);
                std::sort(box.begin(), box.end());
                int h = out[t - 1][(s + W) % W + W * ((y + ((flags / 2) % 2)) % H)];
                h = std::max(box.front(), std::min(h, box.back()));
                out[t][i] = (flags >= 4 ? 3 * h + c : h + 3 * c) / 4;
            }
"""

BORDER = """
Classify raw>=128 as foreground. Border pixels have an in-bounds four-neighbor
of opposite class (eight-neighbor under bit 2). Emit 128 plus squared Euclidean
distance to nearest border for foreground, 128 minus it for background,
saturating to [0,255]. Cap distance at 100 (bit 4: 3), including no-border case.
"""
BORDER_A = r"""
    for (int t = 0; t < n; ++t) {
        std::vector<int> edge;
        for (int i = 0; i < N; ++i)
            for (int j = 0; j < N; ++j) {
                int x = i % W - j % W, y = i / W - j / W;
                if (x * x + y * y <= ((flags & 2) ? 2 : 1) &&
                    (raw[t][i] >= 128) != (raw[t][j] >= 128)) {
                    edge.push_back(i);
                    break;
                }
            }
        for (int i = 0; i < N; ++i) {
            int d = (flags & 4) ? 3 : 100;
            for (int k : edge) {
                int x = i % W - k % W, y = i / W - k / W;
                d = std::min(d, x * x + y * y);
            }
            out[t][i] = 128 + (raw[t][i] >= 128 ? d : -d);
        }
    }
"""
BORDER_B = r"""
    for (int t = 0; t < n; ++t) {
        Image d;
        d.fill(flags >= 4 ? 3 : 100);
        for (int p = 0; p < N; ++p) {
            for (int a = -1; a <= 1; ++a)
                for (int b = -1; b <= 1; ++b) {
                    if (a * b && !(flags & 2))
                        continue;
                    int x = p % W + a, y = p / W + b;
                    if (x >= 0 && y >= 0 && x < W && y < H &&
                        raw[t][p] / 128 != raw[t][y * W + x] / 128)
                        d[p] = 0;
                }
        }
        for (int step : {1, W}) {
            Image prev = d;
            int length = step == 1 ? W : H;
            for (int p = 0; p < N; ++p)
                for (int j = 0; j < length; ++j) {
                    int k = j - (p / step) % length;
                    d[p] = std::min(d[p], prev[p + k * step] + k * k);
                }
        }
        for (int p = 0; p < N; ++p)
            out[t][p] = 128 + (2 * (raw[t][p] / 128) - 1) * d[p];
    }
"""

BLOOM = """
Each raw pixel is an emitter. Its intensity decays by 13 per orthogonal step
(under bit 2 allow diagonal steps costing 17 as well). At each destination
take the maximum surviving intensity including self. Under bit 4 also permit
a step from the same pixel in the preceding frame at cost 9. Take any number
of legal steps, including after a temporal step.
"""
BLOOM_A = r"""
    for (int t = 0; t < n; ++t) {
        std::priority_queue<std::pair<int, int>> q;
        for (int p = 0; p < N; ++p) {
            if (t && (flags & 4))
                out[t][p] = std::max(out[t][p], out[t - 1][p] - 9);
            q.emplace(out[t][p], p);
        }
        while (!q.empty()) {
            auto [v, p] = q.top();
            q.pop();
            if (out[t][p] != v)
                continue;
            for (int a = -1; a <= 1; ++a)
                for (int b = -1; b <= 1; ++b) {
                    int x = p % W + a, y = p / W + b;
                    if (x < 0 || x >= W || y < 0 || y >= H || (a * b && !(flags & 2)))
                        continue;
                    int j = x + y * W, w = v - (a * b ? 17 : 13);
                    if (w > out[t][j]) {
                        out[t][j] = w;
                        q.emplace(w, j);
                    }
                }
        }
    }
"""
BLOOM_B = r"""
    for (int t = 0; t < n; ++t)
        for (int i = 0; i < N; ++i) {
            if (t && flags >= 4)
                out[t][i] = std::max(out[t][i], out[t - 1][i] - 9);
            for (int j = 0; j < N; ++j) {
                int a = std::abs(i % W - j % W), b = std::abs(i / W - j / W);
                int d = (a + b) * 13 - ((flags & 2) ? 9 * std::min(a, b) : 0);
                out[t][i] = std::max(out[t][i], raw[t][j] - d);
            }
        }
"""

DIFFUSE = """
Process rows left to right, reversing odd rows under bit 2. Add accumulated
error to raw and clamp to [0,255]. Quantize to nearest multiple of 85
(51 under bit 4). Send signed (clamped minus quantized) error multiplied
by 7/16 to the next pixel, and 3/16,5/16,1/16 respectively to the row
below one step back, directly below, one step forward. Truncate each share
toward zero. Drop shares outside the image. Reset errors between frames.
"""
DIFFUSE_A = r"""
    for (int t = 0; t < n; ++t)
        for (int y = 0; y < H; ++y) {
            int d = (flags & 2) && (y % 2) ? -1 : 1, step = (flags & 4) ? 51 : 85;
            for (int j = 0; j < W; ++j) {
                int x = d == 1 ? j : W - 1 - j, p = x + y * W;
                int v = std::clamp(out[t][p], 0, 255);
                out[t][p] = ((v + step / 2) / step) * step;
                auto scatter = [&](int a, int b, int w) {
                    if (a >= 0 && a < W && b < H)
                        out[t][a + b * W] += (v - out[t][p]) * w / 16;
                };
                scatter(x + d, y, 7);
                scatter(x - d, y + 1, 3);
                scatter(x, y + 1, 5);
                scatter(x + d, y + 1, 1);
            }
        }
"""
DIFFUSE_B = r"""
    for (int t = 0; t < n; ++t) {
        Image error{};
        int stride = flags >= 4 ? 51 : 85;
        for (int i = 0; i < N; ++i) {
            int y = i / W, d = flags & 2 && y % 2 ? -1 : 1, x = d < 0 ? W - 1 - i % W : i % W,
                p = y * W + x;
            int c = raw[t][p];
            if (i % W)
                c += 7 * error[p - d] / 16;
            if (y) {
                int prev = flags & 2 ? -d : d;
                for (int j = -1; j <= 1; ++j)
                    if (x + j >= 0 && x + j < W)
                        c += error[p - W + j] * (j == 0 ? 5 : j == prev ? 3 : 1) / 16;
            }
            c = std::max(0, std::min(255, c));
            int a = 0;
            for (int k = stride; k <= 255; k += stride)
                if (std::abs(k - c) < std::abs(a - c))
                    a = k;
            out[t][p] = a;
            error[p] = c - a;
        }
    }
"""

PEEL = """
Group nonzero pixels by four-connectivity (eight under bit 2). For each
component find the maximum raw c. Compute shortest distances inside it to
any pixel with that maximum. Emit max(0,c-11*distance) or under bit 4
max(0,raw[p]-11*distance). All allowed steps cost one. Leave zeros alone.
"""
PEEL_A = r"""
    for (int t = 0; t < n; ++t) {
        Image seen{}, d{};
        auto near = [&](int i, int j) {
            int x = i % W - j % W, y = i / W - j / W;
            return x * x + y * y <= ((flags & 2) ? 2 : 1) && raw[t][j];
        };
        for (int i = 0; i < N; ++i)
            if (!seen[i] && raw[t][i]) {
                std::vector<int> comp{i};
                seen[i] = 1;
                int peak = 0;
                for (size_t h = 0; h < comp.size(); ++h) {
                    peak = std::max(peak, raw[t][comp[h]]);
                    for (int j = 0; j < N; ++j)
                        if (!seen[j] && near(comp[h], j)) {
                            comp.push_back(j);
                            seen[j] = 1;
                        }
                }
                std::queue<int> q;
                for (int j : comp) {
                    d[j] = N;
                    if (raw[t][j] == peak) {
                        d[j] = 0;
                        q.push(j);
                    }
                }
                while (!q.empty()) {
                    int u = q.front();
                    q.pop();
                    for (int j : comp)
                        if (near(u, j) && d[j] > d[u] + 1) {
                            d[j] = d[u] + 1;
                            q.push(j);
                        }
                }
                for (int j : comp)
                    out[t][j] = std::max(0, ((flags & 4) ? raw[t][j] : peak) - 11 * d[j]);
            }
    }
"""
PEEL_B = r"""
    for (int t = 0; t < n; ++t) {
        std::array<std::pair<int, int>, N> rank{};
        for (int p = 0; p < N; ++p)
            rank[p] = {raw[t][p], 0};
        bool changed = true;
        while (changed) {
            changed = false;
            for (int p = 0; p < N; ++p)
                if (raw[t][p]) {
                    for (int i = -1; i <= 1; ++i)
                        for (int j = -1; j <= 1; ++j) {
                            int x = p % W + i, y = p / W + j;
                            if ((i * j && !(flags & 2)) || x < 0 || y < 0 || x >= W || y >= H)
                                continue;
                            auto cand = rank[x + W * y];
                            --cand.second;
                            if (cand > rank[p]) {
                                rank[p] = cand;
                                changed = true;
                            }
                        }
                }
        }
        for (int p = 0; p < N; ++p)
            out[t][p] =
                std::max(0, (flags >= 4 ? raw[t][p] : rank[p].first) + 11 * rank[p].second);
    }
"""

EXPOSURE = """
For each pixel gather a histogram of the current and preceding two raw frames
(preceding four under bit 2), using only available frames. Include the clipped
3x3 neighborhood of that pixel from each frame. Each observation has weight
one, except current frame observations get weight three under bit 4. Let
L and U be weighted ranks ceil(total/5) and ceil(4*total/5), one-based.
For U>L emit 255*(clamp(raw,L,U)-L)/(U-L), else keep raw.
"""
EXPOSURE_A = r"""
    for (int t = 0; t < n; ++t)
        for (int i = 0; i < N; ++i) {
            int bins[256]{}, sum = 0;
            for (int k = std::max(0, t - ((flags & 2) ? 4 : 2)); k <= t; ++k) {
                int w = (flags & 4) && k == t ? 3 : 1;
                for (int j = 0; j < N; ++j)
                    if (std::abs(i % W - j % W) <= 1 && std::abs(i / W - j / W) <= 1) {
                        bins[raw[k][j]] += w;
                        sum += w;
                    }
            }
            auto quantile = [&](int r) {
                int v = 0;
                while (r > bins[v])
                    r -= bins[v++];
                return v;
            };
            int a = quantile((sum + 4) / 5), b = quantile((4 * sum + 4) / 5);
            if (a < b)
                out[t][i] = 255 * (std::clamp(raw[t][i], a, b) - a) / (b - a);
        }
"""
EXPOSURE_B = r"""
    for (int t = 0; t < n; ++t)
        for (int i = 0; i < N; ++i) {
            std::vector<int> samples;
            for (int y = std::max(0, i / W - 1); y <= std::min(H - 1, i / W + 1); ++y)
                for (int x = std::max(0, i % W - 1); x <= std::min(W - 1, i % W + 1); ++x)
                    for (int k = t; k >= 0 && k >= t - 2 - (flags & 2); --k)
                        samples.insert(samples.end(), 1 + 2 * (flags >= 4 && k == t),
                                       raw[k][y * W + x]);
            std::sort(samples.begin(), samples.end());
            int low = samples[(samples.size() - 1) / 5],
                high = samples[(4 * samples.size() - 1) / 5];
            if (high > low)
                out[t][i] = std::clamp(255 * (raw[t][i] - low) / (high - low), 0, 255);
        }
"""

SEAM = """
Find the minimum cost vertical seam from top to bottom through each pixel.
Move at most one column per row (under bit 2 wrap horizontally). Charge
raw at every visited pixel plus 9 per diagonal step (bit 4: 31).
Emit the constrained minimum minus the unconstrained minimum at each pixel.
"""
SEAM_A = r"""
    for (int t = 0; t < n; ++t) {
        auto sweep = [&](int sign) {
            Image d = raw[t];
            for (int k = 1; k < H; ++k)
                for (int x = 0; x < W; ++x) {
                    int i = (sign > 0 ? k : H - 1 - k) * W + x, best = d[i - sign * W];
                    for (int j : {-1, 1}) {
                        if (!(flags & 2) && (x + j < 0 || x + j >= W))
                            continue;
                        best = std::min(best, d[i - x + (x + j + W) % W - sign * W] +
                                                  ((flags & 4) ? 31 : 9));
                    }
                    d[i] += best;
                }
            return d;
        };
        Image a = sweep(1), b = sweep(-1);
        int m = *std::min_element(b.begin(), b.begin() + W);
        for (int i = 0; i < N; ++i)
            out[t][i] = a[i] + b[i] - raw[t][i] - m;
    }
"""
SEAM_B = r"""
    for (int t = 0; t < n; ++t) {
        for (int p = 0; p < N; ++p) {
            std::array<int, W> dp{};
            for (int y = 0; y < H; ++y) {
                auto next = dp;
                for (int i = 0; i < W; ++i) {
                    int best = 99999;
                    for (int j = 0; j < W; ++j)
                        if (std::abs(i - j) <= 1 || ((flags & 2) && std::abs(i - j) == W - 1))
                            best = std::min(best, dp[j] + (i == j ? 0 : flags >= 4 ? 31 : 9));
                    next[i] = p / W == y && p % W != i ? 99999 : best + raw[t][y * W + i];
                }
                dp = next;
            }
            out[t][p] = *std::min_element(dp.begin(), dp.end());
        }
        int m = *std::min_element(out[t].begin(), out[t].end());
        for (int &v : out[t])
            v -= m;
    }
"""


def jobs():
    scenes = [
        (
            "Depth-gated splat reconstruction",
            "splat rasterization",
            "median hole filling",
            SPLAT,
            SPLAT_A,
            SPLAT_B,
            GATHER,
            GATHER_A,
            GATHER_B,
        ),
        (
            "Relief mapping with temporal rejection",
            "height field rays",
            "history clamping",
            PARALLAX,
            PARALLAX_A,
            PARALLAX_B,
            HISTORY,
            HISTORY_A,
            HISTORY_B,
        ),
        (
            "Winding stencil distance field",
            "path winding",
            "signed distance transform",
            WIND,
            WIND_A,
            WIND_B,
            BORDER,
            BORDER_A,
            BORDER_B,
        ),
        (
            "Layered fog and persistent glow",
            "volume attenuation",
            "space-time propagation",
            FOG,
            FOG_A,
            FOG_B,
            BLOOM,
            BLOOM_A,
            BLOOM_B,
        ),
        (
            "Cube lookup and panel quantization",
            "cubemap coordinates",
            "error diffusion",
            CUBE,
            CUBE_A,
            CUBE_B,
            DIFFUSE,
            DIFFUSE_A,
            DIFFUSE_B,
        ),
        (
            "Stroke islands and geodesic falloff",
            "capsule coverage",
            "multi-source traversal",
            STROKE,
            STROKE_A,
            STROKE_B,
            PEEL,
            PEEL_A,
            PEEL_B,
        ),
        (
            "Fractional mip samples and local exposure",
            "trilinear sampling",
            "weighted histograms",
            MIP,
            MIP_A,
            MIP_B,
            EXPOSURE,
            EXPOSURE_A,
            EXPOSURE_B,
        ),
        (
            "Horizon occlusion and panorama seams",
            "screen-space occlusion",
            "path min-marginals",
            DEPTH,
            DEPTH_A,
            DEPTH_B,
            SEAM,
            SEAM_A,
            SEAM_B,
        ),
    ]

    def files(render, resolve):
        head = '#pragma once\n#include "scene.hpp"\n'
        return {
            "render.hpp": head
            + "inline Image render(const Scene& s, int flags) {\n    Image out{};\n"
            + render
            + "\n    return out;\n}",
            "resolve.hpp": head
            + "inline Film resolve(const Film& raw, int flags) {\n    Film out=raw;\n    int n=int(raw.size());\n"
            + resolve
            + "\n    return out;\n}",
        }

    for name, a, b, spec, r1, r2, post, f1, f2 in scenes:
        yield Workload(
            name,
            "Render the scene, then resolve the sequence.",
            (a, b, "integer geometry"),
            "Images are row-major. Pixel p=x+W*y has center P=(4*x+2,4*y+2). "
            "Use exact comparisons. Floor nonnegative divisions. First render each scene.\n"
            + spec
            + "\nResolve raw frames independently unless stated. All reads are from raw unless specified.\n"
            + post,
            {"scene.hpp": SDK, "main.cpp": DRIVER},
            files("", ""),
            files(r1, f1),
            files(r2, f2),
            15,
            (
                ("render.hpp", "flags & 1", "0"),
                ("resolve.hpp", "flags & 2", "0"),
                ("resolve.hpp", "flags & 4", "0"),
            ),
        )
