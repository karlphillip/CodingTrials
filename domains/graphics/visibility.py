"""Fixed-point visibility, depth hierarchy and motion-compensated reconstruction."""

from domains.scale import Burst, faults

SDK = r"""
#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <vector>
#include <numeric>
#include <utility>
#include <cstdlib>
#include <stdexcept>
using Vec = std::vector<int>;
using Frame = std::array<int, 256>;
using Film = std::vector<Frame>;
inline int at(int x, int y) {
    return 16 * y + x;
}
class Pyramid {
    std::array<Frame, 5> levels{};
    int reads = 0;

  public:
    explicit Pyramid(const Frame &input) {
        levels[0] = input;
        for (int h = 1; h <= 4; h++)
            for (int y = 0; y < (16 >> h); y++)
                for (int x = 0; x < (16 >> h); x++) {
                    int z = 256;
                    for (int j = 0; j < 2; j++)
                        for (int i = 0; i < 2; i++)
                            z = std::min(z, levels[h - 1][at(2 * x + i, 2 * y + j)]);
                    levels[h][at(x, y)] = z;
                }
    }
    Pyramid(const Pyramid &) = delete;
    int sample(int h, int x, int y) {
        if (h < 0 || h > 4 || x < 0 || y < 0 || x >= (16 >> h) || y >= (16 >> h) ||
            ++reads > 341)
            throw std::out_of_range("invalid or excessive pyramid access");
        return levels[h][at(x, y)];
    }
};
"""
DRIVER = r"""
#include "types.hpp"
#include "visibility.hpp"
#include "temporal.hpp"
#include "exposure.hpp"
Row solve(const Row &input) {
    unsigned seed = input.at(0);
    int n = input.at(1), flags = input.at(2);
    if (!n)
        return {0};
    Film layers(n);
    for (int t = 0; t < n; t++) {
        Frame tex{};
        for (int &v : tex) {
            seed = 1664525u * seed + 1013904223u;
            v = int(seed >> 24);
        }
        /*render*/
    }
    auto history = stabilize(layers, flags);
    if (int(history.size()) != n)
        return {-1};
    auto final = expose(history, flags);
    if (int(final.size()) != n)
        return {-1};
    Row out;
    for (auto scene : {&layers, &history, &final}) {
        long long a = 0, b = 0;
        for (const auto &frame : *scene)
            for (int v : frame) {
                a = (a * 65537 + v) % 1000000007;
                b = (b * 193 + v) % 1000000009;
            }
        out.push_back(a);
        out.push_back(b);
    }
    return out;
}
"""
COMMON = """
Complete visibility, temporal reconstruction and local exposure. Each stage
is checked. A Frame has 16x16 scalar samples indexed by at(x,y), y down,
a Film has n frames in order. All dimensions below are in samples. No
normalization unless specified. Integer division truncates toward zero.

stabilize returns a Film. Copy layer zero. At t>0 reproject history at
(x+v%3-1,y+(v/3)%3-1), where v is the current layer sample. Outside
coordinates discard history, or wrap under mask 2. Use the previous
stabilized frame. Discard history if abs(history-v)>55 (92 with mask 5).
Where discarded emit v. Otherwise clamp history to the min/max of
the current layer's clipped 3x3 neighborhood and emit (v+3*clamped+2)/4.

expose operates independently on each stabilized frame. At each pixel
collect the clipped square of radius 2, or radius 4 under mask 6.
Let L and U be sample values at sorted zero-based positions size/5 and
4*size/5 respectively. Keep the pixel unchanged for equal endpoints,
else map [L,U] linearly to [0,255] after clamping, flooring the result.
"""

