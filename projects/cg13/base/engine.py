import math


def sample(camera, pixel, g):
    fx, fy, cx, cy, var = camera
    x, y, z, xx, xy, xz, yy, yz, zz, opacity = g
    if z <= 0:
        return [0] * 4
    a = 1 / (var + xx * (fx / z) ** 2)
    b = 1 / (var + yy * (fy / z) ** 2)
    dx, dy = pixel[0] - cx - fx * x / z, pixel[1] - cy - fy * y / z
    return [a, 0, b, opacity * math.exp(-0.5 * (a * dx * dx + b * dy * dy))]
