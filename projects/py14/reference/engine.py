from bisect import bisect_left


def select(index, queries):
    out = []
    for low, high in queries:
        first = bisect_left(index, low)
        last = bisect_left(index, high, first) if high > low else first
        out.extend([first, last])
    return out
