from engine import sample


def solve(camera, pixel, gaussians):
    values = []
    for g in gaussians:
        values += sample(camera, pixel, g)
    return values
