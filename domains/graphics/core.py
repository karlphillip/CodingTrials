"""Rendering and geometry, using a mix of analytic and discrete output contracts."""

from controller.core.catalog import project, cpp_project


@project("cg31", 1, "Triangle strip restart", """
    Input is a stream of nonnegative vertex IDs with -1 restart markers. After
    a restart form sliding triples. For odd-numbered triples (zero-based within
    strip) exchange the first two indices to preserve winding. Degenerate triples
    consume parity but are omitted. Return the flattened triangle list.""",
    [[0,1,2]] + [[i,0,i+1,i+2,i+2,1,2,3,-1,-1,2,4,0,i+4,-1,i] for i in range(1,24)],
    [0,1,2], "return [v for v in a if v>=0]")
def strip(a):
    out,run=[],[]
    for v in a:
        if v<0:
            run=[]
            continue
        run.append(v)
        if len(run)>=3 and len(set(run[-3:]))==3:
            x,y,z=run[-3:]
            out.extend((x,y,z) if len(run)%2 else (y,x,z))
    return out


@cpp_project("cg32", 1, "Octahedral normal decoding", """
    a contains [u,v] pairs in [-1,1]. Let z=1-|u|-|v|. When z<0 unfold x,y
    simultaneously to ((1-|v|)*sign(u),(1-|u|)*sign(v)), sign(0)=1 and keep z.
    Otherwise x=u,y=v. Return flattened unit normals [x,y,z,...].""",
    [[0,0]] + [[i/24,-.9,0,-1,-1,1,-1,-1,.25,-.75,-.5,i/24] for i in range(1,24)],
    [0,0,1], """
    Row out;
    for (int j=0;j<int(a.size());j+=2) out.insert(out.end(),{a[j],a[j+1],1});
    return out;
    """, """
    Row out;
    for (int j=0;j<int(a.size());j+=2) {
        double x=a[j],y=a[j+1],z=1-std::abs(x)-std::abs(y);
        double t=z<0?-z:0;
        x+=x<0?t:-t; y+=y<0?t:-t;
        double n=std::sqrt(x*x+y*y+z*z);
        out.insert(out.end(),{x/n,y/n,z/n});
    }
    return out;
    """, headers="cmath",real=True)
def octa(a):
    import math
    out=[]
    for x,y in zip(a[::2],a[1::2]):
        z=1-abs(x)-abs(y)
        if z<0:
            x,y=(1-abs(y))*(-1 if x<0 else 1),(1-abs(x))*(-1 if y<0 else 1)
        n=math.hypot(x,y,z)
        out.extend((x/n,y/n,z/n))
    return out


@project("cg33", 1, "Seam-preserving mesh indexing", """
    Corners are [positionID,uvID,normalID,materialID]. Deduplicate on all FOUR
    attributes in first-use order except a missing normal (-1), which always
    creates a private vertex. Emit [vertexCount,*cornerToVertex] using 0-based IDs.""",
    [[[2,0,1,2]]] + [[[i,0,1,0],[i,1,1,0],[i,0,1,1],[i,0,1,0],[1,1,-1,1],
               [1,1,-1,1],[i,0,2,0]] +
           [[i,j%3,j%4-1,j%2] for j in range(i)] for i in range(1,24)], [1,0], """
    keys=list(dict.fromkeys(x[0] for x in a))
    return [len(keys),*(keys.index(x[0]) for x in a)]
    """)
def indexing(a):
    table={}
    out=[]
    for i,corner in enumerate(a):
        key=tuple(corner) if corner[2]!=-1 else (i,)
        out.append(table.setdefault(key,len(table)))
    return [len(table),*out]


