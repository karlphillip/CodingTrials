import numpy as np
from engine import locate


def solve(width, height, stride, cutoff, min_area, data):
    return locate(np.asarray(data, dtype=np.uint8), width, height, stride, cutoff, min_area)
