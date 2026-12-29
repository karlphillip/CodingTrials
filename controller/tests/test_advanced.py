"""Challenge 3 contracts and cross-checks independent of model inference."""

from itertools import permutations
from random import Random
import unittest

from controller import advanced, expanded, scope
from domains.cpp import transient
from domains.graphics import raster
from domains.python import dispatch
from domains.vision import stereo
from controller.challenge import controls
from controller.tests.test_lab import answer


class Projects(unittest.TestCase):
    def test_collection(self):
        full = advanced.suite()
        self.assertEqual(full[:16], expanded.suite())
        self.assertEqual(len({t.id for t in full}), 20)
        self.assertEqual(advanced.suite(True), full[-4:])
        self.assertNotEqual(controls.code_id("challenge-3"), controls.code_id("challenge-2"))
        for d in scope.CORE:
            t, = scope.projects(d, True, "challenge-3")
            self.assertEqual(len(scope.projects(d, False, "challenge-3")), 5)
            self.assertEqual(t.parse(answer(t)), t.correct)
            self.assertNotIn(next(iter(t.correct.values())), t.prompt())
            self.assertEqual(len(t.controls), 4)
            self.assertEqual(len(t.expected), 28)

    def test_dispatch_brute_force(self):
        rng = Random(541)
        for _ in range(32):
            jobs = [(rng.randrange(7), rng.randrange(1,4), rng.randrange(4,13),
                     rng.randrange(1,5), rng.randrange(2), rng.randrange(1<<j)) for j in range(5)]
            best = (0,0,())
            for perm in permutations(range(5)):
                clock = mode = gain = mask = 0
                for i, index in enumerate(perm):
                    release,cost,deadline,value,target,req = jobs[index]
                    clock = max(release, clock+2*(mode != target))+cost
                    if clock > min(10, deadline) or req & ~mask:
                        break
                    gain += value
                    mode = target
                    mask |= 1 << index
                    best = min(best, (-gain, clock, perm[:i+1]))
            row = [10,2,0]+[v for job in jobs for v in job]
            self.assertEqual(dispatch.search(row), [-best[0],best[1],*best[2]])
            self.assertEqual(dispatch.search(row), dispatch.frontier(row))

    def test_masked_paths(self):
        rng = Random(7142)
        for _ in range(80):
            w,h = rng.randrange(1,13),rng.randrange(1,8)
            row = [w,h,rng.randrange(2,9),1,7,rng.randrange(9)]
            row += [rng.choice([-1,0,2,4,8,16]) for _ in range(w*h*2)]
            self.assertEqual(stereo.accumulate(row), stereo.scan(row))

    def test_transient_alignment(self):
        # Touching lifetimes may alias. Peak exactly fits the arena.
        row = [6,0,1,1,2, 0,3,2,1, 0,1,3,1, 1,4,4,4]
        self.assertEqual(transient.oracle(row), [0,6,4,0,0])
        self.assertEqual(transient.oracle([5]+row[1:]), [0,-1])

    def test_triangle_ownership_and_equal_depth(self):
        a,b,c,d = [[x,y,1,1,42] for x,y in [(0,0),(4,0),(4,4),(0,4)]]
        for first in (a+b+c, c+b+a):
            self.assertEqual(raster.oracle([1,1]+first+a+c+d+first),
                             [0,42,0,42,1,42,0,42])