@cpp_project("cg34", 1, "Perspective depth reconstruction", """
    a=[near,far,reversed,*depths]. near>0. far=0 means infinite, else far>near.
    First undo reversed Z by replacing d with 1-d if reversed=1. For 0<=d<=1
    solve d=(1/near-1/z)/(1/near-1/far) for positive view distance. Treat
    1/infinity as zero. Emit -1 for invalid d or infinite result.""",
    [[1,10,0,0]] + [[i,1000 if i%3 else 0,i%2,0,.25,.5,.75,1,1.1,-.1]
            for i in range(1,24)], [1], """
    Row out;
    for (int j=3;j<int(a.size());++j) out.push_back(a[0]+a[j]*(a[1]-a[0]));
    return out;
    """, """
    Row out;
    for (int j=3;j<int(a.size());++j) {
        double d=a[2]?1-a[j]:a[j];
        double inv=(1-d)/a[0]+(a[1]?d/a[1]:0);
        out.push_back(d<0 || d>1 || !inv?-1:1/inv);
    }
    return out;
    """, real=True)
def depth(a):
    n,f,rev,*ds=a
    out=[]
    for d in ds:
        if rev:
            d=1-d
        if not 0<=d<=1 or (not f and d==1):
            out.append(-1)
        else:
            out.append(n*f/(f*(1-d)+n*d) if f else n/(1-d))
    return out


@project("cg35", 2, "Affine normal transport", """
    a=[linear3x3,normal]. Matrix rows act on column vectors. Transform the
    normal by inverse transpose and normalize. Return [] for a singular matrix
    or zero input normal. Preserve orientation under reflections. All inputs
    are integers of magnitude <=10^9. Singularity is exact.""",
    [[[[1,0,0],[0,1,0],[0,0,1]],[1,0,0]]] +
    [[[[i,2,0],[i-1,2 if i%3 else 0,1],[0,0,-1 if i%5 else 0]],[1,-i,2]]
          for i in range(1,24)], [1,0,0], """
    m,n=a
    return [sum(x*y for x,y in zip(row,n)) for row in m]
    """, real=True)
def normals(a):
    import math
    m,n=a
    def cross(u,v):
        return [u[j-2]*v[j-1]-u[j-1]*v[j-2] for j in range(3)]
    def dot(u,v):
        return sum(x*y for x,y in zip(u,v))
    cof=[cross(m[j-2],m[j-1]) for j in range(3)]
    det=dot(cof[0],m[0])
    x=[dot(c,n) for c in cof]
    if not det or not any(x):
        return []
    norm=math.hypot(*x)
    return [v/norm*(1 if det>0 else -1) for v in x]


@cpp_project("cg36", 2, "Ray and axis-aligned box intervals", """
    a=[minX,minY,minZ,maxX,maxY,maxZ, then ox,oy,oz,dx,dy,dz per ray].
    Intersect origin+t*direction (t>=0) with the closed box. Return [first,last]
    for each ray or [-1,-1] for a miss. Tangency counts. Directions can have
    zero components but are never all zero. Degenerate boxes are valid.""",
    [[0,0,0,1,1,1, 0,0,0,1,0,0]] + [[0,0,0,i,2,3,-i,1,1,1,0,0, 0,4,0,0,-1,1,
           i,2,3,0,0,1, 0,-1,1,1,0,0, i,1,2,-i,0,0] for i in range(1,24)],
    [0,1], """
    Row out;
    for (int j=6;j<int(a.size());j+=6) {
        double dx=a[j+3];
        if (!dx) out.insert(out.end(),{0,1});
        else {
            double u=(a[0]-a[j])/dx, v=(a[3]-a[j])/dx;
            out.insert(out.end(),{std::min(u,v),std::max(u,v)});
        }
    }
    return out;
    """, """
    Row out;
    for (int j=6;j<int(a.size());j+=6) {
        double l=0,h=1e100;
        for (int k=0;k<3;++k) {
            double o=a[j+k],d=a[j+3+k];
            if (!d) { if (o<a[k] || o>a[k+3]) h=-1; continue; }
            double x=(a[k]-o)/d,y=(a[k+3]-o)/d;
            l=std::max(l,std::min(x,y)); h=std::min(h,std::max(x,y));
        }
        if (l>h) l=h=-1;
        out.insert(out.end(),{l,h});
    }
    return out;
    """, headers="algorithm", real=True)
