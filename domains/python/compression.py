"""Minimum-cost LZ parsing with overlapping copies and a reusable distance."""
from inspect import getsource
from random import Random

from controller.expanded import python_project
from controller.challenge import variant


def cases():
    for k in range(28):
        rng = Random(4000+k)
        seq = [rng.randrange(16) for _ in range(3+k%6)]
        if k != 7:
            for _ in range(1+k//4):
                d = rng.randrange(1, min(10, len(seq))+1)
                for _ in range(rng.randrange(3, 11)):
                    seq.append(seq[-d])
                seq.append(rng.randrange(4))
        yield [10, *seq]


def encode(a):
    window, src = a[0], a[1:]
    paths = [{} for _ in range(len(src)+1)]
    paths[0][0] = (0, 0, ())
    for i, x in enumerate(src):
        matches = []
        for d in range(1, min(window, i)+1):
            for size in range(1, min(12, len(src)-i)+1):
                if src[i+size-1] != src[i+size-1-d]:
                    break
                if size >= 3:
                    matches.append((d, size))
        for prev, (bits, count, path) in paths[i].items():
            options = [(prev, 1, 5, (0, x))]
            for d, length in matches:
                options.append((d, length, 11, (1, d, length)))
                if prev == d:
                    options.append((d, length, 6, (2, length)))
            for nxt, length, cost, token in options:
                candidate = (bits+cost, count+1, path+token)
                dest = paths[i+length]
                dest[nxt] = min(candidate, dest.get(nxt, candidate))
    bits, count, path = min(paths[-1].values())
    return [bits, count, *path]


def suffix(a):
    from functools import lru_cache

    @lru_cache(None)
    def opt(pos, remembered):
        if pos == len(a):
            return 0, 0, ()
        b, c, data = opt(pos+1, remembered)
        best = b+5, c+1, (0, a[pos])+data
        for distance in range(1, min(a[0]+1, pos)):
            for n in range(3, min(len(a)-pos, 12)+1):
                if a[pos:pos+n] != a[pos-distance:pos-distance+n]:
                    break
                b, c, data = opt(pos+n, distance)
                if distance == remembered:
                    item = b+6, c+1, (2, n)+data
                else:
                    item = b+11, c+1, (1, distance, n)+data
                best = min(item, best)
        return best
    b, c, data = opt(1, 0)
    return [b, c, *data]


def build():
    code = getsource(encode).replace("encode(", "process(")
    other = getsource(suffix).replace("suffix(", "process(")
    edits = {"overlap": ("min(12, len(src)-i)", "min(d, 12, len(src)-i)"),
             "reuse": ("if prev == d:", "if False:"),
             "greedy": ("in matches:", "in sorted(matches, key=lambda x: -x[1])[:1]:")}
    return python_project("PY-046", "Optimize a sliding-window encoding with repeat distances", """
    process receives [window,*symbols] with window 1..16 and 1..96 symbols
    in 0..15. Encode the sequence starting with empty output and no remembered
    distance. Literal [0,x] appends x for 5 bits, preserving the distance.
    Copy [1,d,n] costs 11 bits, remembers d and appends n symbols one at a time,
    each taken d positions back in the growing output. Copies may overlap.
    Distance d is positive and at most both window and the already decoded size.
    Repeat [2,n] costs 6 bits and copies using the remembered distance, which
    must exist. Both copy lengths n are 3..12 inclusive. Minimize total bits,
    then command count, then the lexicographic order of the flattened integer
    command stream. Return [bits,commandCount,*flattenedCommands].
    """, cases(), suffix, code, other,
        """def process(a):
    stream = []
    for x in a[1:]:
        stream.extend([0, x])
    return [5*(len(a)-1), len(a)-1, *stream]
""", {name: variant(code, edit) for name, edit in edits.items()})
