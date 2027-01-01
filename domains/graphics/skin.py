from controller.collection_tasks import graphics


import math


def cases():
    for k in range(28):
        yield [
            k + 1,
            0 if k % 7 == 0 else 1 + k % 3,
            k % 5 + 1,
            k % 4 + 1,
            0 if k < 4 else k % 3,
            -1 if k >= 4 and k % 2 else 1,
            0 if k >= 4 and k % 4 == 0 else 1,
        ]


def oracle(row):
    x, morph, a, b, mix, mirror, uv = row
    pts = []
    for i, (u, v, z) in enumerate([(0, 0, 0), (1, 0, morph), (0, 1, -morph)]):
        w = i * mix / 4
        pts.append([x + (1 - w) * a * u + w * (mirror * u + 2), v * (1 - w + w * b), z * (1 + w)])

    def diff(j):
        return [b - a for a, b in zip(pts[0], pts[j])]

    u, v = diff(1), diff(2)
    cross = [u[i - 2] * v[i - 1] - v[i - 2] * u[i - 1] for i in range(3)]

    def unit(t):
        return [v / math.hypot(*t) for v in t]

    return sum(pts, []) + unit(cross) + (unit(u) + [1] + unit([-v for v in u]) + [-1] if uv else [0] * 8)


SPEC = """
Row [x,m,a,b,mix,mirror,uv] describes a triangle and mirrored UV duplicate.
Vertex i is (u,v,z) from (0,0,0),(1,0,m),(0,1,-m) after morphing. Blend
(x+a*u,v,z) and (x+mirror*u+2,b*v,2*z) with second weight i*mix/4.
Emit the three positions, the unit geometric normal (oriented 0,1,2), then
two tangent frames [unit tangent XYZ, handedness] for the UV mappings
(u,v) and (1-u,v). If uv=0 both mappings are collapsed, emit eight zeros
instead of the frames. Triangles have nonzero area. Do not weld seam vertices.
"""
REF = """
    Row out;
    double m=r[1];
    for(int i=0;i<3;++i){
        double u=i==1,v=i==2,w=i*r[4]/4,z=(u-v)*m;
        out.insert(out.end(),{r[0]+u*r[2]*(1-w)+w*(r[5]*u+2),v*(1+w*(r[3]-1)),z*(1+w)});
    }
    double a[3],b[3],c[3];
    for(int i=0;i<3;++i){a[i]=out[i+3]-out[i];b[i]=out[i+6]-out[i];}
    for(int i=0;i<3;++i)c[i]=a[(i+1)%3]*b[(i+2)%3]-b[(i+1)%3]*a[(i+2)%3];
    auto unit=[&](double* t,double sign){
        double n=std::hypot(t[0],t[1],t[2]);
        for(int i=0;i<3;++i)out.push_back(sign*t[i]/n);
    };
    unit(c,1);
    if(!r[6])out.resize(20);
    else for(int s:{1,-1}){unit(a,s);out.push_back(s);}
    return out;
"""
ALT = """
    double x=r[0],m=r[1],w=r[4]*.25;
    double a=std::lerp(r[2],r[5]+2,w),b=std::lerp(1.,r[3],2*w);
    double c=m*(1+w),d=-m*(1+2*w),e=4*w;
    double nx=-b*c,ny=c*e-d*a,nz=a*b,len=std::hypot(nx,ny,nz);
    Row out{x,0,0,x+a,0,c,x+e,b,d,nx/len,ny/len,nz/len};
    double l=std::hypot(a,c);
    for(double sign:{r[6],-r[6]})out.insert(out.end(),{sign*a/l,0,sign*c/l,sign});
    return out;
"""
START = """
    return {r[0],0,0,r[0]+r[2],0,r[1],r[0],1,-r[1],0,0,1,1,0,0,1,-1,0,0,-1};
"""


def build():
    return graphics(
        "CG-054",
        "Skinned mesh frames",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {"mirror": ("r[5]*u", "u"), "skin": ("z*(1+w)", "z"), "collapsed": ("if(!r[6])", "if(false)")},
        floating=True,
    )
