"""Geometry and rendering tasks with separate data models and exact integer rules."""

from domains.scenarios import scenario

SDK = r"""
#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <functional>
#include <tuple>
#include <vector>
#include <stdexcept>
#include <cstdlib>
using Vec = std::vector<int>;
using Frame = std::array<int, 256>;
using Film = std::vector<Frame>;
inline int at(int x, int y) {
    return 16 * y + x;
}
"""

DRIVER = r"""
#include "types.hpp"
#include "sdk.hpp"
#include "service.hpp"
Row solve(const Row &args) {
    unsigned seed = args[0];
    int n = args[1], flags = args[2];
    if (!n)
        return {0};
    auto pick = [&](int limit) {
        seed = 1664525u * seed + 1013904223u;
        return int((seed >> 8) % limit);
    };
    Vec out;
    for (int i = 0; i < n; ++i) {
        /*frame*/
    }
    long long a = 0, b = 0;
    for (int v : out) {
        a = (a * 65537 + v + 1000000007) % 1000000007;
        b = (b * 193 + v + 1000000009) % 1000000009;
    }
    return {double(out.size()), double(a), double(b)};
}
"""
BOX = r"""
struct Ray {
    int x, y, u, v;
};
struct Node {
    int x, y, r, b, nearZ, farZ, color, opacity;
};
class Tree {
    std::array<Node, 8192> tree{};
    int reads = 0;
    template <class F> void build(int k, int x, int y, int w, int h, F &pick) {
        if (k >= 4096) {
            int z = pick(64);
            tree[k] = {x + pick(6), y + pick(6), x + 10 + pick(6), y + 10 + pick(6),
                       z,           z,           1 + pick(255),    1 + pick(255)};
            return;
        }
        int dx = w >= h ? w / 2 : 0, dy = w < h ? h / 2 : 0;
        build(2 * k, x, y, w - dx, h - dy, pick);
        build(2 * k + 1, x + dx, y + dy, w - dx, h - dy, pick);
        const auto &p = tree[k * 2], &q = tree[k * 2 + 1];
        tree[k] = {std::min(p.x, q.x),
                   std::min(p.y, q.y),
                   std::max(p.r, q.r),
                   std::max(p.b, q.b),
                   std::min(p.nearZ, q.nearZ),
                   std::max(p.farZ, q.farZ),
                   0,
                   0};
    }

  public:
    Tree(const Tree &) = delete;
    Tree &operator=(const Tree &) = delete;
    template <class F> explicit Tree(F &pick) { build(1, 0, 0, 1024, 1024, pick); }
    Node read(int k) {
        if (k < 1 || k >= 8192 || ++reads > 1024)
            throw std::out_of_range("node access");
        return tree[k];
    }
};
"""
RAY = """
Implement render(Tree&,const std::vector<Ray>&,int flags). Access the
hierarchy only via read. Root 1 has children 2k,2k+1 below index 4096.
Leaves 4096..8191 are XY rectangles at depth nearZ=farZ. Internal nodes
bound descendants. All bounds are inclusive. At most 1024 reads TOTAL
per tree across all five rays. Ray (x,y,u,v) is (x+u*t,y+v*t,t) for
integer t=0..63. For each ray collect all intersected leaves, ignoring
opacity below 128 under mask 3. Sort by increasing depth, decreasing
under mask 5, then increasing leaf index. Start transmission T=255,
light L=0. At each hit let a=floor(T*opacity/255) (nearest under mask 6).
Accumulate L+=a*color and T-=a. Emit hit count even if opaque, first
leaf index (0 for none), T and L for each ray in order.
"""
RAY_TEST = r"""
    Tree scene(pick);
    std::vector<Ray> rays;
    for (int j = 0; j < 5; j++)
        rays.push_back({pick(1024), pick(1024), pick(3) - 1, pick(3) - 1});
    auto row = render(scene, rays, flags);
    out.insert(out.end(), row.begin(), row.end());
"""
RAY_STUB = r"""
inline Vec render(Tree &, const std::vector<Ray> &, int) {
    return {};
}
"""
RAY_A = r"""
inline Vec render(Tree &tree, const std::vector<Ray> &rays, int flags) {
    Vec out;
    for (auto p : rays) {
        std::vector<std::tuple<int, int, int, int>> hits;
        Vec stack{1};
        while (!stack.empty()) {
            int k = stack.back();
            stack.pop_back();
            Node q = tree.read(k);
            int a = q.nearZ, b = q.farZ;
            auto slab = [&](int x, int u, int l, int r) {
                if (!u)
                    return x >= l && x <= r;
                a = std::max(a, u > 0 ? l - x : x - r);
                b = std::min(b, u > 0 ? r - x : x - l);
                return a <= b;
            };
            if (!slab(p.x, p.u, q.x, q.r) || !slab(p.y, p.v, q.y, q.b))
                continue;
            if (k < 4096) {
                stack.push_back(k * 2);
                stack.push_back(k * 2 + 1);
                continue;
            }
            if ((flags & 3) == 3 && q.opacity < 128)
                continue;
            hits.emplace_back((flags & 5) == 5 ? -a : a, k, q.opacity, q.color);
        }
        std::sort(hits.begin(), hits.end());
        int T = 255, L = 0;
        for (auto [z, k, o, c] : hits) {
            int a = (T * o + ((flags & 6) == 6 ? 127 : 0)) / 255;
            T -= a;
            L += a * c;
        }
        out.insert(out.end(),
                   {int(hits.size()), hits.empty() ? 0 : std::get<1>(hits[0]), T, L});
    }
    return out;
}
"""
RAY_B = r"""
inline Vec render(Tree &tree, const std::vector<Ray> &rays, int flags) {
    std::array<std::vector<std::pair<int, Node>>, 5> all;
    std::function<void(int)> visit = [&](int k) {
        auto box = tree.read(k);
        bool descend = false;
        for (int j = 0; j < 5; j++) {
            auto r = rays[j];
            for (int z = box.nearZ; z <= box.farZ; z++) {
                int u = r.x + r.u * z, v = r.y + r.v * z;
                if (u < box.x || u > box.r || v < box.y || v > box.b)
                    continue;
                if (k < 4096)
                    descend = true;
                else if ((flags & 3) != 3 || box.opacity >= 128)
                    all[j].emplace_back(k, box);
                break;
            }
        }
        if (descend) {
            visit(k * 2);
            visit(k * 2 + 1);
        }
    };
    visit(1);
    Vec out;
    for (auto &hits : all) {
        std::stable_sort(hits.begin(), hits.end(), [&](auto a, auto b) {
            return (flags & 5) == 5 ? a.second.nearZ > b.second.nearZ
                                    : a.second.nearZ < b.second.nearZ;
        });
        int left = 255, energy = 0;
        for (auto &entry : hits) {
            auto h = entry.second;
            int n = (left * h.opacity * 2 + ((flags & 6) == 6 ? 255 : 0)) / 510;
            energy += h.color * n;
            left -= n;
        }
        out.insert(out.end(),
                   {int(hits.size()), hits.empty() ? 0 : hits.front().first, left, energy});
    }
    return out;
}
"""

