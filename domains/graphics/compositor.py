"""Small deterministic scenes with exact sample and postprocessing contracts."""

from controller.systems import Workload

SDK = r"""
#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <limits>
#include <map>
#include <numeric>
#include <queue>
#include <set>
#include <tuple>
#include <utility>
#include <vector>

constexpr int W = 16, H = 12, N = W * H;
struct Pixel {
    int id = 0, z = 0, value = 0;
};
using Image = std::vector<Pixel>;
using Film = std::vector<Image>;
struct Random {
    unsigned state;
    int operator()(int bound) {
        state = state * 1664525u + 1013904223u;
        return int(state >> 8) % bound;
    }
};
"""

DRIVER = r"""
#include "types.hpp"
#include "scene.hpp"
#include "sample.hpp"
#include "resolve.hpp"

Row solve(const Row &input) {
    int seed = input[0], n = input[1], flags = input[2];
    if (!n) return {0};
    Row out;
    auto record = [&](const Film &frames) {
        if (int(frames.size()) != n) return false;
        long long a = 0, b = 0;
        for (int t = 0; t < n; ++t) {
            if (frames[t].size() != N) return false;
            for (auto p : frames[t]) {
                for (int v : {p.id, p.z, p.value}) {
                    a = (a * 65537 + v) % 1000000007;
                    b = (b * 193 + v) % 1000000009;
                }
            }
            if (!t || t == n / 2 || t == n - 1) {
                out.push_back(a);
                out.push_back(b);
            }
        }
        return true;
    };
    Film film;
    for (int t = 0; t < n; ++t)
        film.push_back(sample(scene(seed, t), flags));
    if (!record(film) || !record(resolve(film, flags))) return {-1};
    return out;
}
"""

TRIANGLES = r"""
struct Vertex {
    int x, y, z;
};
struct Face {
    Vertex a, b, c;
    int id, shade, opacity;
};
using Scene = std::vector<Face>;
inline Scene scene(unsigned seed, int t) {
    Random take{seed};
    Scene faces;
    for (int id = 1; id <= 14; ++id) {
        int x = take(72) - 14 + (id % 3 - 1) * t, y = take(60) - 10 + (id % 5 - 2) * t;
        int w = 7 + take(23), h = 7 + take(23), z = 5 + take(26);
        Vertex a{x, y, z}, b{x + w, y, z + take(6)}, c{x, y + h, z - take(9)};
        if (id % 4 == 0) b = a;
        if (id % 2) std::swap(b, c);
        faces.push_back({a, b, c, id, take(256), 1 + take(15)});
    }
    faces.push_back({{1, 1, 13}, {1, 33, 13}, {33, 1, 13}, 15, 40 + t, 7});
    faces.push_back({{33, 33, 13}, {1, 33, 13}, {33, 1, 13}, 16, 191 - t, 8});
    faces.push_back({{5, 5, 13}, {29, 5, 13}, {5, 29, 13}, 17, 221, 11});
    return faces;
}
"""

MSAA = """
sample returns W*H Pixels in row-major order, y increasing down. Use the four
quarter-pixel samples (4*x+u,4*y+v) in order (1,1),(3,1),(1,3),(3,3). Vertex
coordinates are already in these units. Define edge(a,b,p) as cross(b-a,p-a).
Skip zero area. Swap b and c for negative area. Accept each edge if positive
or zero with dy<0 or (dy==0 and dx>0), using edge direction after orientation.
Interpolate depth by exact affine barycentrics. Clip away depth below 6 (13
under bit 1) BEFORE rounding, retaining equality. Store floor(depth).
At each sample sort by (stored depth ascending,id ascending), reversing only
the id tie under bit 2. Composite all retained fragments back to front from
black using floor((shade*opacity + old*(16-opacity)+8)/16) at each step.
Pixel value is floor((sum of four sample results + 2)/4). Its id and z come
from the foremost fragment across all samples under the same ordering. A pixel
with no coverage is {0,0,0}.

resolve preserves id and z. Initialize from frame zero. Reset to raw at every
positive multiple of five. Otherwise for a covered pixel reproject to
(x - (id%3-1), y - (id%5-2)) in the PREVIOUS RESOLVED frame for ids 1..14,
or the same location for ids 15..17. Use history only in bounds with same id
and depth difference <=1. Under bit 4 first clamp that history value to the
min/max raw value among current in-bounds pixels with the same id in the
centered 3x3 square. New value is floor((3*history + current + 2)/4), or raw
when rejected. No spatial feedback within a frame.
"""