def slab(a):
    from fractions import Fraction
    out=[]
    for j in range(6,len(a),6):
        lo,hi=[0],[]
        for k in range(3):
            o,d=a[j+k],a[j+3+k]
            if d:
                p,q=sorted(Fraction(a[x]-o,d) for x in (k,k+3))
                lo.append(p)
                hi.append(q)
            elif not a[k]<=o<=a[k+3]:
                hi.append(-1)
        out.extend((float(max(lo)),float(min(hi))) if max(lo)<=min(hi) else (-1,-1))
    return out


@project("cg37", 2, "Welded half-edge adjacency", """
    a lists indexed triangles. For each of the three directed edges in cyclic
    order emit the neighboring face ID (zero-based) if exactly two uses of
    its undirected edge exist and point opposite ways. Emit -1 for boundary,
    -2 for inconsistent winding or more than two uses. A triangle with repeated
    vertex emits three -3s and contributes no uses.""",
    [[[0,1,2]]] + [[[0,i,i+1],[i,0,5+i],[i,i+1,i+2],[i,0,3+i],
           [i,i,0],[5+i,0,i+8],[i+8,i+9,i+10]] +
           [[0,j+30,j+31] if j%4 else [0,j+31,j+30] for j in range(i)]
           for i in range(1,24)],
    [-1,-1,-1], "return [-1]*(3*len(a))")
