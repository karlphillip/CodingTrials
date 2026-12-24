import cv2
import numpy as np


def locate(data, width, height, stride, cutoff, min_area):
    pixels = data[: width * height * 4].reshape(height, width, 4)
    mask = (pixels[:, :, 2] > cutoff).astype(np.uint8)
    closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    _, _, stats, _ = cv2.connectedComponentsWithStats(closed)
    result = []
    for x, y, w, h, area in stats[1:].tolist():
        if area >= min_area:
            result += [x, y, x + w, y + h, area]
    return result
