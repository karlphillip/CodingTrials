import cv2
import numpy as np


def locate(data, width, height, stride, cutoff, min_area):
    pixels = data.reshape(height, stride, 4)[:, :width].astype(np.int16)
    b, g, r, a = cv2.split(pixels)
    ok = a >= 128
    start = ok & (r >= cutoff) & (r - b >= 20) & (r - g >= 20)
    closed = cv2.morphologyEx(
        start.astype(np.uint8),
        cv2.MORPH_CLOSE,
        np.ones((3, 3), np.uint8),
        borderType=cv2.BORDER_CONSTANT,
        borderValue=0,
    )
    closed[~ok] = 0
    _, labels, stats, _ = cv2.connectedComponentsWithStats(closed, connectivity=8)
    result = []
    for label in dict.fromkeys(labels.ravel().tolist()):
        if label:
            x, y, w, h, area = stats[label].tolist()
            if area >= min_area:
                result += [x, y, x + w, y + h, area]
    return result