CLIP = """
visibility(tex) independently clips one homogeneous triangle per pixel.
For pixel index p use bytes a,b,c at (p+3*i),(p+3*i+1),(p+3*i+2)
modulo 256 for each vertex i=0,1,2. Set W=4+(c%9),
X=(a%33)-16,Y=(b%33)-16,Z=(c/9)-12. Clip the ordered polygon
against Z>=0, then X<=W. With mask 3 also clip against Y>=-W.
For each directed edge starting with last->first, if signed distances
d,e (inside positive) have strictly opposite signs, first append
an intersection. For each coordinate use (d*B-e*A)/(d-e) of
the two endpoints A,B, truncating once. Then append B if inside or
on the boundary. Keep duplicates. Project survivors to (32*X/W,32*Y/W).
Compute absolute twice-area via the shoelace sum, zero for fewer than 3
vertices. Emit (twice-area + 7*survivor_count)%256.
"""
CLIP_A = r"""
inline Frame visibility(const Frame &tex, int flags) {
    using V = std::array<int, 4>;
    Frame f{};
    for (int p = 0; p < 256; p++) {
        std::vector<V> poly;
        for (int i = p; i < p + 9; i += 3) {
            int c = tex[(i + 2) % 256];
            poly.push_back({tex[i % 256] % 33 - 16, tex[(i + 1) % 256] % 33 - 16, c / 9 - 12,
                            4 + c % 9});
        }
        int count = (flags & 3) == 3 ? 3 : 2;
        for (int h = 0; h < count && !poly.empty(); h++) {
            auto dist = [h](V v) {
                return h == 0 ? v[2] : h == 1 ? v[3] - v[0] : v[3] + v[1];
            };
            V a = poly.back();
            std::vector<V> out;
            for (auto b : poly) {
                int d = dist(a), e = dist(b);
                if (d * e < 0) {
                    V t{};
                    for (int k = 0; k < 4; ++k)
                        t[k] = (d * b[k] - e * a[k]) / (d - e);
                    out.push_back(t);
                }
                if (e >= 0)
                    out.push_back(b);
                a = b;
            }
            poly.swap(out);
        }
        int area = 0;
        for (auto &v : poly)
            for (int k : {0, 1})
                v[k] = 32 * v[k] / v[3];
        for (size_t i = 0; i < poly.size(); i++) {
            auto a = poly[i], b = poly[(i + 1) % poly.size()];
            area += a[0] * b[1] - a[1] * b[0];
        }
        f[p] = (std::abs(area) + 7 * poly.size()) % 256;
    }
    return f;
}
"""
CLIP_B = r"""
inline Frame visibility(const Frame &tex, int flags) {
    Frame dest{};
    for (int p = 0; p < 256; ++p) {
        using P = std::array<int, 4>;
        std::vector<P> shape;
        for (int j = 0; j < 3; j++) {
            auto fetch = [&](int i) { return tex[(p + 3 * j + i) & 255]; };
            shape.push_back({fetch(0) % 33 - 16, fetch(1) % 33 - 16, fetch(2) / 9 - 12,
                             4 + fetch(2) % 9});
        }
        auto clip = [&](auto side) {
            std::vector<P> r;
            for (int i = 0; i < int(shape.size()); i++) {
                auto a = shape[i], b = shape[(i + 1) % shape.size()];
                int x = side(a), y = side(b);
                if (x >= 0)
                    r.push_back(a);
                if (x * y < 0) {
                    P v;
                    for (int j = 0; j < 4; j++)
                        v[j] = (a[j] * std::abs(y) + b[j] * std::abs(x)) /
                               (std::abs(y) + std::abs(x));
                    r.push_back(v);
                }
            }
            shape = r;
        };
        clip([](P p0) { return p0[2]; });
        clip([](P p0) { return p0[3] - p0[0]; });
        if ((flags & 3) == 3)
            clip([](P p0) { return p0[1] + p0[3]; });
        int sum = 0;
        for (size_t j = 0; j < shape.size(); j++) {
            auto a = shape[j], b = shape[(j + 1) % shape.size()];
            sum +=
                (32 * a[0] / a[3] - 32 * b[0] / b[3]) * (32 * a[1] / a[3] + 32 * b[1] / b[3]);
        }
        dest[p] = (std::abs(sum) + 7 * shape.size()) % 256;
    }
    return dest;
}
"""

