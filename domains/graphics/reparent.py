"""Hierarchical affine edits, independent rational oracle and world-space probes."""
from fractions import Fraction
from itertools import product
from random import Random

from controller.challenge import project, variant


def cases():
    for k in range(28):
        rng = Random(50100+k)
        target = (0, 3, 4, 5, -1, 2, 1)[k % 7]
        row = [target]
        for i in range(6):
            sx = -1 if (k+i) % 3 == 0 else 2
            sy = 1 + (k+i) % 3
            sz = 0 if i == 5 else 1 + i % 2
            x, y, z = (rng.randrange(-9, 10) for _ in range(3))
            shear = rng.choice([-2, 1, 3]) if k % 7 else 0
            row += ([0, -sy, shear, x, sx, shear, 0, y, 0, 0, sz, z] if k % 2 else
                    [sx, shear, 0, x, 0, sy, shear, y, 0, 0, sz, z])
        yield row


def mul(a, b):
    return [[sum(x*y for x, y in zip(row, col)) for col in zip(*b)] for row in a]


def oracle(row):
    # The subtree 1 -> 2 -> 4 must never change its world geometry.
    data = list(map(Fraction, row[1:]))
    local = [[data[j:j+4] for j in range(i, i+12, 4)]+[[0, 0, 0, 1]]
             for i in range(0, 72, 12)]
    root = local[0]
    child = mul(root, local[1])
    leaf = mul(mul(child, local[2]), local[4])
    t = row[0]
    success = t in (-1, 0, 3)
    updated = local[1]
    if t == -1:
        updated = child
    if t == 3:
        # New local = inverse(local[3]) * local[1]. Common root cancels.
        aug = [a+b for a, b in zip(local[3][:3], local[1][:3])]
        for r in aug:
            r[7] -= r[3]
        for i in range(3):
            j = next(j for j in range(i, 3) if aug[j][i])
            aug[i], aug[j] = aug[j], aug[i]
            aug[i] = [v/aug[i][i] for v in aug[i]]
            for j in range(3):
                if i != j:
                    aug[j] = [v-aug[j][i]*u for v, u in zip(aug[j], aug[i])]
        updated = [r[4:] for r in aug]
    corners = [mul(leaf, [[x], [y], [z], [1]]) for x, y, z in product((-1, 1), repeat=3)]
    result = [int(success), t if success else 0, *sum(updated[:3], [])]
    result += [op(v[i][0] for v in corners) for op in (min, max) for i in range(3)]
    # Transformed oriented normal, i.e. cross of the first two tangent columns.
    result += [leaf[j][0]*leaf[l][1]-leaf[j][1]*leaf[l][0] for j, l in ((1, 2), (2, 0), (0, 1))]
    return list(map(float, result))


SPEC = """
Implement bool move(Scene&,int child,int target) in engine.hpp. Matrices
are row-major 3x4 affine maps on column vectors with implicit last row
[0,0,0,1]. Parent -1 means world. Change just the child's parent and its
local matrix so all world-space geometry is preserved. Keep shear and
reflections. Reject a cycle (including self) or a singular destination
without mutating anything. A no-op with an invertible parent succeeds.
Indices are valid and the initial graph is acyclic. Nonsingular transforms
are well-conditioned. The consumer moves node 1 under row[0] in a six-node
scene, reading six local matrices after the target. It reports success,
parent, new local coefficients, world bounds of the leaf's unit cube
[-1,1]^3 and its oriented XY area vector. Do not edit unrelated nodes.
"""
API = """#pragma once
#include "types.hpp"
#include <array>
#include <cmath>
#include <algorithm>
using Mat=std::array<double,12>;
struct Node { int parent; Mat local; };
using Scene=std::array<Node,6>;
constexpr Mat identity{1,0,0,0,0,1,0,0,0,0,1,0};
inline Mat compose(const Mat& a,const Mat& b){
    Mat c{};
    for(int i=0;i<3;i++) for(int j=0;j<4;j++){
        for(int k=0;k<3;k++) c[4*i+j]+=a[4*i+k]*b[4*k+j];
        if(j==3) c[4*i+j]+=a[4*i+3];
    }
    return c;
}
inline Mat world(const Scene& scene,int i){
    Mat m=identity;
    for(int count=0;i>=0 && count<6;++count){
        m=compose(scene.at(i).local,m);
        i=scene.at(i).parent;
    }
    return m;
}
"""

