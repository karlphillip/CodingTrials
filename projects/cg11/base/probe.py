from engine import bounds


def solve(parents, local, boxes, edits):
    out = bounds(parents, local, boxes)
    for i, transform in edits:
        local[i] = transform
        out += bounds(parents, local, boxes)
    return out
