"""CG-016. Directed edge contractions on indexed triangle meshes."""

from collections import Counter
from itertools import combinations
from controller.challenge import project, variant


def oracle(row):
    n, m = row[:2]
    faces = [row[k:k+3] for k in range(2+4*n, 2+4*n+3*m, 3)]
    def normal(f):
        p, q, r = [row[2+4*k:5+4*k] for k in f]
        u = [x-y for x, y in zip(q, p)]
        v = [x-y for x, y in zip(r, p)]
        return [u[j]*v[k]-u[k]*v[j] for j, k in [(1, 2), (2, 0), (0, 1)]]
    out = []
    for i in range(2+4*n+3*m, len(row), 2):
        a, b = row[i:i+2]
        edges = Counter(frozenset(e) for f in faces for e in combinations(f, 2))
        boundary = {k for e, val in edges.items() if val == 1 for k in e}
        def neighbors(k):
            return {x for e in edges if k in e for x in e if x != k}
        incident = edges[frozenset((a, b))]
        proposed = []
        ok = (incident in (1, 2) and row[5+4*a] == row[5+4*b]
              and len(neighbors(a) & neighbors(b)) == incident
              and (boundary.isdisjoint([a, b]) or incident == 1))
        for f in faces:
            if a in f and b in f:
                continue
            g = [b if x == a else x for x in f]
            if sum(x*y for x, y in zip(normal(f), normal(g))) <= 0:
                ok = False
            proposed.append(g)
        ok &= (any(b in f for f in proposed)
               and len(set(map(frozenset, proposed))) == len(proposed))
        if ok:
            faces = proposed
        out.append(int(ok))
    return out+[len(faces)]+[v for f in faces for v in f]


def cases():
    for k in range(28):
        n = 3 + k % 4
        points = [(10*x, 10*y, 0, int(x == 1 and k % 3 == 2))
                  for y in range(n) for x in range(n)]
        faces = []
        for y in range(n-1):
            for x in range(n-1):
                i = y*n+x
                faces.extend([(i, i+1, i+n+1), (i, i+n+1, i+n)])
        edits = [(0, 1)] if k == 0 else [(1, 0), (0, n+1), (0, 1), (n+1, n+2)]
        if k % 2:
            edits = [(0, n+1), (n+1, 0), (n+1, n+2), (n+1, n+2), (1, 0)]
        if k >= 4:
            # Place one vertex next to another component, without welding their indices.
            b = len(points)
            points += [(0, 0, 1, 0), (6, 0, 1, 0), (0, 6, 1, 0), (0, 0, 7, 0)]
            faces += [(b, b+2, b+1), (b, b+1, b+3), (b, b+3, b+2), (b+1, b+2, b+3)]
            edits += [(0, b), (b, b+1)]
        if k >= 10:
            b = len(points)
            # Concave strip. Removing vertex 1 would reverse the second face.
            points.extend([(0, 0, 9, 0), (6, 0, 9, 0), (3, 4, 9, 0), (4, 1, 9, 0)])
            faces.extend([(b, b+1, b+3), (b+1, b+2, b+3)])
            edits.append((b+1, b))
        if k >= 18:
            edits += [(i, i+1) for i in range(n*n-2, n-1, -1) if i % n != n-1]
        if k in (6, 16):
            edits = [(0, 1), (n*n-1, n*n-2)]
        # Permute vertex IDs and translate the mesh without changing its topology.
        perm = [(k*7+i) % len(points) for i in range(len(points))]
        vertices = [None]*len(points)
        for i, (x, y, z, seam) in enumerate(points):
            vertices[perm[i]] = (x+k, y, z, seam)
        yield [len(points), len(faces), *[x for p in vertices for x in p],
               *[perm[v] for group in (faces, edits) for f in group for v in f]]


SPEC = """
Implement collapse(a) for an indexed CAD mesh. Input starts with V, F then V records
[x,y,z,seamGroup], F oriented triples of zero-based vertex IDs, then one or more
directed proposals [remove,keep]. V<=256. Positions are integral in [-100,100].
Faces start nondegenerate, unique and manifold with possible boundaries. Nearby
components are distinct. Never move or renumber vertices. Apply proposals in order.

Accept exactly when all these checks hold on the current mesh:
* The edge exists (one or two incident triangles), the seam groups match, and the
  endpoints have exactly as many common neighboring vertices as incident triangles.
* If either endpoint touches any one-face edge, the proposed edge itself has one face.
* Remove the triangles incident to the edge, replace remove by keep everywhere else,
  and preserve face order and winding. At least one face still uses keep. No two faces
  share the same unordered triple. Every surviving face has a strictly positive dot
  product between its old and new unnormalized cross-product normals.
Reject atomically on any failure. Return one 0/1 flag per proposal followed by final F
and then the final triples in original order. Removed IDs may be proposed again.
"""