CONSUMER = """#include "engine.hpp"
Row solve(const Row& r){
    Scene s{};
    int parents[]={-1,0,1,0,2,0};
    for(int i=0;i<6;i++){
        s[i].parent=parents[i];
        std::copy_n(r.begin()+1+i*12,12,s[i].local.begin());
    }
    auto before=s;
    bool ok=move(s,1,int(r[0]));
    for(int i=0;i<6;i++) if(i!=1 &&
        (s[i].parent!=before[i].parent || s[i].local!=before[i].local)) return {-7};
    Row out{double(ok),double(s[1].parent)};
    out.insert(out.end(),s[1].local.begin(),s[1].local.end());
    Mat m=world(s,4);
    for(int sign:{-1,1}) for(int i:{0,4,8})
        out.push_back(m[i+3]+sign*(std::abs(m[i])+std::abs(m[i+1])+std::abs(m[i+2])));
    for(int i:{0,1,2}){
        int a=4*((i+1)%3), b=4*((i+2)%3);
        out.push_back(m[a]*m[b+1]-m[a+1]*m[b]);
    }
    return out;
}
"""

HEAD = """#pragma once
#include "scene.hpp"
inline bool move(Scene& s,int c,int t){
    for(int p=t;p!=-1;p=s[p].parent) if(p==c) return false;
    auto a=world(s,t), b=world(s,c);
"""
END = """    s[c]={t,b};
    return true;
}
"""
REFERENCE = HEAD + """    for(int i:{3,7,11}) b[i]-=a[i];
    for(int k=0;k<3;k++){
        int r=k;
        for(int i=k+1;i<3;i++) if(std::abs(a[4*i+k])>std::abs(a[4*r+k])) r=i;
        for(auto m:{&a,&b}) for(int j=0;j<4;j++) std::swap((*m)[4*r+j],(*m)[4*k+j]);
        double pivot=a[5*k];
        if(std::abs(pivot)<1e-10) return false;
        for(auto m:{&a,&b}) for(int j=0;j<4;j++) (*m)[4*k+j]/=pivot;
        for(int i=0;i<3;i++) if(i!=k){
            double f=a[4*i+k];
            for(auto m:{&a,&b}) for(int j=0;j<4;j++) (*m)[4*i+j]-=f*(*m)[4*k+j];
        }
    }
""" + END
ALTERNATE = HEAD + """    Mat inv{};
    for(int i=0;i<3;i++) for(int j=0;j<3;j++){
        int u=(i+1)%3,v=(i+2)%3,w=(j+1)%3,z=(j+2)%3;
        inv[j*4+i]=a[4*u+w]*a[4*v+z]-a[4*v+w]*a[4*u+z];
    }
    double det=a[0]*inv[0]+a[1]*inv[4]+a[2]*inv[8];
    if(!det) return false;
    for(double& x:inv) x/=det;
    for(int i:{0,4,8}) for(int j=0;j<3;j++) inv[i+3]-=inv[i+j]*a[4*j+3];
    b=compose(inv,b);
""" + END


def build():
    edits = {"translation": ("b[i]-=a[i]", "b[i]+=a[i]"),
             "cycle": ("if(p==c) return false;", "if(t==c) return false;"),
             "atomic": ("if(std::abs(pivot)<1e-10) return false;",
                        "if(std::abs(pivot)<1e-10){ s[c].parent=t; return false; }")}
    task = project("CG-051", "Reparent a nested scene without a visual jump", SPEC, cases(), oracle,
                   CONSUMER, REFERENCE, ALTERNATE, HEAD + "    b=s[c].local;\n"+END,
                   {k: variant(REFERENCE, v) for k, v in edits.items()},
                   floating=True, files={"scene.hpp": API})
    task.difficulty = "Expert"
    return task