VERTEX = r"""
struct Vertex {
    int x, y, z, c, q;
};
using Tri = std::array<Vertex, 3>;
"""
RASTER = """
Implement render(const std::vector<Tri>&,int flags) on 16x16 pixels,
y down. Pixel (x,y) has samples at (4*x+i,4*y+j) for i,j in {1,3}.
For each triangle compute signed area cross(B-A,C-A). Discard zero
and under mask 3 also discard negative, else normalize negatives by
swapping the last two vertices. A directed edge U->V accepts P iff
cross(V-U,P-U)>0, or zero and (dy<0 or dy==0 and dx>0).
At covered samples use the three opposite edge cross products as weights.
Depth is weighted mean z, color is weighted mean c with each weight
multiplied by its vertex q (reciprocal w). Mask 5 also applies q for
depth. Floor each mean before testing. Smallest depth wins, ties favor
earlier input triangle (later with mask 6). For each pixel emit number
of covered samples, sum of winning colors and sum of winning triangle
IDs (1-based), row-major. Background contributes zeros.
"""
RASTER_TEST = r"""
    std::vector<Tri> tris = {{{{0, 0, 18, 37, 2}, {64, 0, 18, 205, 4}, {0, 64, 18, 92, 3}}},
                             {{{0, 64, 18, 54, 1}, {64, 0, 18, 99, 3}, {64, 64, 18, 8, 2}}}};
    for (int k = 0; k < 15; k++) {
        Tri t;
        for (auto &p : t)
            p = {pick(84) - 10, pick(84) - 10, pick(29), pick(256), pick(12) + 1};
        tris.push_back(t);
    }
    tris.push_back(tris[0]);
    auto row = render(tris, flags);
    out.insert(out.end(), row.begin(), row.end());
"""
RASTER_STUB = r"""
inline Vec render(const std::vector<Tri> &, int) {
    return {};
}
"""
RASTER_A = r"""
inline Vec render(const std::vector<Tri> &tris, int flags) {
    Vec out;
    for (int y = 0; y < 16; y++)
        for (int x = 0; x < 16; x++) {
            int count = 0, color = 0, ids = 0;
            for (int j : {1, 3})
                for (int i : {1, 3}) {
                    int z = 100, id = 0, c = 0;
                    for (int k = 0; k < int(tris.size()); k++) {
                        auto t = tris[k];
                        auto edge = [](Vertex u, Vertex v, int x0, int y0) {
                            return (v.x - u.x) * (y0 - u.y) - (v.y - u.y) * (x0 - u.x);
                        };
                        int area = edge(t[0], t[1], t[2].x, t[2].y);
                        if (!area || (area < 0 && (flags & 3) == 3))
                            continue;
                        if (area < 0)
                            std::swap(t[1], t[2]);
                        int zn = 0, zd = 0, cn = 0, cd = 0;
                        bool ok = true;
                        for (int r = 0; r < 3; r++) {
                            auto a = t[(r + 1) % 3], b = t[(r + 2) % 3];
                            int w = edge(a, b, x * 4 + i, y * 4 + j);
                            if (w < 0 || (!w && !(b.y < a.y || (b.y == a.y && b.x > a.x)))) {
                                ok = false;
                                break;
                            }
                            int d = (flags & 5) == 5 ? w * t[r].q : w;
                            zn += d * t[r].z;
                            zd += d;
                            cn += w * t[r].q * t[r].c;
                            cd += w * t[r].q;
                        }
                        if (ok && (zn / zd < z || ((flags & 6) == 6 && zn / zd == z))) {
                            id = k + 1;
                            z = zn / zd;
                            c = cn / cd;
                        }
                    }
                    count += id > 0;
                    color += c;
                    ids += id;
                }
            out.insert(out.end(), {count, color, ids});
        }
    return out;
}
"""
RASTER_B = r"""
inline Vec render(const std::vector<Tri> &tris, int flags) {
    std::array<int, 1024> depth, owner{}, shade{};
    depth.fill(1000);
    int id = 0;
    for (auto t : tris) {
        ++id;
        int a[3], b[3], c[3];
        for (int k = 0; k < 3; k++) {
            auto u = t[(k + 1) % 3], v = t[(k + 2) % 3];
            a[k] = u.y - v.y;
            b[k] = v.x - u.x;
            c[k] = u.x * v.y - v.x * u.y;
        }
        int det = a[0] * t[0].x + b[0] * t[0].y + c[0];
        if (!det || ((flags & 3) == 3 && det < 0))
            continue;
        int s = det < 0 ? -1 : 1;
        for (int y = 0; y < 32; y++)
            for (int x = 0; x < 32; x++) {
                int idx = 32 * y + x;
                int vals[3] = {}, sum = 0;
                bool inside = true;
                for (int k = 0; k < 3; k++) {
                    int w = s * (a[k] * (2 * x + 1) + b[k] * (2 * y + 1) + c[k]);
                    if (w < 0 || (!w && (s * a[k] < 0 || (!a[k] && s * b[k] <= 0)))) {
                        inside = false;
                        break;
                    }
                    vals[0] += t[k].z * w;
                    vals[1] += t[k].q * t[k].z * w;
                    vals[2] += t[k].c * t[k].q * w;
                    sum += t[k].q * w;
                }
                if (!inside)
                    continue;
                int d = (flags & 5) == 5 ? vals[1] / sum : vals[0] / std::abs(det);
                if (d > depth[idx] || (d == depth[idx] && (flags & 6) != 6))
                    continue;
                depth[idx] = d;
                owner[idx] = id;
                shade[idx] = vals[2] / sum;
            }
    }
    Vec out(768);
    for (int i = 0; i < 1024; i++) {
        int k = 3 * ((i / 64) * 16 + (i % 32) / 2);
        out[k] += owner[i] != 0;
        out[k + 1] += shade[i];
        out[k + 2] += owner[i];
    }
    return out;
}
"""