HEAD = """#pragma once
#include "types.hpp"
#include <algorithm>
#include <array>
#include <map>
#include <set>
using Tri=std::array<int,3>;
inline Row collapse(const Row& r) {
    int n=r[0], count=r[1], off=2+4*n;
    std::vector<Tri> faces;
    for(int i=0;i<count;++i,off+=3)
        faces.push_back({int(r[off]),int(r[off+1]),int(r[off+2])});
    auto norm=[&](Tri t) {
        auto d=[&](int i,int j){return r[2+4*t[i]+j]-r[2+4*t[0]+j];};
        return std::array<double,3>{d(1,1)*d(2,2)-d(1,2)*d(2,1),
            d(1,2)*d(2,0)-d(1,0)*d(2,2),d(1,0)*d(2,1)-d(1,1)*d(2,0)};
    };
    Row flags;
    for(;off<int(r.size());off+=2) {
        int a=r[off],b=r[off+1];
"""
LINK = """        std::map<std::pair<int,int>,int> uses;
        for(auto f:faces) for(int j=0;j<3;j++)
            ++uses[std::minmax(f[j],f[(j+1)%3])];
        auto degree=[&](int u,int v){return uses[std::minmax(u,v)];};
        int shared=degree(a,b), common=0;
        bool boundary=false;
        for(int i=0;i<n;++i) {
            common+=degree(a,i)>0 && degree(b,i)>0;
            boundary|=degree(a,i)==1 || degree(b,i)==1;
        }
        bool ok=shared>0 && shared==common && (!boundary || shared==1);
"""
ALT = """        std::vector<int> x(n),y(n);
        for(auto f:faces) for(int v:f) for(int w:f) if(v!=w) {
            if(v==a) ++x[w];
            if(v==b) ++y[w];
        }
        int common=0;
        bool ok=x[b]==1 || x[b]==2;
        for(int i=0;i<n;++i) {
            common+=x[i] && y[i];
            if((x[i]==1 || y[i]==1) && x[b]!=1) ok=false;
        }
        ok &= common==x[b];
"""
TAIL = """        ok &= r[5+4*a]==r[5+4*b];
        std::vector<Tri> next;
        std::set<Tri> keys;
        bool live=false;
        for(auto f:faces) {
            Tri g=f;
            std::replace(g.begin(),g.end(),a,b);
            if(g[0]==g[1] || g[1]==g[2] || g[2]==g[0]) continue;
            auto p=norm(f),q=norm(g);
            ok &= p[0]*q[0]+p[1]*q[1]+p[2]*q[2]>0;
            live|=std::find(g.begin(),g.end(),b)!=g.end();
            next.push_back(g);
            std::sort(g.begin(),g.end());
            ok &= keys.insert(g).second;
        }
        ok &= live;
        if(ok) faces.swap(next);
        flags.push_back(ok);
    }
    flags.push_back(faces.size());
    for(auto f:faces) for(int v:f) flags.push_back(v);
    return flags;
}
"""


def build():
    good = HEAD+LINK+TAIL
    starter = HEAD + """        bool ok=(a!=b);
""" + variant(TAIL, ("ok &= r[5+4*a]==r[5+4*b];", ""),
                        ("ok &= keys.insert(g).second;", ""))
    return project("CG-016", "Simplify a mesh without merging shells", SPEC, cases(), oracle,
                   '#include "engine.hpp"\nRow solve(const Row& a){return collapse(a);}',
                   good, HEAD+ALT+TAIL, starter, {
                       "flip": variant(good, ("ok &= p[0]*q[0]+p[1]*q[1]+p[2]*q[2]>0;", "")),
                       "seam": variant(good, ("ok &= r[5+4*a]==r[5+4*b];", "")),
                       "double_face": variant(good, ("ok &= keys.insert(g).second;", "")),
                   })
