def associate(tracks, hits, gate2):
    used = set()
    result = []
    for c, x, y, u, v, age in tracks:
        opts = [
            ((a - x - age * u) ** 2 + (b - y - age * v) ** 2, i)
            for i, (tag, a, b) in enumerate(hits)
            if tag == c and i not in used
        ]
        cost, i = min(opts, default=(gate2 + 1, -1))
        if cost <= gate2:
            used.add(i)
            result.append(i)
        else:
            result.append(-1)
    return result
