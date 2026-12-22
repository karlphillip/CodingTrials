def select(index, queries):
    out = []
    for low, high in queries:
        left = right = 0
        for i in range(len(index)):
            value = index[i]
            left += value < low
            right += value < high
        out.extend([left, max(left, right)])
    return out