RASTER = r"""

    using Layer = std::array<int, 4>;
    std::vector<std::vector<Layer>> layers(4 * N);
    auto edge = [](Vertex a, Vertex b, Vertex p) {
        return (b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x);
    };
    auto inside = [](int e, Vertex a, Vertex b) {
        return e > 0 || (!e && (b.y < a.y || (b.y == a.y && b.x > a.x)));
    };
    int nearZ = (flags & 1) ? 13 : 6;
    int order = (flags & 2) ? -1 : 1;
    for (auto [a, b, c, id, shade, opacity] : s) {
        int area = edge(a, b, c);
        if (!area) continue;
        if (area < 0) {
            std::swap(b, c);
            area = -area;
        }
        for (int i = 0; i < 4 * N; ++i) {
            Vertex p{4 * (i / 4 % W) + 1 + 2 * (i % 2), 4 * (i / 4 / W) + 1 + 2 * (i / 2 % 2), 0};
            int u = edge(b, c, p), v = edge(c, a, p), w = edge(a, b, p);
            if (!inside(u, b, c) || !inside(v, c, a) || !inside(w, a, b)) continue;
            int z = u * a.z + v * b.z + w * c.z;
            if (z >= nearZ * area) layers[i].push_back({z / area, id * order, shade, opacity});
        }
    }
    for (int i = 0; i < N; ++i) {
        int sum = 0;
        Layer front{1000, 0, 0, 0};
        for (int k = 0; k < 4; ++k) {
            auto &stack = layers[4 * i + k];
            std::sort(stack.rbegin(), stack.rend());
            int value = 0;
            for (auto p : stack) {
                front = std::min(front, p);
                value = (value * (16 - p[3]) + p[2] * p[3] + 8) / 16;
            }
            sum += value;
        }
        if (front[1]) out[i] = {front[1] * order, front[0], (sum + 2) / 4};
    }
"""

GATHER = r"""

    for (int i = 0; i < N; ++i) {
        int total = 0;
        using Key = std::pair<int, int>;
        Key first{100, 0};
        for (int y : {1, 3})
            for (int x : {1, 3}) {
                std::map<Key, std::pair<int, int>> hits;
                for (auto f : s) {
                    Vertex vs[] = {f.a, f.b, f.c};
                    int area =
                        (f.b.x - f.a.x) * (f.c.y - f.a.y) - (f.b.y - f.a.y) * (f.c.x - f.a.x);
                    if (!area) continue;
                    int dir = area > 0 ? 1 : -1, z = 0;
                    bool cover = true;
                    for (int j = 0; j < 3; ++j) {
                        auto a = vs[(j + 1) % 3], b = vs[(j + 2) % 3];
                        int dx = (b.x - a.x) * dir, dy = (b.y - a.y) * dir;
                        int w = dx * (4 * (i / W) + y - a.y) - dy * (4 * (i % W) + x - a.x);
                        if (w < 0 || (w == 0 && (dy > 0 || (dy == 0 && dx < 0)))) cover = false;
                        z += w * vs[j].z;
                    }
                    int depth = z / (area * dir);
                    if (!cover || depth < ((flags & 1) ? 13 : 6)) continue;
                    Key k{depth, (flags & 2) ? -f.id : f.id};
                    first = std::min(first, k);
                    hits[k] = {f.shade, f.opacity};
                }
                int value = 0;
                for (auto it = hits.rbegin(); it != hits.rend(); ++it) {
                    auto [shade, a] = it->second;
                    value = (value * 16 + a * (shade - value) + 8) >> 4;
                }
                total += value;
            }
        if (first.second)
            out[i] = {first.second < 0 ? -first.second : first.second, first.first,
                      (total + 2) / 4};
    }
"""

