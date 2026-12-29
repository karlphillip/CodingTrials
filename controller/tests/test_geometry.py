"""Independent numerical audit of CG-032. Uses only public project code."""
import cmath
import math
import unittest

from domains.graphics import joints


def best_error(a, b, goal, lo, hi, low, high):
    # At a fixed elbow the reachable wrist is a circular arc. Project onto
    # that arc and search the remaining scalar function without IK roots.
    def distance(elbow):
        v = a+b*cmath.exp(1j*elbow)
        direction = cmath.phase(goal*v.conjugate())
        if lo <= direction <= hi:
            return (abs(goal)-abs(v))**2
        return min(abs(v*cmath.exp(1j*s)-goal)**2 for s in (lo, hi))

    grid = [low+(high-low)*i/256 for i in range(257)]
    values = list(map(distance, grid))
    best = min(values)
    for i in range(1, len(grid)-1):
        if values[i] > min(values[i-1], values[i+1]):
            continue
        left, right = grid[i-1], grid[i+1]
        for _ in range(56):
            x, y = (2*left+right)/3, (left+2*right)/3
            if distance(x) < distance(y):
                right = y
            else:
                left = x
        best = min(best, distance((left+right)/2))
    return best


class Geometry(unittest.TestCase):
    def test_all_trajectories_against_independent_arc_projection(self):
        frames = 0
        for row in joints.cases():
            a,b,t,lo,hi,low,high = row[:7]
            poses = joints.oracle(row)
            self.assertEqual(len(poses), len(row)-9)
            for i in range(0, len(poses), 3):
                x,y,theta = row[i+9:i+12]
                s,e,w = poses[i:i+3]
                self.assertTrue(lo <= s <= hi and low <= e <= high)
                self.assertAlmostEqual(s+e+w, theta, places=12)
                target = complex(x,y)-t*cmath.exp(1j*theta)
                actual = a*cmath.exp(1j*s)+b*cmath.exp(1j*(s+e))
                expected = best_error(a,b,target,lo,hi,low,high)
                self.assertAlmostEqual(abs(actual-target)**2, expected, delta=2e-10)
                frames += 1
        self.assertEqual(frames, 218)

    def test_singular_free_shoulder_and_branch_continuity(self):
        # A zero target leaves shoulder unconstrained. The following exact IK
        # target has two solutions and must honor the previous elbow branch.
        for sign in (-1, 1):
            poses = joints.oracle([1,1,0,-2,2,-2,2,0.3,sign, 0,0,0, 1,1,0])
            self.assertAlmostEqual(poses[0], .3)
            self.assertAlmostEqual(poses[1], sign*2)
            self.assertAlmostEqual(poses[4], sign*math.pi/2)
