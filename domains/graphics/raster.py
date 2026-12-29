"""Fixed-point 4x visibility and perspective interpolation for overlapping triangles."""

from random import Random
from controller.challenge import project, variant


def records():
    for k in range(28):
        rng = Random(4891+k)
        w, h = 2+k%4, 2+k//7
        row = [w, h]
        x, y = 4*w, 4*h
        verts = [(0, 0), (x, 0), (x, y), (0, y)]
        if k % 5 == 0:
            yield row+[0, 0, k, 1, 10, x, 0, k, 1, 10, x, y, k, 1, 10]
            continue
        for indices in [(0,1,2), (0,3,2)]:
            for i in indices:
                row += [*verts[i], 4, i+1, 10*(i+1)]
        if k in (3, 7, 17, 26):
            row += row[2:17]  # Identical depth must retain the first triangle.
        for t in range(k//4+1):
            for _ in range(3):
                row += [rng.randint(-4, x+4), rng.randint(-4, y+4),
                        rng.randrange(9), rng.randint(1, 10), rng.randrange(256)]
        yield row


def oracle(row):
    from fractions import Fraction
    w, h = row[:2]
    def cross(a, b, p):
        return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])

    winners = {}
    for i in range(2, len(row), 15):
        a,b,c = [row[j:j+5] for j in (i, i+5, i+10)]
        if cross(a,b,c) < 0:
            b,c = c,b
        area = cross(a,b,c)
        if not area:
            continue
        for y in range(1, 4*h, 2):
            for x in range(1, 4*w, 2):
                edges = [(b,c),(c,a),(a,b)]
                weights = [cross(u,v,(x,y)) for u,v in edges]
                if any(d < 0 or d == 0 and (v[1],u[0]) >= (u[1],v[0])
                       for (u,v),d in zip(edges,weights)):
                    continue
                z = sum(Fraction(d,area)*v[2] for d,v in zip(weights,(a,b,c)))
                uv = [d*v[3] for d,v in zip(weights,(a,b,c))]
                attr = sum(s*v[4] for s,v in zip(uv,(a,b,c))) // sum(uv)
                hit = z, (i-2)//15, attr
                winners[x,y] = min(winners.get((x,y),hit),hit)
    return [v for j in range(h) for i in range(w) for y in (1,3) for x in (1,3)
            for v in winners.get((4*i+x,4*j+y),(0,-1,0))[1:]]


HEADER = """#pragma once
#include "types.hpp"
#include <algorithm>
#include <array>
struct Vertex { long long x,y,z,q,u; };
inline Vertex vertex(const Row& r,int k) {
    return {int(r[k]),int(r[k+1]),int(r[k+2]),int(r[k+3]),int(r[k+4])};
}
"""

COVER = """
inline Row draw(const Row& r) {
    Row result;
    for(int y=0;y<r[1];++y) for(int x=0;x<r[0];++x)
    for(int dy:{1,3}) for(int dx:{1,3}) {
        Vertex p{4*x+dx,4*y+dy,0,0,0};
        long long depth=0, area=1, id=-1, u=0;
        for(int i=2;i<int(r.size());i+=15) {
            Vertex a=vertex(r,i), b=vertex(r,i+5), c=vertex(r,i+10);
            auto edge=[](Vertex s,Vertex t,Vertex v){
                return (t.x-s.x)*(v.y-s.y)-(t.y-s.y)*(v.x-s.x);
            };
            auto inside=[](long long v,Vertex s,Vertex t){
                return v>0 || (v==0 && (t.y<s.y || (t.y==s.y && t.x>s.x)));
            };
            if(edge(a,b,c)<0) std::swap(b,c);
            auto d=edge(a,b,c);
            if(!d) continue;
            auto l=edge(b,c,p), m=edge(c,a,p), n=edge(a,b,p);
            if(!inside(l,b,c)||!inside(m,c,a)||!inside(n,a,b)) continue;
            auto z=l*a.z+m*b.z+n*c.z;
            if(id>=0 && z*area>=depth*d) continue;
            id=(i-2)/15; depth=z; area=d;
            l*=a.q; m*=b.q; n*=c.q;
            u=(l*a.u+m*b.u+n*c.u)/(l+m+n);
        }
        result.insert(result.end(), {double(id),double(u)});
    }
    return result;
}
"""