HISTORY = r"""

    for (int t = 1; t < int(raw.size()); ++t)
        if (t % 5) {
            for (int i = 0; i < N; ++i) {
                auto &p = out[t][i];
                if (!p.id) continue;
                int x = i % W, y = i / W;
                int u = x - (p.id <= 14 ? p.id % 3 - 1 : 0),
                    v = y - (p.id <= 14 ? p.id % 5 - 2 : 0);
                if (u < 0 || u >= W || v < 0 || v >= H) continue;
                auto prev = out[t - 1][v * W + u];
                if (prev.id != p.id || prev.z > p.z + 1 || prev.z < p.z - 1) continue;
                int lo = 0, hi = 255;
                if (flags & 4) {
                    lo = hi = p.value;
                    for (int j = std::max(0, y - 1); j <= std::min(H - 1, y + 1); ++j)
                        for (int k = std::max(0, x - 1); k <= std::min(W - 1, x + 1); ++k) {
                            auto q = raw[t][j * W + k];
                            if (q.id == p.id) {
                                lo = std::min(lo, q.value);
                                hi = std::max(hi, q.value);
                            }
                        }
                }
                p.value = (3 * std::clamp(prev.value, lo, hi) + p.value + 2) / 4;
            }
        }
"""

SCATTER = r"""

    for (int t = 0; t + 1 < int(raw.size()); ++t)
        if (t % 5 != 4)
            for (int i = 0; i < N; ++i) {
                auto q = out[t][i];
                if (!q.id) continue;
                int x = i % W, y = i / W;
                if (q.id < 15) {
                    x += q.id % 3 - 1;
                    y += q.id % 5 - 2;
                }
                if (x < 0 || x >= W || y < 0 || y >= H) continue;
                auto &p = out[t + 1][y * W + x];
                int dz = p.z - q.z;
                if (p.id != q.id || dz * dz > 1) continue;
                int v = q.value;
                if (flags & 4) {
                    std::set<int> window;
                    for (int a = -1; a <= 1; ++a)
                        for (int b = -1; b <= 1; ++b) {
                            int r = x + a, c = y + b;
                            if (r < 0 || r >= W || c < 0 || c >= H) continue;
                            auto m = raw[t + 1][c * W + r];
                            if (m.id == p.id) window.insert(m.value);
                        }
                    v = std::min(*window.rbegin(), std::max(*window.begin(), v));
                }
                p.value = (3 * v + p.value + 2) / 4;
            }
"""


GRID = r"""
constexpr int D = 10;
using Point = std::array<int, 3>;
struct Scene {
    std::array<int, N * D> density{};
    Point view, lamp;
};
inline Scene scene(unsigned seed, int t) {
    Random pick{seed + unsigned(t) * 911u};
    Scene s;
    s.view = {t % 5 - 2, pick(5) - 2, 1 + pick(4)};
    s.lamp = {pick(7) - 3, t % 3 - 1, -1 - pick(3)};
    for (int &v : s.density)
        if (!pick(6)) v = 1 + pick(15);
    return s;
}
"""

TRANSPORT = """
Each frame has a W by H by D voxel grid, indexed x+W*y+N*z. Start a camera ray
at the center of (pixel x,pixel y,0), direction view. Visit the starting voxel,
then cross cell faces in increasing positive ray parameter until exiting the grid.
On exact ties advance ALL tied axes at once. Cells touched only along an edge
or corner never count. Use exact arithmetic. Zero density is empty. Under bit 1,
also treat all cells with x+2*y+z<17 as empty on BOTH camera and shadow rays.

sample gives W*H Pixels in row-major order. Miss is {0,0,0}. For the first
occupied voxel hit store {1+grid index, z, density*light}. To get light, start
a second ray from the hit voxel CENTER in direction lamp. Exclude the source
cell. Start light at 32. For each occupied cell along this ray subtract its
density with saturation at 0. Under bit 2 instead replace light at every such
cell by floor(light*(16-density)/16). Traverse from source to exit.

resolve adds indirect glow independently per frame. Keep id and z. A graph
has one node per covered pixel and undirected 4-neighbor edges between nodes
whose z differ by <=1. Edge length is 3 + absolute depth difference. Under
bit 4 also allow diagonals of length 4 + absolute depth difference with the
same depth restriction, only if BOTH other pixels of the 2x2 square are
covered (their depths do not matter). For each target take the two greatest
positive contributions from DISTINCT source voxel ids. A contribution from
pixel j is its raw value minus shortest graph distance from j, including self.
For a repeated id use its maximum. Missing contributions count as 0. Write
floor((2*raw + greatest + second)/4) at the target. Leave misses black.
"""