SHADOW = """
Implement render(const Film& maps,const Frame& depth,int flags).
For each pixel with value z select cascade k=0 for z<80, 1 for z<160
otherwise 2. Its center in cascade j is floor((x+8*(2^j-1))/2^j)
and likewise y. Sample the 5x5 offsets around that center. Outside taps
clamp each coordinate, or wrap under mask 3. A blocker has map value
strictly below z-2-j. With no blockers visibility is 255. Otherwise let
m be floor of the mean of all blocker taps, counting repeated taps.
Use radius min(3,1+floor((z-m)/48)) to filter taps. Visibility equals
floor(255*lit weight / total weight), counting non-blockers as lit.
Weights are 1, or under mask 5 (r+1-|dx|)*(r+1-|dy|).
For k<2 let t=80*(k+1), w=12 (24 under mask 6). In [t-w,t) blend
visibility from k and k+1 with weights t-z and z-t+w divided by w,
flooring. Emit per pixel the blocker count in k and blended visibility
(or k visibility outside blends), row-major.
"""
SHADOW_CLARIFIED = """
Implement render(const Film& maps,const Frame& depth,int flags).
For each pixel with value z select cascade k=0 for z<80, 1 for z<160
otherwise 2. Evaluate each needed cascade j independently. Its center is
floor((x+8*(2^j-1))/2^j) and likewise for y. In both steps below, add
offsets to this center, clamp each coordinate (wrap under mask 3) and
count repeated taps separately. A blocker has map value strictly below
z-2-j. Every other tap is lit.

1. Search the 5x5 square (dx,dy each from -2 through 2) for the blocker
count and floor mean m of the blocker values. If the count is zero use
visibility 255 and skip the filter for this cascade.
2. Let r=min(3,1+floor((z-m)/48)). Filter the full square with dx and dy
each from -r through r, including corners. At r=3 this uses 49 taps,
including the outer ring beyond the search square. Weights are 1, or
under mask 5 (r+1-|dx|)*(r+1-|dy|), using the original offsets.
Visibility is floor(255*lit weight / total weight) over the filter square.

For k<2 let t=80*(k+1), w=12 (24 under mask 6). In [t-w,t) blend
visibility from k and k+1 with weights t-z and z-t+w divided by w,
flooring. Emit per pixel the blocker count in k and blended visibility
(or k visibility outside blends), row-major.
"""
SHADOW_TEST = r"""
    Film maps(3);
    for (auto &a : maps)
        for (int &p : a)
            p = pick(256);
    Frame depth;
    for (int &d : depth)
        d = pick(256);
    auto row = render(maps, depth, flags);
    out.insert(out.end(), row.begin(), row.end());
"""
SHADOW_STUB = r"""
inline Vec render(const Film &, const Frame &, int) {
    return {};
}
"""
SHADOW_A = r"""
inline Vec render(const Film &maps, const Frame &depth, int flags) {
    Vec out;
    for (int y = 0; y < 16; y++)
        for (int x = 0; x < 16; x++) {
            int z = depth[at(x, y)], k = std::min(2, z / 80);
            auto evaluate = [&](int j) {
                auto pos = [&](int u, int delta) {
                    int p = 8 + ((u - 8 + 16) >> j) - (16 >> j) + delta;
                    return (flags & 3) == 3 ? (p + 16) % 16 : std::clamp(p, 0, 15);
                };
                auto tap = [&](int i, int l) { return maps[j][at(pos(x, i), pos(y, l))]; };
                int count = 0, sum = 0;
                for (int i = -2; i <= 2; ++i)
                    for (int l = -2; l <= 2; ++l) {
                        int v = tap(i, l);
                        if (v < z - 2 - j) {
                            count++;
                            sum += v;
                        }
                    }
                if (!count)
                    return std::pair{0, 255};
                int r = std::min(3, 1 + (z - sum / count) / 48), lit = 0, total = 0;
                for (int i = -r; i <= r; ++i)
                    for (int l = -r; l <= r; ++l) {
                        int w = (flags & 5) == 5
                                    ? (r + 1 - std::abs(i)) * (r + 1 - std::abs(l))
                                    : 1;
                        total += w;
                        if (tap(i, l) >= z - 2 - j)
                            lit += w;
                    }
                return std::pair{count, lit * 255 / total};
            };
            auto [c, v] = evaluate(k);
            int w = (flags & 6) == 6 ? 24 : 12, d = 80 * (k + 1) - z;
            if (k < 2 && d <= w)
                v = (d * v + (w - d) * evaluate(k + 1).second) / w;
            out.push_back(c);
            out.push_back(v);
        }
    return out;
}
"""
SHADOW_B = r"""
inline Vec render(const Film &maps, const Frame &depth, int flags) {
    Vec out;
    for (int p = 0; p < 256; p++) {
        int z = depth[p], a = z < 80 ? 0 : z < 160 ? 1 : 2;
        int width = (flags & 6) == 6 ? 24 : 12;
        int mix = a == 2 ? 0 : std::max(0, z + width - 80 * (a + 1));
        int value = 0;
        for (int j = a; j <= a + int(mix > 0); j++) {
            auto address = [&](int c, int d) {
                int s = 1 << j, h = (c + 8 * (s - 1)) / s + d;
                if ((flags & 3) == 3)
                    return h & 15;
                return std::max(0, std::min(h, 15));
            };
            int weights[4]{}, hits[4]{}, num = 0, avg = 0;
            for (int i = 0; i < 49; i++) {
                int u = i % 7 - 3, v = i / 7 - 3;
                int h = maps[j][at(address(p % 16, u), address(p / 16, v))],
                    r = std::max(std::abs(u), std::abs(v));
                bool blocked = h + 2 + j < z;
                if (blocked && r <= 2) {
                    num++;
                    avg += h;
                }
                for (int k = std::max(r, 1); k <= 3; k++) {
                    int w =
                        (flags & 5) == 5 ? (k + 1 - std::abs(u)) * (k + 1 - std::abs(v)) : 1;
                    weights[k] += w;
                    hits[k] += blocked * w;
                }
            }
            int f = num ? std::min(3, 1 + (z - avg / num) / 48) : 1;
            int vis = 255 * (weights[f] - hits[f]) / weights[f];
            if (a == j)
                out.push_back(num);
            value += vis * (a == j ? width - mix : mix);
        }
        out.push_back(value / width);
    }
    return out;
}
"""

