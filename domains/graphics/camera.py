"""CG-008. The oracle uses exact rational absolute positions, unlike the C++ kernels."""

from fractions import Fraction

from controller.challenge import project, variant


def rotate(q, v):
    x, y, z, w = q
    d = x*x + y*y + z*z + w*w
    columns = ((d-2*(y*y+z*z), 2*(x*y+w*z), 2*(x*z-w*y)),
               (2*(x*y-w*z), d-2*(x*x+z*z), 2*(y*z+w*x)),
               (2*(x*z+w*y), 2*(y*z-w*x), d-2*(x*x+y*y)))
    return [sum(c[i]*t for c, t in zip(columns, v))/d for i in range(3)]


def oracle(row):
    a = list(map(Fraction, row))
    def world(i):
        local = rotate(a[i+6:i+10], a[i+10:i+13])
        return [a[i+j]+a[i+3+j]+local[j] for j in range(3)]
    p, c = world(0), world(13)
    inv = [-u for u in a[19:22]] + [a[22]]
    out = []
    for frame in (0, 1):
        ray = [p[j] - c[j] - frame*a[26+j] for j in range(3)]
        x, y, z = rotate(inv, ray)
        if z <= 1:
            raise ValueError("Camera fixture is behind the near plane")
        out.extend([a[29]*x/z + a[31], a[30]*y/z + a[32], z])
    return list(map(float, out))


def cases():
    for k in range(28):
        # Ten stress views repeat earlier trajectories under distant origins.
        i = k if k < 18 else k-17
        origin = [0, 2**35, -2**41, 2**43][i % 4]
        if k >= 18:
            origin = (-1)**i * 2**45
        q = [0, 0, 0, 1] if i in (0, 7, 8, 16) else [i % 5-2, 1, -3, 12]
        r = [0, 0, 0, 1] if i in (0, 8, 16, 17) else [1, i % 3-1, 2, 15]
        # The same relative translation can be split between cells and offsets.
        shift = (i % 3-1)*8192 if i else 0
        yield [origin+shift, -origin, origin+64, 1-shift, i/16, i % 7,
               *q, 1+i/1024, -2, 5, origin, -origin, origin, 0, -0.5, 0.25,
               *r, 1/8, i/64, -2, i/32768, -i/65536, i/131072,
               1250+i, 1200, 640, 360]


SPEC = """
A tracked vessel and camera use independently rebased parent frames. Fix the two-frame
landmark projection in engine.hpp. The locked consumer calls project(a) with 33 doubles.
Two 13-value records start at 0 (landmark) and 13 (camera). Each contains an integral
world origin O[3], a world-axis offset T[3], a nonzero quaternion Q[4] in xyzw order,
and a parent-local point L[3]. The world position is O + T + rotate(Q,L).
Use normalized active right-handed rotations. The camera looks along its local +Z.
Entries 26..28 are the camera's second-frame translation in WORLD axes, applied once.
The landmark and both orientations stay fixed. Entries 29..32 are fx, fy, cx, cy.

For each frame transform landmark minus camera by the inverse camera rotation. Return
[u0,v0,z0,u1,v1,z1], where u=fx*x/z+cx, v=fy*y/z+cy. Depth is always >1 m.
Origins up to 2^46 m are close to each other (within 65536 m). Offsets and local
coordinates are bounded by 65536 m. Preserve submillimeter motion through rebasing.
"""

HEADER = """#pragma once
#include "types.hpp"
#include <array>
using V = std::array<double,3>;
"""

ROTATE = """
inline V rotate(const Row& a, int k, V v, bool inverse) {
    double x=a[k], y=a[k+1], z=a[k+2], w=a[k+3]*(inverse ? -1 : 1);
    double s=2/(x*x+y*y+z*z+w*w);
    V t{s*(y*v[2]-z*v[1]),s*(z*v[0]-x*v[2]),s*(x*v[1]-y*v[0])};
    return {v[0]+w*t[0]+y*t[2]-z*t[1], v[1]+w*t[1]+z*t[0]-x*t[2],
            v[2]+w*t[2]+x*t[1]-y*t[0]};
}
"""

PROJECT = """
inline Row project(const Row& a) {
    auto offset = [&](int k) {
        return rotate(a,k+6,{a[k+10],a[k+11],a[k+12]},false);
    };
    V p=offset(0), c=offset(13);
    Row out;
    for (int f=0; f<2; ++f) {
        V d{};
        for (int j=0; j<3; ++j)
            d[j]=(a[j]-a[13+j])+(a[3+j]-a[16+j])+p[j]-c[j]-f*a[26+j];
        V v=rotate(a,19,d,true);
        out.insert(out.end(), {a[29]*v[0]/v[2]+a[31],a[30]*v[1]/v[2]+a[32],v[2]});
    }
    return out;
}
"""

MATRIX = """
inline V rotate(const Row& a, int k, V v, bool inverse) {
    std::array<double,4> q{a[k],a[k+1],a[k+2],a[k+3]};
    double d=0;
    for (auto x:q) d+=x*x;
    V u{};
    for(int i=0;i<3;i++) {
        int j=(i+1)%3, l=(i+2)%3;
        double w=inverse ? -q[3]:q[3];
        u[i]=v[i]+2*((q[i]*q[j]-w*q[l])*v[j]+(q[i]*q[l]+w*q[j])*v[l]
                    -(q[j]*q[j]+q[l]*q[l])*v[i])/d;
    }
    return u;
}
"""


START = HEADER + """
inline Row project(const Row& a) {
    Row out;
    for(int frame=0;frame<2;++frame){
        V v{};
        for(int j=0;j<3;++j) {
            double world=a[j]+a[3+j]+a[10+j];
            double eye=a[13+j]+a[16+j]+a[23+j]+frame*a[26+j];
            v[j]=world-eye;
        }
        out.insert(out.end(),{a[29]*v[0]/v[2]+a[31], a[30]*v[1]/v[2]+a[32], v[2]});
    }
    return out;
}
"""


def build():
    good = HEADER + ROTATE + PROJECT
    return project("CG-008", "Camera jitter across nested world origins", SPEC, cases(), oracle,
                   '#include "engine.hpp"\nRow solve(const Row& a) { return project(a); }',
                   good, HEADER + MATRIX + PROJECT, START, {
                       "forward_view": variant(good, ("19,d,true", "19,d,false")),
                       "ignore_motion": variant(good, ("-f*a[26+j]", "")),
                       "early_add": variant(good, ("(a[j]-a[13+j])+(a[3+j]-a[16+j])+p[j]-c[j]",
                                                  "(a[j]+a[3+j]+p[j])-(a[13+j]+a[16+j]+c[j])")),
                   }, floating=True)
