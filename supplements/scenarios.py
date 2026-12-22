"""Four paired scenarios per project. Public development examples stay untouched."""

import math
import random
from dataclasses import replace
from itertools import chain

from bench.tasks import fingerprint
from engineering import data


def flat(chunks):
    return list(chain.from_iterable(chunks))


def py11():
    for name, lag, items in [
        ("tie_order", 3, [(7, 9), (7, 2), (10, 4), (11, 6), (11, 1)]),
        ("ignore_duplicate_clock", 5, [(5, 0), (500, 0), (6, 8), (10, 12), (11, 1)]),
        ("late_id_reused", 4, [(22, 8), (17, 7), (18, 7), (23, 9), (23, 7)]),
        ("zero_lag", 0, [(i // 5, 500 - i) for i in range(75)]),
    ]:
        yield name, (lag, items), (lag, [(t + 1_000_000, k) for t, k in items])


def py12():
    chain_graph = [[]] + [[i - 1] for i in range(1, 200)]
    for name, graph, tx in [
        ("rollback", [[], [0], [1], [1, 2], []],
         [[[4, [0]], [0, [3]]], [[4, [0]]], [[1, []]]]),
        ("last_edit", [[], [0], [1], [2], []],
         [[[0, [3]], [1, []], [0, [4]]], [[2, [3]], [2, [4]]]]),
        ("reverse_closure", [[2], [0], [], [4], [1, 2], []],
         [[[2, [5]]], [[2, [5, 5]]], [[5, [3]]], [[4, [2]]]]),
        ("long_chain", chain_graph, [[[1, []]], [[1, [0]]], [[0, [199]]]]),
    ]:
        def redundant(xs):
            return list(reversed(xs)) + xs
        more = [[[i, redundant(adj)] for i, adj in group] for group in tx]
        yield name, (graph, tx), ([redundant(v) for v in graph], more)


def py13():
    for name, waves in [
        ("orphan_failure", [[[3, 3, 3], [0, 1, 2], [3]], [[3], [], []]]),
        ("shared_load", [[[2, 9, 2, 9, 2], [0, 3], []], [[9, 2, 9], [], [2]]]),
        ("retry_after_drain", [[[1, 1], [], [1]], [[], [], []], [[1, 1], [1], []]]),
        ("many_waiters", [[[i % 6 for i in range(60)], list(range(0, 60, 3)), [1, 4]]]),
    ]:
        # A bijection of all keys is simpler with a corresponding output transform.
        shifted = [[[k + 20 for k in ks], cancel, [k + 20 for k in err]]
                   for ks, cancel, err in waves]
        yield name, (waves,), (shifted,)


def py14():
    for name, runs, queries in [
        ("duplicate_limits", [[-5, 2], [0, 3], [5, 8], [11, 2]],
         [[-5, 0], [0, 5], [5, 11], [11, 12], [5, 5]]),
        ("reversed", [[-9, 13], [0, 2], [6, 500]], [[0, -9], [9, 6], [6, 0]]),
        ("read_budget", [[-30, 2], [7, 65535], [21, 256]], [[7, 8], [21, 22]]),
        ("between_keys", [[2 * i, i + 1] for i in range(64)],
         [[2 * i - 1, 2 * i + 1] for i in range(66)]),
    ]:
        yield name, (runs, queries), ([[v + 310, n] for v, n in runs],
                                    [[lo + 310, hi + 310] for lo, hi in queries])


def cp11():
    for name, w, h, n, pad in [
        ("tall", 1, 16, 5, 12), ("max_size", 16, 16, 3, 4),
        ("vector_moves", 6, 3, 33, 2), ("single_row", 11, 1, 7, 9)
    ]:
        def make(p):
            rows = [[(frame * 37 + row * 11 + i * 19) % 256 for i in range(w)] + [255] * p
                    for frame in range(n) for row in range(h)]
            return ([w, h, w + p, n] + flat(rows),)
        yield name, make(0), make(pad)


def cp12():
    for name, rounds in [
        ("duplicate_replay", [[(2, 30), (2, 35), (7, 1)], [(2, 35), (2, 22)], [(7, 1)]]),
        ("empty_rounds", [[(3, 0), (1, 93)], [], [], [(1, 0), (1, 93)], [(3, 1)]]),
        ("concurrent_max", [[(i % 5, i % 23) for i in range(81)], [(4, 22), (2, 24)]]),
        ("sparse_streams", [[(900, 2), (0, 0), (30, 2)], [(900, 2), (30, 3)], [(0, 0)]]),
    ]:
        def encode(reverse):
            row = [len(rounds)]
            for events in rounds:
                row += [len(events)] + flat([i, seq, 400 * i + seq] for i, seq in
                                           (reversed(events) if reverse else events))
            return (row,)
        yield name, encode(False), encode(True)


def cp13():
    def alloc(key, n, align=1):
        return [1, key, n, align]

    def free(key):
        return [0, key, 1, 1]

    for name, capacity, events in [
        ("exact_hole", 32, [alloc(1, 8), alloc(2, 8), free(1), alloc(3, 8, 8), alloc(4, 16)]),
        ("merge_neighbors", 64, [alloc(i, 8) for i in range(1, 6)] +
         [free(3), free(2), free(4), alloc(9, 24, 8), alloc(2, 24)]),
        ("failed_atomic", 17, [alloc(3, 1), alloc(5, 8, 8), alloc(3, 2),
                               alloc(2, 2, 64), alloc(8, 7), free(3), alloc(3, 1)]),
        ("large_sparse", 10**9, [alloc(1, 123), alloc(2, 4096, 64), alloc(3, 5),
                                 free(2), alloc(9, 4096, 64), free(1), alloc(2, 123)]),
    ]:
        other = [[op, i + 77, size, a] for op, i, size, a in events]
        yield name, ([capacity] + flat(events),), ([capacity] + flat(other),)


def cp14():
    for name, num, den, samples in [
        ("signed_half", 1, 2, [-3, 0, 3, 2, -3, -6, -7]),
        ("strong_upsample", 1, 32, [30000, -30000, 7, -4, 3, 1]),
        ("long_stride", 32, 3, [(i * 13) % 23 - 11 for i in range(100)]),
        ("coprime", 17, 19, [(-1)**i * i for i in range(33)]),
    ]:
        full = [num, den, len(samples)] + samples
        split = [num, den, 0] + flat([1, v, 0] for v in samples)
        yield name, (full,), (split,)


def cv11():
    # All marks are interior. Invalid background erases any new closing pixels.
    # A bent component can have a smaller left edge yet a later first pixel.
    for name, w, h, dx, dy, size, minimum in [
        ("bent_pair", 9, 7, 0, 0, 1, 1), ("threshold_and_offset", 14, 11, 3, 2, 2, 2),
        ("three_regions", 15, 9, 1, 1, 2, 1), ("filter_small", 12, 8, 1, 0, 1, 2)
    ]:
        marks = {(3, 1 + j) for j in range(size)} | {(7, j) for j in range(1, 6)}
        marks |= {(j, 5) for j in range(1, 7)}
        marks = {(x + dx, y + dy) for x, y in marks}
        if name == "three_regions":
            marks |= {(12, 2), (12, 3)}

        def image(pad):
            px = flat([130, 120, 150, 128] if (x, y) in marks or x >= w else [0, 0, 255, 0]
                      for y in range(h) for x in range(w + pad))
            return (w, h, w + pad, 150, minimum, px)
        yield name, image(0), image(4)


def cv12():
    boxes = [[5, -2, -2, 12, 8], [7, 2.25, 2, 3.75, 4.5], [8, 4, 2, 2, 4],
             [2, 5.25, 1.5, 9, 3.5], [3, 3, 4, 3, 7]]
    for name, w, h, u, v, a, b in [
        ("odd_horizontal", 13, 11, 12, 8, 9, 8), ("odd_vertical", 21, 13, 10, 11, 10, 6),
        ("both_odd", 43, 22, 12, 9, 9, 6), ("continuous_edges", 19, 17, 10, 10, 8, 8),
    ]:
        def make(dx, dy):
            shifted = [[i, x + dx, y + dy, r + dx, s + dy] for i, x, y, r, s in boxes]
            return ([w, h, u + 2 * dx, v + 2 * dy, a, b] + flat(shifted),)
        yield name, make(0, 0), make(3, 4)


def cv13():
    for name, tracks, hits, gate in [
        ("gate_equality", [[0, 2, 3, 1, 0, 2], [2, 1, 2, 0, 0, 1]], [[0, 7, 7], [2, 6, 2]], 25),
        ("lexicographic", [[1, 1, 1, 0, 0, 2]] * 4, [[1, 1, 1]] * 3, 0),
        ("cardinality_first", [[2, 6, 2, 0, 0, 0], [2, 5, 2, 0, 0, 1]],
         [[2, 5, 2], [2, 8, 2], [1, 6, 2]], 4),
        ("dense_twelve", [[0, i, 0, 1, 0, 2] for i in range(12)],
         [[0, i + 2, 0] for i in reversed(range(12))], 144),
    ]:
        def move(rows):
            return [[c, x + 17, y + 29, *tail] for c, x, y, *tail in rows]
        yield name, (tracks, hits, gate), (move(tracks), move(hits), gate)


def cv14():
    # Same geometry and output after changing pitch. Use exact rational ties
    # with non-power-of-two focal lengths on both axes, then two neighbors.
    for name, vertical, focal, center, pos, d, shift, dz in [
        ("half_x", False, 7, 0, 2, 4, -1, -2),
        ("half_y", True, 11, 0, 2, 6, -1, -4),
        ("below_half", False, 7, 0, 2, 4, -1, -1),
        ("above_half", True, 7, 0, 2, 5, -1, -1),
    ]:
        def make(pad):
            w, h = (2, 5) if vertical else (5, 2)
            x, y = (1, pos) if vertical else (pos, 1)
            offset = 1
            camera = ([4, focal, offset, center, 0, shift, dz] if vertical
                      else [focal, 4, center, offset, shift, 0, dz])
            pixels = flat([d if (i, j) == (x, y) else 0 for i in range(w)] + [97] * pad
                          for j in range(h))
            return ([w, h, w + pad] + camera + pixels,)
        yield name, make(0), make(3)


def cg11():
    unit = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0]
    shear = [1, -1, 0, 1, 0, 1, 0, 3, 0, 0, 1, -4]
    inv = [1, 1, 0, -4, 0, 1, 0, -3, 0, 0, 1, 4]
    flip = [-2, 0, 0, 7, 0, 3, 0, 4, 0, 0, -1, -2]
    for name, parents, matrices, edits in [
        ("cancel_shear", [1, -1], [shear, inv], [[1, unit], [1, inv]]),
        ("edit_parent", [2, 0, -1], [flip, unit, shear], [[2, flip], [0, inv]]),
        ("separate_roots", [2, -1, -1, 1], [flip, shear, inv, flip], [[1, unit], [2, shear]]),
        ("deep_chain", list(range(1, 128)) + [-1], [shear, inv] * 64, []),
    ]:
        boxes = [[i - 3, -2, 0, i, 4, 7] for i in range(len(parents))]

        def move(i, m):
            a = m.copy()
            if parents[i] == -1:
                for j, step in zip((3, 7, 11), (4, -6, 8)):
                    a[j] += step
            return a
        alt = [move(i, m) for i, m in enumerate(matrices)]
        yield name, (parents, matrices, boxes, edits), (
            parents, alt, boxes, [[i, move(i, m)] for i, m in edits])


def cg12():
    for name, rot, delta in [
        ("tiny_offset", [1, 0, 0, 0, 1, 0, 0, 0, 1], [1/65536, 1/8192, 3]),
        ("near_equality", [0, 1, 0, -1, 0, 0, 0, 0, 1], [1/131072, 2, 1]),
        ("rotated_depth", [0, 0, 1, 0, 1, 0, -1, 0, 0], [-4, 2, -1/131072]),
        ("mixed_depth", [1, 0, 0, 0, 0, -1, 0, 1, 0], [1/32768, 3, 0]),
    ]:
        def make(q):
            camera = [q, -q, q]
            return (camera + rot + [1900, 1700, 800, 620, 1] + camera + delta +
                    camera + [0, 0, 0] + [q - 1, 2 - q, q + 1] + [0.25, 0.5, 0.125],)
        yield name, make(0), make(10**12)


def cg13():
    for name, x, y, z, var, u, v in [
        ("cross_terms", 2, -2, 4, 0.125, 7, 3),
        ("splat_center", -1, 2, 2, 0.5, -4, 6),
        ("grazing", 7, -6, 1, 2, 55, -34),
        ("far_and_culled", -1, -1, 128, 0.25, 0, 1),
    ]:
        gs = [[x, y, z, 2, 0.25, 0.5, 3, -0.75, 4, 0.8],
              [x, y, -z, 1, 0, 0, 1, 0, 1, 1],
              [0, 0, z, 2, -0.25, 0, 1, 0, 2, 0.6]]
        yield name, ([8, 6, 0, 0, var], [u, v], gs), ([8, 6, 64, 32, var], [u + 64, v + 32], gs)


def cg14():
    for name, vertices in [
        ("negative_near", [[-1, 0, -1, 4, 3], [1, 1, 2, 3, -1], [0, -1, 1, 2, 4]]),
        ("on_plane", [[-1, 0, 0, 2, 1], [1, 1, -2, 4, 2], [0, -1, 1, 3, 6]]),
        ("far_and_side", [[-3, 0, 1, 2, 8], [1, 0, 5, 3, 6], [0, 1, 2, 5, -2]]),
        ("all_behind", [[0, 1, -1, 2, 3], [1, 0, -2, 4, 5], [-1, -1, -1, 3, 7]]),
    ]:
        scaled = [[x*2, y*2, z*2, w*2, u] for x, y, z, w, u in vertices]
        yield name, (flat(vertices),), (flat(scaled),)


def canonical(key, values, second):
    if key == "cp14":
        return [v for v in values if v != -99999]
    if second and key == "py13":
        return [v - 20 if v >= 100 else v for v in values]
    if second and key == "cg11":
        return [v - (4, -6, 8)[i % 3] for i, v in enumerate(values)]
    if second and key == "cg14":
        return [v * 2 if i % 5 in (3, 4) else v for i, v in enumerate(values)]
    return values


PAIRS = {f.__name__: f for f in (py11, py12, py13, py14, cp11, cp12, cp13, cp14,
                                 cv11, cv12, cv13, cv14, cg11, cg12, cg13, cg14)}


def build(task):
    key = task.id
    cases, expected, labels = [], [], []
    _, _, oracle = data.SPECS[key](random.Random(0))
    seen = {fingerprint(c) for c in task.cases}
    for name, original, changed in PAIRS[key]():
        for suffix, args in [("base", original), ("variant", changed)]:
            if fingerprint(args) in seen:
                raise ValueError(f"{key} repeated input {name} {suffix}")
            seen.add(fingerprint(args))
            labels.append(name + "/" + suffix)
            cases.append(args)
            expected.append(oracle(*args))
        a = canonical(key, expected[-2], False)
        b = canonical(key, expected[-1], True)
        if len(a) != len(b) or any(not math.isclose(x, y, abs_tol=1e-10, rel_tol=0)
                                   for x, y in zip(a, b)):
            raise ValueError(f"{key} failed paired oracle check {name}")
    if len(labels) != 8 or len(set(labels)) != 8:
        raise ValueError(key + " needs four distinct pairs")
    return replace(task, cases=cases, expected=expected, dev=0), labels


# Each edit creates a specific, executable mistake in the trusted reference.
# A build failure or exception cannot satisfy a mutation check.
MUTATIONS = {
    "py11": ("release boundary early", "self.pending[0][0] <", "self.pending[0][0] <="),
    "py12": ("skip transitive invalidation", "if dirty & updated[i]:", "if False:"),
    "py13": ("propagate waiter cancellation", "await asyncio.shield(task)", "await task"),
    "py14": ("include upper endpoint", "bisect_left(index, high, first)",
             "bisect_left(index, high + 1, first)"),
    "cp11": ("ignore stride", "row*pitch", "row*width"),
    "cp12": ("accept duplicate sequence", "emitted.at(id)>=seq", "emitted.at(id)>seq"),
    "cp13": ("skip exact-fit holes", "size<=b.start-cursor", "size<b.start-cursor"),
    "cp14": ("round ties to even", "std::round(weighted/den)", "std::nearbyint(weighted/den)"),
    "cv11": ("sort by bounding-box corner", "for label in dict.fromkeys(labels.ravel().tolist()):",
             "for label in sorted(range(1, len(stats)), key=lambda i: (stats[i, 1], stats[i, 0])):"),
    "cv12": ("use fractional padding", "(canvas-resized)/2", "(canvas-resized)/2.0"),
    "cv13": ("drop exact gate matches", "cost > gate2", "cost >= gate2"),
    "cv14": ("lose a half-pixel through early division",
             "((x-r.cx)*raw+r.fx*r.tx)/z+r.cx+0.5));\n        int v=int(std::floor(((y-r.cy)*raw+r.fy*r.ty)/z",
             "r.fx*((x-r.cx)*raw/r.fx+r.tx)/z+r.cx+0.5));\n        int v=int(std::floor(r.fy*((y-r.cy)*raw/r.fy+r.ty)/z"),
    "cg11": ("ignore negative scale in extents", "abs(a) * b", "a * b"),
    "cg12": ("add offset before rebasing", "((origin[k]-e.position[k])+offset[k])",
             "((origin[k]+offset[k])-e.position[k])"),
    "cg13": ("omit off-axis cross terms", "xy - b * xz - a * yz + a * b * zz", "xy + a * b * zz"),
    "cg14": ("use a symmetric Z volume", "if(plane==4) return v[2];", "if(plane==4) return v[2]+v[3];"),
}


def mutant(t):
    _, before, after = MUTATIONS[t.id]
    files = t.correct.copy()
    f = "engine.py" if t.lang == "py" else "src/engine.cpp"
    if files[f].count(before) != 1:
        raise ValueError(t.id + " reference drift")
    files[f] = files[f].replace(before, after)
    return files