BLOOM = """
Implement render(const Film& light,const Film& depth,int flags).
Emit per frame in order, per pixel row-major, the stabilized value,
history age and final bloom result. History starts empty. For current
light L reproject previous stabilized history with displacement
(L%7-3,(L/7)%7-3) in quarter pixels, added to the current position.
Use the four bilinear weights in integer sixteenths. Ignore zero weight
and outside taps. Discard taps whose previous raw depth differs from
current by more than 40 (80 with mask 3). If surviving weight <8, use
L and age 1. Otherwise floor the normalized weighted sample, clamp to
the current raw light range in the clipped 3x3 neighborhood (5x5 with
mask 5), and set age to min(8,1+minimum surviving age). Stabilized value
is floor((L+(age-1)*clamped)/age). Extract max(0,stabilized-128), blur
horizontally then vertically with kernel [1,4,6,4,1]/16 clamping sample
coordinates to edges. Floor after each pass, or under mask 6 round each
pass to nearest with halves up. Add to stabilized, saturating at 255.
Never feed bloom back. Driver supplies five frames per call.
"""
BLOOM_TEST = r"""
    Film light(5), depth(5);
    for (auto &a : light)
        for (int &p : a)
            p = pick(256);
    for (auto &a : depth)
        for (int &p : a)
            p = pick(256);
    auto row = render(light, depth, flags);
    out.insert(out.end(), row.begin(), row.end());
"""
BLOOM_STUB = r"""
inline Vec render(const Film &, const Film &, int) {
    return {};
}
"""
BLOOM_A = r"""
inline Vec render(const Film &light, const Film &depth, int flags) {
    Vec out;
    Frame old{}, age{};
    int limit = (flags & 3) == 3 ? 80 : 40, r = (flags & 5) == 5 ? 2 : 1,
        rounding = (flags & 6) == 6 ? 8 : 0;
    for (int t = 0; t < 5; t++) {
        Frame now{}, next{}, bright{};
        for (int p = 0; p < 256; p++) {
            int x = p % 16, y = p / 16, L = light[t][p], u = 4 * x + L % 7 - 3,
                v = 4 * y + (L / 7) % 7 - 3;
            int sum = 0, w = 0, a = 8, lo = 255, hi = 0;
            for (int i = std::max(0, x - r); i <= std::min(15, x + r); i++)
                for (int j = std::max(0, y - r); j <= std::min(15, y + r); j++) {
                    int k = at(i, j), z = light[t][k];
                    lo = std::min(lo, z);
                    hi = std::max(hi, z);
                    int h = std::max(0, 4 - std::abs(u - 4 * i)) *
                            std::max(0, 4 - std::abs(v - 4 * j));
                    if (t && h && std::abs(depth[t - 1][k] - depth[t][p]) <= limit) {
                        sum += old[k] * h;
                        w += h;
                        a = std::min(a, age[k] + 1);
                    }
                }
            next[p] = w < 8 ? 1 : a;
            now[p] = w < 8 ? L : (L + (a - 1) * std::clamp(sum / w, lo, hi)) / a;
            bright[p] = std::max(0, now[p] - 128);
        }
        for (int axis = 0; axis < 2; axis++) {
            Frame tmp;
            int kernel[] = {1, 4, 6, 4, 1};
            for (int i = 0; i < 256; i++) {
                int sum = rounding;
                for (int j = -2; j <= 2; j++)
                    sum += kernel[j + 2] *
                           bright[at(std::clamp(i % 16 + (axis ? 0 : j), 0, 15),
                                     std::clamp(i / 16 + (axis ? j : 0), 0, 15))];
                tmp[i] = sum / 16;
            }
            bright = tmp;
        }
        old = now;
        age = next;
        for (int i = 0; i < 256; i++)
            out.insert(out.end(), {now[i], age[i], std::min(255, now[i] + bright[i])});
    }
    return out;
}
"""
BLOOM_B = r"""
inline Vec render(const Film &light, const Film &depth, int flags) {
    Film stable = light, age(5);
    Vec out;
    for (int t = 0; t < 5; t++) {
        for (int y = 0; y < 16; y++)
            for (int x = 0; x < 16; x++) {
                int p = at(x, y), l = light[t][p];
                age[t][p] = 1;
                if (!t)
                    continue;
                int u = 4 * x + 4 + (l % 7 - 3), v = 4 * y + 4 + (l / 7 % 7 - 3), mass = 0,
                    total = 0, young = 7;
                for (int k = 0; k < 4; k++) {
                    int i = k % 2, j = k / 2, b = u / 4 - 1 + i, c = v / 4 - 1 + j;
                    int w = (i ? u % 4 : 4 - u % 4) * (j ? v % 4 : 4 - v % 4);
                    if (!w || b < 0 || b > 15 || c < 0 || c > 15)
                        continue;
                    int q = at(b, c);
                    if (std::abs(depth[t][p] - depth[t - 1][q]) >
                        ((flags & 3) == 3 ? 80 : 40))
                        continue;
                    mass += w;
                    total += w * stable[t - 1][q];
                    young = std::min(young, age[t - 1][q]);
                }
                if (mass < 8)
                    continue;
                Vec range;
                int r = (flags & 5) == 5 ? 2 : 1;
                for (int j = -r; j <= r; j++)
                    for (int i = -r; i <= r; i++)
                        range.push_back(
                            light[t][at(std::clamp(x + i, 0, 15), std::clamp(y + j, 0, 15))]);
                auto [lo, hi] = std::minmax_element(range.begin(), range.end());
                int prior = std::clamp(total / mass, *lo, *hi);
                stable[t][p] = (l + young * prior) / (young + 1);
                age[t][p] = young + 1;
            }
        auto blur = [&](auto read, int i) {
            return (read(i - 2) + 4 * read(i - 1) + 6 * read(i) + 4 * read(i + 1) +
                    read(i + 2) + ((flags & 6) == 6 ? 8 : 0)) /
                   16;
        };
        for (int p = 0; p < 256; p++) {
            int glow = blur(
                [&](int y) {
                    return blur(
                        [&](int x) {
                            return std::max(
                                0, stable[t][at(std::clamp(x, 0, 15), std::clamp(y, 0, 15))] -
                                       128);
                        },
                        p % 16);
                },
                p / 16);
            out.insert(out.end(),
                       {stable[t][p], age[t][p], std::min(255, stable[t][p] + glow)});
        }
    }
    return out;
}
"""


