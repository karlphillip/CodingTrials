def bounds(parents, local, boxes):
    out = []
    for m, box in zip(local, boxes):
        for i in range(6):
            out.append(box[i] + m[4 * (i % 3) + 3])
    return out