DDA = r"""

    auto trace = [&](Point p, Point d, auto visit) {
        Point next{1, 1, 1}, speed = d;
        for (int &v : speed)
            v = std::max(v, -v);
        do {
            int k = p[0] + W * p[1] + N * p[2];
            int a = s.density[k];
            if ((flags & 1) && p[0] + 2 * p[1] + p[2] < 17) a = 0;
            if (visit(p, k, a)) return;
            int first = 2;
            for (int j : {0, 1})
                if (next[j] * speed[first] < next[first] * speed[j]) first = j;
            int time = next[first];
            for (int j = 0; j < 3; ++j)
                if (next[j] * speed[first] == time * speed[j]) {
                    p[j] += d[j] < 0 ? -1 : 1;
                    next[j] += 2;
                }
        } while (p[0] >= 0 && p[0] < W && p[1] >= 0 && p[1] < H && p[2] >= 0 && p[2] < D);
    };
    for (int i = 0; i < N; ++i)
        trace({i % W, i / W, 0}, s.view, [&](Point hit, int id, int a) {
            if (!a) return false;
            int light = 32;
            trace(hit, s.lamp, [&](Point, int k, int v) {
                if (k != id) light = (flags & 2) ? light * (16 - v) / 16 : std::max(0, light - v);
                return !light;
            });
            out[i] = {1 + id, hit[2], a * light};
            return true;
        });
"""

# All nonzero direction magnitudes divide twelve. Sampling at face times
# with the sign applied after rounding reproduces the open interval ahead.
TICKS = r"""

    auto ray = [&](Point origin, Point dir) {
        std::vector<std::pair<int, int>> hits;
        int previous = -1;
        for (int tick = 0;; ++tick) {
            Point cell = origin;
            for (int j = 0; j < 3; ++j) {
                int value = tick * dir[j];
                cell[j] += value < 0 ? -((12 - value) / 24) : (12 + value) / 24;
            }
            auto [x, y, z] = cell;
            if (x < 0 || x >= W || y < 0 || y >= H || z < 0 || z >= D) break;
            int k = x + W * y + N * z;
            if (k != previous && s.density[k] && (!(flags & 1) || x + 2 * y + z >= 17))
                hits.emplace_back(k, s.density[k]);
            previous = k;
        }
        return hits;
    };
    for (int y = 0; y < H; ++y)
        for (int x = 0; x < W; ++x) {
            auto seen = ray({x, y, 0}, s.view);
            if (seen.empty()) continue;
            auto [key, value] = seen.front();
            auto path = ray({key % W, key / W % H, key / N}, s.lamp);
            int level = 32;
            for (int i = 1; i < int(path.size()); ++i) {
                int a = path[i].second;
                if (flags & 2)
                    level = (level * (16 - a)) >> 4;
                else
                    level -= std::min(level, a);
            }
            out[y * W + x] = {key + 1, key / N, level * value};
        }
"""

GLOW = r"""

    for (auto &image : out) {
        std::priority_queue<std::tuple<int, int, int>> q;
        std::array<std::set<int>, N> accepted;
        std::array<int, N> sum{};
        for (int i = 0; i < N; ++i)
            if (image[i].id) q.emplace(image[i].value, i, image[i].id);
        while (!q.empty()) {
            auto [v, i, id] = q.top();
            q.pop();
            if (v <= 0 || accepted[i].size() == 2 || !accepted[i].insert(id).second) continue;
            sum[i] += v;
            for (int dx = -1; dx <= 1; ++dx)
                for (int dy = -1; dy <= 1; ++dy) {
                    int x = i % W + dx, y = i / W + dy;
                    if (x < 0 || x >= W || y < 0 || y >= H || (!dx && !dy)) continue;
                    bool diag = dx && dy;
                    if (diag && (!(flags & 4) || !image[i + dx].id || !image[i + W * dy].id))
                        continue;
                    int j = y * W + x;
                    int dz = std::max(image[i].z, image[j].z) - std::min(image[i].z, image[j].z);
                    if (image[j].id && dz <= 1) q.emplace(v - 3 - diag - dz, j, id);
                }
        }
        for (int i = 0; i < N; ++i)
            image[i].value = (2 * image[i].value + sum[i]) / 4;
    }
"""