def edges(a):
    uses={}
    out=[-3]*(3*len(a))
    for f,tri in enumerate(a):
        if len(set(tri))<3:
            continue
        for j,u in enumerate(tri):
            v=tri[(j+1)%3]
            uses.setdefault(tuple(sorted((u,v))),[]).append((3*f+j,u))
    for group in uses.values():
        for idx,u in group:
            if len(group)==1:
                out[idx]=-1
            elif len(group)==2 and group[0][1]!=group[1][1]:
                out[idx]=next(k//3 for k,_ in group if k!=idx)
            else:
                out[idx]=-2
    return out


@cpp_project("cg38", 2, "Stable fragment compositing", """
    Each [depth,r,g,b,alpha] fragment uses straight linear color, alpha in [0,1].
    Composite front to back over transparent black, smaller depth first and
    original order for exact ties. Emit final premultiplied RGBA. No gamma
    conversion. Empty list is transparent. Preserve the opacity helper.""",
    [[0,1,0,0,1]] + [[i,1,0,0,.2, 0,0,1,0,.5, 0,0,0,1,.75, i+1,1,1,1,i/24]
                       for i in range(1,24)], [1,0,0,1], """
    if (a.empty()) return Row(4,0);
    return {a[1],a[2],a[3],weight(0,a[4])};
    """, """
    std::vector<int> idx;
    for (int i=0;i<int(a.size());i+=5) idx.push_back(i);
    std::stable_sort(idx.begin(),idx.end(),[&](int i,int j){return a[i]<a[j];});
    Row c(4,0);
    for (int i:idx) {
        double w=weight(c[3],a[i+4]);
        for (int j=0;j<3;++j) c[j]+=w*a[i+j+1];
        c[3]+=w;
    }
    return c;
    """, headers="algorithm", real=True, helper=(
        "inline double weight(double covered,double alpha) { return alpha; }",
        "inline double weight(double covered,double alpha) { return (1-covered)*alpha; }"))
def blend(a):
    c=[0]*4
    for i in reversed(sorted(range(0,len(a),5),key=lambda j:a[j])):
        w=a[i+4]
        c=[x*w+y*(1-w) for x,y in zip(a[i+1:i+4]+[1],c)]
    return c


@project("cg39", 2, "Shortest arc pose interpolation", """
    a=[q0,q1,t] with nonzero quaternions in xyzw order. Normalize both. Flip
    q1 if the dot is negative. Use normalized linear interpolation if adjusted
    dot >0.9995, otherwise spherical linear interpolation. Return the normalized
    result following the sign of q0 at the start. t in [0,1]. Magnitudes can
    reach 1e200 or 1e-200. Keep normalization in its own file.""",
    [[[1,0,0,0],[1,0,0,0],0]] + [[[s,0,0,s],[-s,0,s*(i%4),-s],i/24]
                      for i in range(1,24) for s in [1. if i<16 else (1e-200 if i%2 else 1e200)]],
    [1,0,0,0], """
    p,q,t=a
    return rule([(1-t)*x+t*y for x,y in zip(p,q)])
    """, real=True, helper="def rule(v): return v")
def slerp(a):
    def rule(v):
        import math
        norm=math.hypot(*v)
        return [x/norm for x in v]
    import math
    p,q,t=a
    p,q=rule(p),rule(q)
    dot=sum(x*y for x,y in zip(p,q))
    if dot<0:
        q=[-x for x in q]
        dot=-dot
    l,r=1-t,t
    if dot<=.9995:
        theta=math.acos(dot)
        l,r=math.sin(l*theta),math.sin(r*theta)
    return rule([l*x+r*y for x,y in zip(p,q)])


@cpp_project("cg40", 2, "Toroidal texture filtering", """
    a=[width,height,row-major scalar texels then u,v pairs]. Normalized UVs
    wrap in both directions. Texel centers at ((x+0.5)/width,(y+0.5)/height).
    Emit bilinear samples including across seams. Negative UVs and singleton
    dimensions are valid. Magnitudes below 10^6.""",
    [[1,1,4,0,0]] + [[3,2,i,3,9,7,5,-i, -.25,.25,1,0,0,1, i+.125,-i+.75]
                      for i in range(1,24)], [4], "return {a[2]};", """
    int w=a[0],h=a[1]; Row out;
    for (int j=2+w*h;j<int(a.size());j+=2) {
        double x=a[j]*w-.5,y=a[j+1]*h-.5;
        int i=int(std::floor(x)),k=int(std::floor(y));
        double s=x-i,t=y-k;
        auto at=[&](int u,int v){return a[2+((u%w+w)%w)+w*((v%h+h)%h)];};
        out.push_back((1-t)*((1-s)*at(i,k)+s*at(i+1,k))
                        +t*((1-s)*at(i,k+1)+s*at(i+1,k+1)));
    }
    return out;
    """, headers="cmath", real=True)
def texture(a):
    import math
    w,h=a[:2]
    out=[]
    q=a[2+w*h:]
    for u,v in zip(q[::2],q[1::2]):
        x,y=u*w-.5,v*h-.5
        i,j=math.floor(x),math.floor(y)
        out.append(sum((1-abs(x-s))*(1-abs(y-t))*a[2+(s%w)+w*(t%h)]
                       for s in (i,i+1) for t in (j,j+1)))
    return out


@project("cg41", 3, "Simultaneous voxel crossings", """
    a=[start,end], integer 3D points in half-cell units. Enumerate unit voxels
    whose intersection with the directed segment has positive parameter length,
    in traversal order. Voxel i owns [2*i,2*i+2) on each axis. A ray lying on a
    plane stays on its positive side. Cross tied planes simultaneously. Exclude
    endpoint-only touches and emit flattened signed xyz indices. A zero-length
    segment returns []. Coordinate differences <=128.""",
    [[[0,0,0],[1,1,1]]] + [[[-i,2,0],[i,2+2*(i%4),-2*i]] for i in range(1,24)],
    [0,0,0], "return [x//2 for x in a[0]]")
def voxels(a):
    from fractions import Fraction
    x,y=a
    if x==y:
        return []
    cuts={Fraction(0),Fraction(1)}
    for l,h in zip(x,y):
        if l!=h:
            cuts.update(Fraction(b-l,h-l) for b in range(min(l,h)+1,max(l,h)) if b%2==0)
    cuts=sorted(cuts)
    return [(u+(v-u)*(p+q)/2)//2 for p,q in zip(cuts,cuts[1:]) for u,v in zip(x,y)]


@cpp_project("cg42", 3, "Fixed-point raster ownership", """
    a=[w,h, then x0,y0,x1,y1,x2,y2 per triangle]. Vertices are integers
    in half-pixel units (absolute value <=10^8), y grows down. Sample (2x+1,2y+1).
    For each directed edge use cross(end-start,sample-start). Reverse negative
    area triangles to make area positive. Skip degenerates. Require positive
    cross on every edge except allow equality when dy<0 or (dy==0 and dx>0).
    Emit row-major ID of first covering triangle, or -1. IDs start at zero.""",
    [[1,1,0,0,4,0,0,4]] + [[4+i%4,3,1,1,i+4,1,1,5, i+4,1,i+4,5,1,5,
             3,3,3,3,4,4, -10**8,-10**8,-10**8,10**8,10**8,-10**8]
                   for i in range(1,24)], [0], "return Row(int(a[0]*a[1]),0);", """
    using I=long long;
    int w=a[0],h=a[1]; Row out(w*h,-1);
    for (int j=2;j<int(a.size());j+=6) {
        I x[]={I(a[j]),I(a[j+2]),I(a[j+4])},y[]={I(a[j+1]),I(a[j+3]),I(a[j+5])};
        I det=(x[1]-x[0])*(y[2]-y[0])-(y[1]-y[0])*(x[2]-x[0]);
        if (!det) continue;
        for (int k=0;k<w*h;++k) if (out[k]<0) {
            bool ok=true;
            for (int u=0;u<3;++u) {
                int v=(u+(det>0?1:2))%3;
                I dx=x[v]-x[u],dy=y[v]-y[u];
                I c=dx*(2*(k/w)+1-y[u])-dy*(2*(k%w)+1-x[u]);
                if (c<0 || (!c && !(dy<0 || (!dy && dx>0)))) ok=false;
            }
            if (ok) out[k]=(j-2)/6;
        }
    }
    return out;
    """)
def raster(a):
    w,h=a[:2]
    def side(p,q,r):
        return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
    def covers(t,r):
        if not side(*t):
            return False
        if side(*t)<0:
            t=t[::-1]
        return all(side(p,q,r)>0 or (side(p,q,r)==0 and
                   (q[1]<p[1] or q[1]==p[1] and q[0]>p[0]))
                   for p,q in zip(t,t[1:]+t[:1]))
    triangles=[list(zip(a[j:j+6:2],a[j+1:j+6:2])) for j in range(2,len(a),6)]
    return [next((k for k,t in enumerate(triangles) if covers(t,(2*x+1,2*y+1))),-1)
            for y in range(h) for x in range(w)]


@project("cg43", 3, "Nearest mesh feature in 3D", """
    a=[A,B,C,P] with integer xyz points. Return xyz of the closest point on
    the closed triangle ABC to query P followed by squared distance. Repeated
    vertices and collinear triangles denote the convex hull of remaining points.
    Coordinates can share a large origin up to 10^9, differences <=200.""",
    [[[0,0,0],[1,0,0],[0,1,0],[0,0,0]]] + [[[o,0,0],[o+i,1,0],[o+2*i,2,i%5],
              [o+i//2,i%4,2-i%7]] for i in range(1,24) for o in [10**9 if i>=16 else i]],
    [0,0,0,0], """
    u,b,c,p=a
    return u+[sum((x-y)**2 for x,y in zip(u,p))]
    """, real=True)
def closest(a):
    from fractions import Fraction
    def sub(x,y):
        return [v-w for v,w in zip(x,y)]
    def dot(x,y):
        return sum(v*w for v,w in zip(x,y))
    def add(x,y,t):
        return [v+w*t for v,w in zip(x,y)]
    u,v,w,p=a
    candidates=[u,v,w]
    for x,y in ((u,v),(v,w),(w,u)):
        d=sub(y,x)
        if dot(d,d):
            t=Fraction(dot(sub(p,x),d),dot(d,d))
            candidates.append(add(x,d,max(0,min(1,t))))
    e,f,r=sub(v,u),sub(w,u),sub(p,u)
    det=dot(e,e)*dot(f,f)-dot(e,f)**2
    if det:
        i=Fraction(dot(r,e)*dot(f,f)-dot(r,f)*dot(e,f),det)
        j=Fraction(dot(r,f)*dot(e,e)-dot(r,e)*dot(e,f),det)
        if min(i,j)>=0 and i+j<=1:
            candidates.append(add(add(u,e,i),f,j))
    def distance(x):
        d=sub(p,x)
        return dot(d,d)
    q=min(candidates,key=distance)
    return list(map(float,q+[distance(q)]))


@cpp_project("cg44", 3, "Origin-independent polyline sampling", """
    a=[originX,originY,originZ,n, n local xyz offsets, then distance queries].
    World vertices equal origin plus offsets. Emit LOCAL xyz at each query
    distance along the 3D polyline, clamped to endpoints. Ignore zero lengths.
    If no length remains emit first vertex. At least one vertex. Origin up to
    10^15, offsets below 10^4. Keep submillimeter detail.""",
    [[0,0,0,1,1,2,3,0]] + [[10**15,-10**15,i,4,0,0,0, 0,0,0, .001*i,0,0,
               .001*i,3,4, -.1,.0005,.001*i,.001*i+2.5,20] for i in range(1,24)],
    [1,2,3], """
    Row out;
    for (int j=4+3*int(a[3]);j<int(a.size());++j)
        out.insert(out.end(),a.begin()+4,a.begin()+7);
    return out;
    """, """
    int n=a[3]; Row out;
    for (int j=4+3*n;j<int(a.size());++j) {
        double d=a[j]<0?0:a[j];
        int k=4;
        for (;k<4+3*(n-1);k+=3) {
            double len=std::hypot(a[k+3]-a[k],a[k+4]-a[k+1],a[k+5]-a[k+2]);
            if (len>0 && d<=len) {
                for (int c=k;c<k+3;++c) out.push_back(a[c]+(a[c+3]-a[c])*(d/len));
                break;
            }
            d-=len;
        }
        if (k==4+3*(n-1)) out.insert(out.end(),a.begin()+k,a.begin()+k+3);
    }
    return out;
    """, headers="cmath",real=True)
def curve(a):
    from math import dist
    from itertools import accumulate
    n=a[3]
    pts=[a[4+3*i:7+3*i] for i in range(n)]
    s=list(accumulate((dist(p,q) for p,q in zip(pts,pts[1:])),initial=0))
    out=[]
    for d in a[4+3*n:]:
        d=max(0,min(s[-1],d))
        j=next((k for k,x in enumerate(s) if x>=d),0)
        if j==0:
            out.extend(pts[0])
        else:
            t=(d-s[j-1])/(s[j]-s[j-1])
            out.extend(x*(1-t)+y*t for x,y in zip(pts[j-1],pts[j]))
    return out


@project("cg45", 3, "Frustum culling under shear", """
    a=[center,extents,linear,translation,planes]. Transform local 3D AABB by
    the 3x3 row-major matrix and translation. For each [nx,ny,nz,d] plane
    evaluate n dot worldPoint + d. Return -1 if strictly negative everywhere,
    1 if nonnegative everywhere, else 0. Append overall classification (-1 if
    any -1 else 1 if all 1 else 0). Test the transformed box, not its world
    axis-aligned enclosure. Zero extents and singular transforms are valid.""",
    [[[0,0,0],[1,1,1],[[1,0,0],[0,1,0],[0,0,1]],[0,0,0],[[1,0,0,2]]]] +
    [[[1,0,2],[i%5,1,1],[[1,i,0],[0,1,0],[0,1,-1]],[0,i,2],
          [[1,-i,0,i*i],[0,0,1,1],[0,1,0,-i],[1,-i,0,i*i-3],[0,-1,0,-i]] +
          [[0,1,-1,j-2*i] for j in range(i,2*i)]]
              for i in range(1,24)], [1,1], """
    center,extent,matrix,translation,planes=a
    return [1]*(1+len(planes))
    """)
def cull(a):
    from itertools import product
    center,e,m,t,planes=a
    def dot(x,y):
        return sum(v*w for v,w in zip(x,y))
    corners=[]
    for signs in product([-1,1],repeat=3):
        q=[c+r*s for c,r,s in zip(center,e,signs)]
        corners.append([dot(row,q)+b for row,b in zip(m,t)])
    out=[]
    for *n,d in planes:
        ds=[dot(n,x)+d for x in corners]
        out.append(-1 if max(ds)<0 else 1 if min(ds)>=0 else 0)
    return out+[min(out,default=1)]


@cpp_project("cg46", 3, "Tangent frame handedness", """
    a contains three vertices [x,y,z,u,v] in order A,B,C. Define E=B-A,
    F=C-A in position, with texture deltas (du1,dv1),(du2,dv2).
    If either triangle has exactly zero area return []. Otherwise use unit
    N=normalize(E cross F). Solve E=T*du1+Bitan*dv1, F=T*du2+Bitan*dv2.
    Orthogonalize T against N then normalize it. Return [Tx,Ty,Tz,sign]
    where sign is -1 if dot(N cross T,Bitan)<0 else +1. Integer coordinates
    of magnitude <=10000. Keep the UV determinant helper.""",
    [[0,0,0,0,0,1,0,0,1,0,0,1,0,0,1]] +
    [[0,0,0,1,2, i,1,-1,2,2+i%4, 0,i,2,3,2-i%3] for i in range(1,24)],
    [1,0,0,1], "return {1,0,0,det(a)<0?-1.:1.};", """
    double d=det(a);
    if (!d) return {};
    Row e(3),f(3),t(3);
    for (int j=0;j<3;++j) {
        e[j]=a[5+j]-a[j]; f[j]=a[10+j]-a[j];
        t[j]=(e[j]*(a[14]-a[4])-f[j]*(a[9]-a[4]))/d;
    }
    bool valid=false;
    for (int i=0;i<3;i++) {
        int j=(i+1)%3;
        if (e[i]*f[j]!=e[j]*f[i]) valid=true;
    }
    if (!valid) return {};
    double n=std::hypot(t[0],t[1],t[2]);
    for (auto& v:t) v/=n;
    t.push_back(d<0?-1:1);
    return t;
    """, headers="cmath", real=True, helper=(
        "inline double det(const Row& a) { return a[8]*a[14]-a[9]*a[13]; }",
        "inline double det(const Row& a) { return (a[8]-a[3])*(a[14]-a[4])-(a[9]-a[4])*(a[13]-a[3]); }"))
def tangent(a):
    import math
    e,f=[[a[k+j]-a[j] for j in range(5)] for k in (5,10)]
    det=e[3]*f[4]-f[3]*e[4]
    def cross(x,y):
        return [x[j-2]*y[j-1]-x[j-1]*y[j-2] for j in range(3)]
    n=cross(e[:3],f[:3])
    if not det or not any(n):
        return []
    t=[(x*f[4]-y*e[4])/det for x,y in zip(e[:3],f[:3])]
    b=[(y*e[3]-x*f[3])/det for x,y in zip(e[:3],f[:3])]
    sign=-1 if sum(x*y for x,y in zip(cross(n,t),b))<0 else 1
    return [x/math.hypot(*t) for x in t]+[sign]