RASTER = """
visibility(tex) draws 32 triangles in increasing k=0..31 with a depth
buffer. Each has three vertices. For vertex j use bytes a,b,c,d
starting at (8*k+4*j) modulo 256 with wrapping. Position (a%40-4,
b%40-4) is in half-pixel units. Depth is c and color is d.
Test center (2*x+1,2*y+1) against all nondegenerate triangles,
including boundaries. Let b_i be the absolute doubled subtriangle
area opposite vertex i. Use inverse weights w_i=1+(depth_i%7).
Interpolate depth and color separately by sum(b_i*w_i*value_i) divided
by sum(b_i*w_i), flooring once. Keep smallest interpolated depth, ties
earliest triangle (latest under mask 3). Under mask 1 instead keep the
greatest depth with the same tie rule. Emit winning color or zero.
"""
RASTER_A = r"""
inline Frame visibility(const Frame &tex, int flags) {
    Frame out{}, z;
    bool back = flags & 1, late = (flags & 3) == 3;
    z.fill(back ? -1 : 256);
    for (int k = 0; k < 32; k++) {
        int X[3], Y[3], d[3], v[3];
        for (int i = 0; i < 3; i++) {
            int p = (k * 8 + i * 4) % 256;
            X[i] = tex[p] % 40 - 4;
            Y[i] = tex[p + 1] % 40 - 4;
            d[i] = tex[p + 2];
            v[i] = tex[p + 3];
        }
        for (int p = 0; p < 256; ++p) {
            int x = 2 * (p % 16) + 1, y = 2 * (p / 16) + 1;
            int total = 0, a = 0, b = 0, lo = 0, hi = 0;
            for (int i = 0; i < 3; ++i) {
                int j = (i + 1) % 3, l = (i + 2) % 3;
                int e = (X[j] - x) * (Y[l] - y) - (X[l] - x) * (Y[j] - y);
                lo = std::min(lo, e);
                hi = std::max(hi, e);
                int w = std::abs(e) * (1 + d[i] % 7);
                total += w;
                a += w * d[i];
                b += w * v[i];
            }
            if (!total || (lo < 0 && hi > 0))
                continue;
            int depth = a / total;
            if ((back ? depth > z[p] : depth < z[p]) || (late && depth == z[p])) {
                out[p] = b / total;
                z[p] = depth;
            }
        }
    }
    return out;
}
"""
RASTER_B = r"""
inline Frame visibility(const Frame &tex, int flags) {
    Frame f{};
    for (int y = 0; y < 16; y++)
        for (int x = 0; x < 16; x++) {
            int best = 100000;
            for (int t = 0; t < 32; t++) {
                auto read = [&](int v, int j) { return tex[(8 * t + 4 * v + j) & 255]; };
                auto area = [&](int a, int b, int u, int v) {
                    return std::abs((read(a, 0) % 40 - 4 - u) * (read(b, 1) % 40 - 4 - v) -
                                    (read(a, 1) % 40 - 4 - v) * (read(b, 0) % 40 - 4 - u));
                };
                int full = area(0, 1, read(2, 0) % 40 - 4, read(2, 1) % 40 - 4);
                if (!full)
                    continue;
                int inside = 0, z = 0, c = 0, s = 0;
                for (int i = 0; i < 3; i++) {
                    int a = area((i + 1) % 3, (i + 2) % 3, 2 * x + 1, 2 * y + 1);
                    inside += a;
                    int w = a * (read(i, 2) % 7 + 1);
                    s += w;
                    z += w * read(i, 2);
                    c += w * read(i, 3);
                }
                if (inside != full)
                    continue;
                int key =
                    (flags & 1 ? -1 : 1) * (z / s) * 32 + ((flags & 3) == 3 ? 31 - t : t);
                if (key < best) {
                    best = key;
                    f[at(x, y)] = c / s;
                }
            }
        }
    return f;
}
"""