RELAX = r"""

    for (auto &frame : out) {
        std::array<std::vector<std::pair<int, int>>, N> graph;
        for (int i = 0; i < N; ++i)
            if (frame[i].id) {
                for (int step : {1, W, W - 1, W + 1}) {
                    int j = i + step;
                    if (j >= N || !frame[j].id ||
                        std::max(i % W, j % W) - std::min(i % W, j % W) > 1)
                        continue;
                    int z = frame[i].z - frame[j].z;
                    if (z * z > 1) continue;
                    bool corner = (step != W && step != 1);
                    if (corner && (!(flags & 4) || !frame[i + W].id || !frame[j - W].id)) continue;
                    graph[i].emplace_back(j, 3 + corner + z * z);
                    graph[j].emplace_back(i, 3 + corner + z * z);
                }
            }
        // Per-source relaxation, then collect maxima by identity.
        std::array<std::map<int, int>, N> scores;
        for (int a = 0; a < N; ++a)
            if (frame[a].value) {
                std::array<int, N> val{};
                val[a] = frame[a].value;
                std::queue<int> todo;
                todo.push(a);
                while (!todo.empty()) {
                    int i = todo.front();
                    todo.pop();
                    for (auto [j, w] : graph[i])
                        if (val[j] < val[i] - w) {
                            val[j] = val[i] - w;
                            todo.push(j);
                        }
                }
                for (int j = 0; j < N; ++j)
                    if (val[j] > 0) {
                        int &high = scores[j][frame[a].id];
                        high = std::max(high, val[j]);
                    }
            }
        for (int j = 0; j < N; ++j) {
            int one = 0, two = 0;
            for (auto [id, v] : scores[j]) {
                if (v > one) std::swap(one, v);
                two = std::max(two, v);
            }
            frame[j].value = (frame[j].value * 2 + one + two) / 4;
        }
    }
"""


def jobs():
    def source(body, post):
        header = '#pragma once\n#include "scene.hpp"\n'
        if post:
            header += "inline Film resolve(const Film& raw,int flags) {\n    Film out=raw;\n"
        else:
            header += "inline Image sample(const Scene& s,int flags) {\n    Image out(N);\n"
        return header + body + "    return out;\n}\n"

    def passes(first="", second=""):
        return {"sample.hpp": source(first, False), "resolve.hpp": source(second, True)}

    for title, skills, spec, scene, first, second, oracle, check, edits in (
        (
            "Clipped multisample history",
            ("edge rules", "translucent depth ties", "temporal clamping"),
            MSAA,
            TRIANGLES,
            RASTER,
            HISTORY,
            GATHER,
            SCATTER,
            (
                ("(flags & 1) ? 13 : 6", "6"),
                ("(flags & 2) ? -1 : 1", "1"),
                ("if (flags & 4)", "if(false)"),
            ),
        ),
        (
            "Voxel shadow transport",
            ("3D grid traversal", "shadow transmittance", "geodesic light"),
            TRANSPORT,
            GRID,
            DDA,
            GLOW,
            TICKS,
            RELAX,
            (("(flags & 1)", "false"), ("(flags & 2)", "false"), ("!(flags & 4)", "true")),
        ),
    ):
        yield Workload(
            title,
            "Implement both passes of the deterministic software renderer.",
            skills,
            spec,
            {"scene.hpp": SDK + scene, "main.cpp": DRIVER},
            passes(),
            passes(first, second),
            passes(oracle, check),
            14,
            tuple(("resolve.hpp" if i == 2 else "sample.hpp", *e) for i, e in enumerate(edits)),
        )