OTHER = """
inline Row draw(const Row& r) {
    int w=r[0],h=r[1];
    Row result(w*h*8);
    std::vector<std::pair<long long,long long>> zs(w*h*4,{0,0});
    for(int j=0;j<w*h*4;++j) result[2*j]=-1;
    for(int i=int(r.size())-15;i>=2;i-=15) {
        Vertex v[]={vertex(r,i),vertex(r,i+5),vertex(r,i+10)};
        long long det=0;
        for(int k=0;k<3;++k) det+=v[k].x*(v[(k+1)%3].y-v[(k+2)%3].y);
        if(!det) continue;
        int sign=det<0 ? -1 : 1;
        for(int j=0;j<w*h*4;++j) {
            int x=4*(j/4%w)+2*(j%2)+1, y=4*(j/4/w)+2*(j/2%2)+1;
            long long z=0,d=0,num=0,den=0;
            bool accept=true;
            for(int k=0;k<3;++k) {
                auto a=v[(k+1)%3],b=v[(k+2)%3];
                auto nx=(a.y-b.y)*sign, ny=(b.x-a.x)*sign;
                auto weight=nx*(x-a.x)+ny*(y-a.y);
                if(weight<0 || (weight==0 && (nx<0 || (!nx && ny<=0)))) accept=false;
                z+=v[k].z*weight; d+=weight;
                den+=v[k].q*weight; num+=v[k].u*v[k].q*weight;
            }
            auto [prev,scale]=zs[j];
            if(accept && (!scale || z*scale<=prev*d)) {
                zs[j]={z,d}; result[2*j]=(i-2)/15; result[2*j+1]=num/den;
            }
        }
    }
    return result;
}
"""


STARTER = """
inline Row draw(const Row& r) {
    Row result;
    for(int y=0;y<r[1];++y) for(int x=0;x<r[0];++x)
    for(int dy:{1,3}) for(int dx:{1,3}) {
        int px=4*x+dx, py=4*y+dy, winner=-1, u=0;
        double depth=256;
        for(int i=2;i<int(r.size());i+=15) {
            Vertex a=vertex(r,i), b=vertex(r,i+5), c=vertex(r,i+10);
            auto ex=b.x-a.x, ey=b.y-a.y, fx=c.x-a.x, fy=c.y-a.y;
            double area=ex*fy-ey*fx;
            if(area<=0) continue;
            double v=((px-a.x)*fy-(py-a.y)*fx)/area;
            double w=(ex*(py-a.y)-ey*(px-a.x))/area;
            if(v<0 || w<0 || v+w>1) continue;
            double z=a.z+v*(b.z-a.z)+w*(c.z-a.z);
            if(z>depth) continue;
            depth=z;
            u=int(a.u+v*(b.u-a.u)+w*(c.u-a.u));
            winner=(i-2)/15;
        }
        result.insert(result.end(), {double(winner),double(u)});
    }
    return result;
}
"""


def build():
    edits = [("t.y<s.y", "t.y>s.y"), ("z*area>=depth*d", "z*area>depth*d"),
             ("l*=a.q; m*=b.q; n*=c.q;", "")]
    ref = HEADER+COVER
    return project("CG-045", "Resolve subpixel visibility and perspective attributes", """
    draw receives [width,height] then triangles of three vertices [x,y,z,q,u].
    All fields are integers. Dimensions 1..16 pixels, x,y in [-64,128] in quarter
    pixels, +Y down. z and u in [0,255], reciprocal clip weight q in [1,32].
    For each pixel in row-major order sample offsets (1,1),(3,1),(1,3),(3,3)
    in quarter pixels from its top left. Ignore degenerate triangles. Orient each
    triangle so cross(B-A,C-A)>0. A sample is inside if every directed edge has
    positive cross(edge,sample-start), or zero on an inclusive edge. Include edges
    with dy<0 or dy==0 and dx>0. Depth is linear in screen barycentrics. Compare
    depths exactly, smaller wins, breaking ties by lower zero-based triangle ID.
    For the winning triangle compute floor(sum(b_i*q_i*u_i)/sum(b_i*q_i))
    with screen barycentrics b. Append [id,attribute] per sample or [-1,0] if empty.
    """, records(), oracle, '#include "engine.hpp"\nRow solve(const Row& r){return draw(r);}',
        ref, HEADER+OTHER, HEADER+STARTER,
        {k: variant(ref, edit) for k,edit in zip(("ownership","depth","attribute"), edits)})