SHADOW = """
visibility(tex) treats tex as a shadow map. For each receiver (x,y) with
depth z=tex[at(x,y)] let U=11*x-3*y-7,V=5*x+9*y-12. For soft visibility
sample all offsets (i,j) in [-2,2]^2 around the fractional center (U/8,V/8).
At each offset bilinearly interpolate binary comparisons at the four
integer neighbors. Use mathematical floor for negative coordinates.
Compare z<=tex[tap]+bias, where bias=3+abs(i)+abs(j), plus 9 under mask 3.
Wrap the taps modulo 16 or clamp them under mask 1. Weight this offset
by (3-abs(i))*(3-abs(j)). Emit the weighted average times 255, flooring
only at the very end.
"""
SHADOW_A = r"""
inline Frame visibility(const Frame &tex, int flags) {
    Frame dest{};
    auto fix = [&](int i) { return flags & 1 ? std::clamp(i, 0, 15) : (i + 32) % 16; };
    for (int p = 0; p < 256; p++) {
        int x = p % 16, y = p / 16, U = 11 * x - 3 * y - 7, V = 5 * x + 9 * y - 12, sum = 0;
        int rx = (U + 128) % 8, ry = (V + 128) % 8;
        for (int i = -2; i <= 2; ++i)
            for (int j = -2; j <= 2; ++j) {
                int bias = 3 + std::abs(i) + std::abs(j) + ((flags & 3) == 3 ? 9 : 0);
                for (int a : {0, 1})
                    for (int b : {0, 1}) {
                        int u = fix((U - rx) / 8 + i + a), v = fix((V - ry) / 8 + j + b);
                        if (tex[p] <= tex[at(u, v)] + bias)
                            sum += (a ? rx : 8 - rx) * (b ? ry : 8 - ry) * (3 - std::abs(i)) *
                                   (3 - std::abs(j));
                    }
            }
        dest[p] = sum * 255 / (64 * 81);
    }
    return dest;
}
"""
SHADOW_B = r"""
inline Frame visibility(const Frame &tex, int flags) {
    Frame out{};
    for (int y = 0; y < 16; y++)
        for (int x = 0; x < 16; x++) {
            int U = 11 * x - 3 * y - 7, V = 5 * x + 9 * y - 12;
            auto interp = [&](int u, int v, int bias) {
                int s = 0;
                auto fetch = [&](int a) {
                    return flags & 1 ? std::max(0, std::min(a, 15)) : ((a % 16) + 16) % 16;
                };
                int l = (u + 256) / 8 - 32, t = (v + 256) / 8 - 32;
                for (int i = l; i <= l + 1; i++)
                    for (int j = t; j <= t + 1; j++)
                        if (tex[at(fetch(i), fetch(j))] >= tex[at(x, y)] - bias)
                            s += (8 - std::abs(8 * i - u)) * (8 - std::abs(8 * j - v));
                return s;
            };
            int val = 0, den = 0;
            for (int k = 0; k < 25; k++) {
                int i = k / 5 - 2, j = k % 5 - 2, du = std::abs(i), dv = std::abs(j);
                int w = (3 - du) * (3 - dv);
                val +=
                    w * interp(U + 8 * i, V + 8 * j, ((flags & 3) == 3 ? 12 : 3) + du + dv);
                den += w * 64;
            }
            out[at(x, y)] = 255 * val / den;
        }
    return out;
}
"""

