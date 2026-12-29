"""CG-024. Tabulated samples from a mixed discrete and continuous lighting proposal."""

import math
from decimal import Decimal, localcontext

from controller.challenge import project, variant


def oracle(row):
    with localcontext() as ctx:
        ctx.prec = 70
        nl, nb, mix, albedo, exposure = map(Decimal, row[:5])
        rgb = [Decimal(0)]*3
        for i in range(5, len(row), 11):
            light, point, visible, cosine, dist, lp, bp, mass, *energy = map(Decimal, row[i:i+11])
            if not visible or cosine <= 0:
                continue
            if point:
                if not light or mix*mass == 0:
                    continue
                scale = 1/(nl*mix*mass*dist*dist)
            else:
                x, y = nl*(1-mix)*lp, nb*bp
                if not (x or y):
                    continue
                scale = (x if light else y)/(x*x+y*y)
            for k in range(3):
                rgb[k] += scale*cosine*energy[k]
        return [float(v*albedo*exposure/Decimal(math.pi)) for v in rgb]


def cases():
    for i in range(28):
        nl, nb = 1+i % 4, 1+(i*3) % 5
        mix = [0, .35, 1, .75, .125][i % 5]
        row = [nl, nb, mix, .8, 1+i/8]
        for j in range(nl+nb):
            light = int(j < nl)
            point = int(mix == 1 and light or mix > 0 and j % 3 == 0)
            q = [0.25, 1.0, .01, 2.5][(i+j) % 4]
            b = .5 if (i+j) % 7 else 0
            if i >= 18 and j == nl:
                q, b, point = 1e175, 3e175, 0
            if i > 0 and j == nl+1 and i % 2:
                q = b = 0
            row.extend([light, point, int((i+j) % 6 != 5), [-.2,.1,.7,1][(i+j+2) % 4],
                        1+i % 7, q, b, .25 if j % 2 else .75, 4+i, 2+j, 1])
        yield row


SPEC = """
Implement a batched direct-light estimator with the power heuristic (exponent 2).
The row starts with nLight, nBSDF (both positive), point-mixture probability m in [0,1],
diffuse albedo and exposure. Next are nLight+nBSDF records of 11 numbers:
[lightDraw, pointEvent, visible, cosTheta, distance, pEnv, pBSDF, pointMass, R,G,B].
Flags are 0/1. RGB is incident radiance for environment directions and source intensity
for point events. Use the positive cosine, visibility, Lambertian albedo/pi and exposure.
Only point events have inverse-square attenuation (distance >0). No clamping or gamma.

The light sampler chooses a point with probability m, then uses its conditional mass.
Its remaining probability selects the environment with conditional solid-angle PDF pEnv.
The BSDF has solid-angle PDF pBSDF and no point mass. Evaluate competing probabilities
in the same measure. A point hit tagged as a BSDF draw contributes zero. Include sample
counts in MIS weights and average each technique over its original draw count, even for
invalid or occluded draws. A zero generating probability contributes zero. PDFs can be
as large as 1e180. Finite output is guaranteed for correct arithmetic. Return summed RGB.
"""

HEAD = """#pragma once
#include "types.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>
inline Row integrate(const Row& a) {
    Row rgb(3);
    for (std::size_t i=5;i<a.size();i+=11) {
        bool light=a[i], delta=a[i+1];
        if (!a[i+2] || a[i+3]<=0) continue;
        double l=a[0]*(delta ? a[2]*a[i+7] : (1-a[2])*a[i+5]);
        double b=delta ? 0 : a[1]*a[i+6];
"""
WEIGHTS = """        double m=std::max(l,b);
        if (!m) continue;
        l/=m; b/=m;
        double scale=(light?l:b)/(l*l+b*b)/m;
"""
TAIL = """        if (delta) scale/=a[i+4]*a[i+4];
        for (int k=0;k<3;++k) rgb[k]+=a[i+8+k]*a[i+3]*scale;
    }
    for (double& e:rgb) e*=a[3]*a[4]/std::numbers::pi;
    return rgb;
}
"""


def build():
    good = HEAD + WEIGHTS + TAIL
    alternate = HEAD + """        double p=std::hypot(l,b);
        if (!p) continue;
        double scale=((light?l:b)/p)/p;
""" + TAIL
    starter = HEAD + """        double pdf=light?l:b;
        if(!pdf) continue;
        double scale=1/pdf;
""" + TAIL
    return project("CG-024", "Balance environment and point light samples", SPEC, cases(), oracle,
                   '#include "engine.hpp"\nRow solve(const Row& a) { return integrate(a); }',
                   good, alternate, starter, {
                       "no_mixture": variant(good, ("(1-a[2])*a[i+5]", "a[i+5]")),
                       "mixed_measures": variant(good, ("delta ? 0 : a[1]", "a[1]")),
                       "no_falloff": variant(good, ("if (delta) scale/=a[i+4]*a[i+4];", "")),
                   }, floating=True)