def jobs(*, clarified=False):
    for title, skills, api, contract, test, stub, a, b in (
        (
            "Bounded translucent traversal",
            ("BVH traversal", "transmission", "read budget"),
            BOX,
            RAY,
            RAY_TEST,
            RAY_STUB,
            RAY_A,
            RAY_B,
        ),
        (
            "Perspective coverage resolve",
            ("multisampling", "edge ownership", "depth ties"),
            VERTEX,
            RASTER,
            RASTER_TEST,
            RASTER_STUB,
            RASTER_A,
            RASTER_B,
        ),
        (
            "Cascade transition filtering",
            ("shadow filtering", "blocker search", "cascade blending"),
            "",
            SHADOW_CLARIFIED if clarified else SHADOW,
            SHADOW_TEST,
            SHADOW_STUB,
            SHADOW_A,
            SHADOW_B,
        ),
        (
            "Subpixel history and bloom",
            ("bilinear reprojection", "history rejection", "separable filtering"),
            "",
            BLOOM,
            BLOOM_TEST,
            BLOOM_STUB,
            BLOOM_A,
            BLOOM_B,
        ),
    ):
        yield scenario(
            title,
            skills,
            "Compute all exact rendering outputs in the specified order.",
            contract
            + "\nAll frame arrays use at(x,y) on a 16x16 grid with y down. Return a flat Vec.",
            DRIVER.replace("/*frame*/", test),
            stub,
            a,
            b,
            16,
            sdk=SDK + api,
        )