HIERARCHY = """
visibility receives a depth pyramid accessible only via sample(h,x,y).
Pyramid level h=0..4 stores the minimum of each aligned 2^h square,
indexed by square coordinates. All queries in one frame share a strict
budget of 341 sample calls. Reuse earlier reads. For each output (x,y)
find the first depth strictly less than 15+(11*x+17*y)%137 in the
clipped rectangle [x-5,x+6] by [y-4,y+7], endpoints inclusive.
First means ascending Morton code, interleaving x in even bits and y
in odd bits from the least significant bit. Under mask 3 use descending
code. Emit that depth, or 255 for no hit. Under mask 1 also add
the hit's Morton code modulo 256 to the depth and reduce the result
modulo 256. Leave missed pixels at 255.
"""
HIERARCHY_A = r"""
inline Frame visibility(Pyramid &pyramid, int flags) {
    Frame out;
    out.fill(255);
    std::array<Frame, 5> cache;
    for (auto &r : cache)
        r.fill(-1);
    bool reverse = (flags & 3) == 3;
    for (int j = 0; j < 16; ++j)
        for (int i = 0; i < 16; ++i) {
            auto search = [&](auto &&self, int h, int x, int y, int code) -> bool {
                if ((x << h) > i + 6 || ((x + 1) << h) <= i - 5 || (y << h) > j + 7 ||
                    ((y + 1) << h) <= j - 4)
                    return false;
                auto &depth = cache[h][at(x, y)];
                if (depth < 0)
                    depth = pyramid.sample(h, x, y);
                if (depth >= 15 + (11 * i + 17 * j) % 137)
                    return false;
                if (!h) {
                    out[at(i, j)] = (depth + ((flags & 1) ? code : 0)) % 256;
                    return true;
                }
                for (int k = 0; k < 4; ++k) {
                    int c = reverse ? 3 - k : k;
                    if (self(self, h - 1, 2 * x + c % 2, 2 * y + c / 2, 4 * code + c))
                        return true;
                }
                return false;
            };
            search(search, 4, 0, 0, 0);
        }
    return out;
}
"""
HIERARCHY_B = r"""
inline Frame visibility(Pyramid &pyramid, int flags) {
    Frame dest;
    dest.fill(255);
    Frame best;
    best.fill(256);
    for (int u = 0; u < 16; u++)
        for (int v = 0; v < 16; v++) {
            int d = pyramid.sample(0, u, v), z = 0;
            for (int i = 0; i < 4; i++)
                z |= (((u >> i) & 1) + 2 * ((v >> i) & 1)) << (2 * i);
            int priority = (flags & 3) == 3 ? 255 - z : z;
            for (int i = std::max(0, u - 6); i <= std::min(15, u + 5); i++)
                for (int j = std::max(0, v - 7); j <= std::min(15, v + 4); j++) {
                    int k = at(i, j);
                    if (priority < best[k] && d < 15 + (11 * i + 17 * j) % 137) {
                        dest[k] = (d + (flags % 2) * z) % 256;
                        best[k] = priority;
                    }
                }
        }
    return dest;
}
"""

