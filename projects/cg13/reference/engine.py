import math


def sample(camera, pixel, g):
    fx, fy, cx, cy, var = camera
    x, y, z, xx, xy, xz, yy, yz, zz, opacity = g
    if z <= 0:
        return [0] * 4
    a, b = x / z, y / z
    sx, sy = fx / z, fy / z
    m = sx * sx * (xx - 2 * a * xz + a * a * zz) + var
    n = sx * sy * (xy - b * xz - a * yz + a * b * zz)
    p = sy * sy * (yy - 2 * b * yz + b * b * zz) + var
    det = m * p - n * n
    q, r, s = p / det, -n / det, m / det
    dx, dy = pixel[0] - cx - fx * a, pixel[1] - cy - fy * b
    return [q, r, s, opacity * math.exp(-0.5 * (q * dx * dx + 2 * r * dx * dy + s * dy * dy))]