TEMPORAL_A = r"""
inline Film stabilize(const Film &input, int flags) {
    Film out = input;
    for (int t = 1; t < int(input.size()); t++)
        for (int p = 0; p < 256; p++) {
            int x = p % 16, y = p / 16, v = input[t][p], u = x + v % 3 - 1,
                w = y + (v / 3) % 3 - 1;
            if (flags & 2) {
                u = (u + 16) % 16;
                w = (w + 16) % 16;
            }
            if (u < 0 || w < 0 || u >= 16 || w >= 16)
                continue;
            int old = out[t - 1][at(u, w)];
            if (std::abs(old - v) > ((flags & 5) == 5 ? 92 : 55))
                continue;
            int lo = v, hi = v;
            for (int i = std::max(0, x - 1); i <= std::min(15, x + 1); i++)
                for (int j = std::max(0, y - 1); j <= std::min(15, y + 1); j++) {
                    lo = std::min(lo, input[t][at(i, j)]);
                    hi = std::max(hi, input[t][at(i, j)]);
                }
            out[t][p] = (v + 3 * std::clamp(old, lo, hi) + 2) / 4;
        }
    return out;
}
"""
TEMPORAL_B = r"""
inline Film stabilize(const Film &layers, int flags) {
    Film result;
    for (const auto &l : layers) {
        Frame now = l;
        if (!result.empty())
            for (int y = 0; y < 16; y++)
                for (int x = 0; x < 16; x++) {
                    int v = l[at(x, y)], i = x - 1 + v % 3, j = y - 1 + v / 3 % 3;
                    auto clip = [](int a) { return std::clamp(a, 0, 15); };
                    if (!(flags & 2) && (clip(i) != i || clip(j) != j))
                        continue;
                    int past = result.back()[at((i + 16) % 16, (j + 16) % 16)];
                    int tol = (flags & 5) == 5 ? 92 : 55;
                    if (past < v - tol || past > v + tol)
                        continue;
                    int a = 255, b = 0;
                    for (int k = 0; k < 9; k++) {
                        int z = l[at(clip(x + k % 3 - 1), clip(y + k / 3 - 1))];
                        a = std::min(a, z);
                        b = std::max(b, z);
                    }
                    now[at(x, y)] = (2 + v + 3 * std::max(a, std::min(b, past))) / 4;
                }
        result.push_back(now);
    }
    return result;
}
"""
EXPOSURE_A = r"""
inline Film expose(const Film &frames, int flags) {
    Film out = frames;
    int r = (flags & 6) == 6 ? 4 : 2;
    for (int t = 0; t < int(frames.size()); t++)
        for (int k = 0; k < 256; k++) {
            Vec values;
            for (int j = std::max(0, k / 16 - r); j <= std::min(15, k / 16 + r); j++)
                for (int i = std::max(0, k % 16 - r); i <= std::min(15, k % 16 + r); i++)
                    values.push_back(frames[t][at(i, j)]);
            std::sort(values.begin(), values.end());
            int lo = values[values.size() / 5], hi = values[4 * values.size() / 5];
            if (lo < hi)
                out[t][k] = (std::clamp(frames[t][k], lo, hi) - lo) * 255 / (hi - lo);
        }
    return out;
}
"""
EXPOSURE_B = r"""
inline Film expose(Film frames, int flags) {
    for (auto &image : frames) {
        Frame base = image;
        for (int y = 0; y < 16; y++)
            for (int x = 0; x < 16; x++) {
                Frame bins{};
                int n = 0, r = (flags & 6) == 6 ? 4 : 2;
                for (int i = -r; i <= r; ++i)
                    for (int j = -r; j <= r; ++j)
                        if (i + x >= 0 && j + y >= 0 && i + x < 16 && j + y < 16) {
                            ++bins[base[at(x + i, y + j)]];
                            ++n;
                        }
                auto rank = [&](int k) {
                    int l = 0;
                    while (k >= bins[l]) {
                        k -= bins[l];
                        ++l;
                    }
                    return l;
                };
                int a = rank(n / 5), b = rank(4 * n / 5);
                if (b > a)
                    image[at(x, y)] =
                        std::clamp(255 * (base[at(x, y)] - a) / (b - a), 0, 255);
            }
    }
    return frames;
}
"""


def jobs():
    configs = [
        (
            "Clipped homogeneous footprints",
            "homogeneous clipping",
            CLIP,
            CLIP_A,
            CLIP_B,
        ),
        (
            "Perspective depth arbitration",
            "perspective-correct interpolation",
            RASTER,
            RASTER_A,
            RASTER_B,
        ),
        (
            "Subpixel shadow receivers",
            "percentage-closer filtering",
            SHADOW,
            SHADOW_A,
            SHADOW_B,
        ),
        (
            "Morton occlusion traversal",
            "hierarchical depth queries",
            HIERARCHY,
            HIERARCHY_A,
            HIERARCHY_B,
        ),
    ]
    header = '#pragma once\n#include "sdk.hpp"\n'

    def files(a, b, c):
        return {
            key: header + body
            for key, body in zip(
                ("visibility.hpp", "temporal.hpp", "exposure.hpp"),
                (a, b, c),
                strict=True,
            )
        }

    for title, skill, rules, left, right in configs:
        tree = rules == HIERARCHY
        call = (
            "Pyramid p(tex); layers[t]=visibility(p,flags);"
            if tree
            else "layers[t]=visibility(tex,flags);"
        )
        param = "Pyramid&" if tree else "const Frame&"
        yield Burst(
            title,
            "Implement a fixed-point renderer with temporal reprojection.",
            (skill, "temporal reconstruction", "local contrast"),
            rules + COMMON,
            {"sdk.hpp": SDK, "main.cpp": DRIVER.replace("/*render*/", call)},
            files(
                "inline Frame visibility(" + param + ",int){return {};}",
                "inline Film stabilize(const Film&,int){return {};}",
                "inline Film expose(const Film&,int){return {};}",
            ),
            files(left, TEMPORAL_A, EXPOSURE_A),
            files(right, TEMPORAL_B, EXPOSURE_B),
            14,
            faults("visibility.hpp", "temporal.hpp", "exposure.hpp"),
        )
