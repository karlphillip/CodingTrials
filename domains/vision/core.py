"""Computer vision code, including pitched images and exact pixel decisions."""

from controller.core.catalog import project, cpp_project


def images():
    yield [1,1,1,7]
    for i in range(1,24):
        w,h=2+i%5, 1+i%6
        pitch=w+1+i%3
        yield [w,h,pitch,*[(x*17+y*11+i)%53 if x<w else 255
                          for y in range(h) for x in range(pitch)]]


@project("cv31", 1, "Pitched camera orientation", """
    a=[w,h,pitch,*pixels]. Rotate visible image 90 degrees clockwise, then
    mirror horizontally in destination coordinates. Output [newWidth,newHeight,
    *packedRowMajorPixels]. Pitch counts samples. Never include padding.""",
    images(), [1,1,7], "return a[:2]+a[3:]")
def orient(a):
    w,h,p,*d=a
    return [h,w]+[d[y*p+x] for x in range(w) for y in range(h)]


@cpp_project("cv32", 1, "Local contrast mask", """
    a=[w,h,pitch,*grayscale] with positive dimensions, pitch in samples.
    Emit packed row-major bits. Set a bit iff the pixel is >= the exact mean
    in the clipped 5x5 window centered on it. No padding or reflection.""",
    images(), [1], "return Row(int(a[0]*a[1]),1);", """
    int w=a[0],h=a[1],p=a[2]; Row result;
    for (int y=0;y<h;++y) for (int x=0;x<w;++x) {
        int n=0,s=0;
        for (int j=y-2;j<=y+2;++j) for (int i=x-2;i<=x+2;++i)
            if (j>=0 && j<h && i>=0 && i<w) { ++n; s+=int(a[3+p*j+i]); }
        result.push_back(n*a[3+p*y+x]>=s);
    }
    return result;
    """)
def contrast(a):
    w,h,p,*d=a
    indices=[(x,y) for y in range(h) for x in range(w)]
    out=[]
    for x,y in indices:
        region=[d[j*p+i] for i,j in indices if max(abs(x-i),abs(y-j))<=2]
        out.append(int(d[y*p+x]*len(region)>=sum(region)))
    return out


@project("cv33", 1, "Edge hysteresis across tiles", """
    a=[w,h,pitch,*gradient]. Strong samples >=30 seed an 8-connected flood
    through visible samples >=12. Emit sorted packed row-major indices reached.
    Padding must never seed a component. Pitch in samples.""",
    images(), [], """
    w,h,p,*d=a
    return [j for j,x in enumerate(d) if x>=30]
    """)
def hysteresis(a):
    w,h,p,*d=a
    frontier=[(x,y) for y in range(h) for x in range(w) if d[y*p+x]>=30]
    seen=set(frontier)
    for x,y in frontier:
        for i in range(max(0,x-1),min(w,x+2)):
            for j in range(max(0,y-1),min(h,y+2)):
                if d[j*p+i]>=12 and (i,j) not in seen:
                    seen.add((i,j))
                    frontier.append((i,j))
    return sorted(y*w+x for x,y in seen)


@cpp_project("cv34", 1, "Manhattan distance to a tracked pixel", """
    a=[w,h,pitch,*gray]. Emit packed row-major minimum Manhattan distance to
    any visible sample >=40. Use -1 everywhere when none exists. Ignore padding.
    Use linear work in the number of pixels.""",
    images(), [-1], "return Row(int(a[0]*a[1]),-1);", """
    int w=a[0], h=a[1], n=w*h, p=a[2]; Row d(n,n+1);
    for (int i=0;i<n;++i) {
        if (a[3+i/w*p+i%w]>=40) d[i]=0;
        if (i%w) d[i]=std::min(d[i],d[i-1]+1);
        if (i>=w) d[i]=std::min(d[i],d[i-w]+1);
    }
    for (int i=n-1;i>=0;--i) {
        if (i%w<w-1) d[i]=std::min(d[i],d[i+1]+1);
        if (i+w<n) d[i]=std::min(d[i],d[i+w]+1);
    }
    for (double& v:d) if (v>n) v=-1;
    return d;
    """, headers="algorithm")
def distance(a):
    w,h,p,*d=a
    points=[(x,y) for y in range(h) for x in range(w)]
    targets=[(x,y) for x,y in points if d[y*p+x]>=40]
    return [min((abs(x-i)+abs(y-j) for i,j in targets),default=-1) for x,y in points]


@project("cv35", 2, "Class-aware detection suppression", """
    Each row [category,score,x,y,w,h] describes a positive-area half-open box.
    Consider by descending score then increasing input index. Keep a detection
    unless a previously KEPT one of the same class has IoU strictly greater
    than 1/2. Emit kept indices in selection order. Preserve the overlap policy.""",
    [[[1,1,0,0,1,1]]] + [[[0,i,0,0,3,2],[0,i,1,0,3,2],[1,8,0,0,3,2],
                     [0,6,0,0,3,2],[0,9,i%4,0,4,2],[0,9,10**9,i,2,2]] +
                     [[j%2,(3*j+i)%12,j*2,0,5,2] for j in range(i)] for i in range(1,24)],
    [0], """
    out=[]
    for i,b in enumerate(a):
        if not any(rule(b,a[j]) for j in out): out.append(i)
    return out
    """, helper="def rule(b,c): return b[2:4] == c[2:4]")
def suppress(a):
    def rule(b,c):
        k,_,x,y,w,h=b
        t,_,u,v,p,q=c
        s=max(0,min(x+w,u+p)-max(x,u))*max(0,min(y+h,v+q)-max(y,v))
        return k==t and 3*s>w*h+p*q
    out=[]
    for i in sorted(range(len(a)),key=lambda i:-a[i][1]):
        if not any(rule(a[i],a[j]) for j in out):
            out.append(i)
    return out


@cpp_project("cv36", 2, "Fractional stereo splats", """
    a=[width,focal,baseline,x,depth,...] on one scanline. Integer samples project
    to x - focal*baseline/depth. Round the exact rational to nearest pixel with
    ties towards positive infinity BEFORE clipping. Depth <=0 is invalid. If
    several samples land on a pixel prefer smallest depth then earlier input.
    Emit winning zero-based sample indices or -1. Focal and depth magnitudes
    <=10^6, signed baseline magnitude <=10^6, width <=1000, x in range.""",
    [[2,1,0,1,3]] + [[8+i%6, 2*i+1, 1, 2, 2*(2*i+1), 0, 2*(2*i+1),
                3, 2*(2*i+1), 1,0, 4,2*i+1, 5,2*i+1, 4,2*i+1,
                7,4*i+1, 6,4*i+3, *[v for j in range(i) for v in (j%8,1+(i*j)%23)]]
                 for i in range(1,24)],
    [-1,0], """
    Row out(int(a.front()),-1);
    for (int j=3;j<int(a.size());j+=2) out[int(a[j])]=(j-3)/2;
    return out;
    """, """
    int w=a[0]; Row out(w,-1), z(w,1e9);
    long long shift=static_cast<long long>(a[1])*static_cast<long long>(a[2]);
    for (int j=3;j<int(a.size());j+=2) {
        long long d=a[j+1];
        if (d<=0) continue;
        long long num=2*(int(a[j])*d-shift)+d;
        if (num<0) continue;
        long long k=num/(2*d);
        if (k<w && d<z[k]) { z[k]=d; out[k]=(j-3)/2; }
    }
    return out;
    """)
def splats(a):
    from fractions import Fraction
    import math
    w,f,b=a[:3]
    out=[-1]*w
    for d,i,x in sorted((d,i,x) for i,(x,d) in enumerate(zip(a[3::2],a[4::2])) if d>0):
        k=math.floor(x-Fraction(f*b,d)+Fraction(1,2))
        if 0<=k<w and out[k]<0:
            out[k]=i
    return out


@project("cv37", 2, "Deterministic line consensus", """
    a is a list of integer [x,y] features. For every pair i<j of distinct
    positions count all features within perpendicular distance 1 inclusive of
    its infinite line. Maximize count then minimize sum of squared inlier
    distances EXACTLY then minimize (i,j). Emit [i,j,*sortedInlierIndices] or
    [-1] if no candidate exists. Repeated features retain distinct indices.""",
    [[[0,0],[1,1]]] + [[[0,0],[i,1],[i,1],[i*2,2],[i,0],[1,i],[0,1],[-i,-2]] +
                         [[j, (j*j+i)%6] for j in range(i)]
                         for i in range(1,24)], [0,1,0,1],
    "return [0,1,*range(len(a))] if len(a)>1 else [-1]")
def lines(a):
    from fractions import Fraction
    opts=[]
    for j,(x,y) in enumerate(a):
        for i,(u,v) in enumerate(a[:j]):
            norm=(x-u)**2+(y-v)**2
            if norm:
                errors=[((x-u)*(t-v)-(y-v)*(s-u))**2 for s,t in a]
                ids=[k for k,e in enumerate(errors) if e<=norm]
                opts.append((-len(ids),Fraction(sum(errors[k] for k in ids),norm),i,j,ids))
    if not opts:
        return [-1]
    _,_,i,j,ids=min(opts)
    return [i,j,*ids]


@cpp_project("cv38", 2, "Lens distortion field", """
    a=[fx,fy,cx,cy,k1,k2,p1,p2, x,y,...], pixel coordinates, positive focal lengths.
    Normalize by subtracting center then dividing by focal length. For normalized
    (u,v), s=u^2+v^2, m=1+k1*s+k2*s^2. Distort to
    (u*m+2*p1*u*v+p2*(s+2*u^2), v*m+p1*(s+2*v^2)+2*p2*u*v).
    Emit flattened distorted pixel pairs. Keep the radial policy in its header.""",
    [[1,1,0,0,0,0,0,0,2,3]] + [[20+i,55,2,-3,.01*i,-.05,-.001*i,.004,
                                 i,7, 2,-3, 10,-12, -i,24] for i in range(1,24)],
    [2,3], """
    Row out;
    for (int j=8;j<int(a.size());++j) out.push_back(a[j]*factor(0,a[4],a[5]));
    return out;
    """, """
    Row out;
    for (int j=8;j<int(a.size());j+=2) {
        double x=(a[j]-a[2])/a[0],y=(a[j+1]-a[3])/a[1],s=x*x+y*y;
        double m=factor(s,a[4],a[5]);
        out.push_back(a[2]+a[0]*(x*m+2*a[6]*x*y+a[7]*(s+2*x*x)));
        out.push_back(a[3]+a[1]*(y*m+2*a[7]*x*y+a[6]*(s+2*y*y)));
    }
    return out;
    """, real=True, helper=("inline double factor(double s,double k,double l) {return 1+k*s;}",
                   "inline double factor(double s,double k,double l) {return 1+s*(k+s*l);}"))
def lens(a):
    fx,fy,cx,cy,k,h,p,q=a[:8]
    out=[]
    for x,y in zip(a[8::2],a[9::2]):
        u,v=(x-cx)/fx,(y-cy)/fy
        r=u*u+v*v
        m=1+k*r+h*r*r
        out.extend((cx+fx*(u*m+2*p*u*v+q*(3*u*u+v*v)),
                    cy+fy*(v*m+2*q*u*v+p*(u*u+3*v*v))))
    return out


@project("cv39", 2, "Forward and backward descriptor agreement", """
    a=[left,right] contains unsigned integer bit descriptors. Use Hamming distance.
    For each left feature, require two right neighbors, nearest distance strictly
    less than 0.75 times second distance, and a reverse best match back to that
    left feature. Break distance ties by lower index. Emit flattened [left,right]
    pairs sorted by left index. Empty descriptor sets are valid.""",
    [[[],[]]] + [[[i,0,i,255,i^3,1<<59], [i,1,i^7,0,1<<59,255,255][:2+i%6]]
                   for i in range(1,24)], [], """
    return [n for j,x in enumerate(a[0]) if x in a[1] for n in (j,a[1].index(x))]
    """)
def match(a):
    left,right=a
    if len(right)<2:
        return []
    out=[]
    for i,x in enumerate(left):
        (d,j),(e,_) = sorted(((x^y).bit_count(),j) for j,y in enumerate(right))[:2]
        if 4*d<3*e and min(range(len(left)), key=lambda k:(left[k]^right[j]).bit_count())==i:
            out.extend((i,j))
    return out


@cpp_project("cv40", 2, "Missing-depth bilinear sampling", """
    a=[w,h, w*h depths, x,y,...]. Bilinear weights around integer pixel centers.
    Ignore outside neighbors and nonpositive depths. Renormalize remaining weights.
    Emit one depth per query, -1 if zero total weight. Coordinates may be negative.""",
    [[1,1,4,0,0]] + [[2,2,i,0,-1,7, -.25,.25, 1,0, .5,.5, 1.5,1, 2,1, .1*i,.4]
                     for i in range(1,24)], [4], "return Row((a.size()-2-int(a[0]*a[1]))/2,a[2]);", """
    int w=a[0],h=a[1]; Row out;
    for (int j=2+w*h;j<int(a.size());j+=2) {
        double x=a[j],y=a[j+1],sum=0,n=0;
        for (int u=int(std::floor(x));u<=std::floor(x)+1;u++)
            for (int v=int(std::floor(y));v<=std::floor(y)+1;v++)
                if (u>=0 && u<w && v>=0 && v<h && a[2+v*w+u]>0) {
                    double t=(1-std::abs(u-x))*(1-std::abs(v-y));
                    n+=t; sum+=t*a[2+v*w+u];
                }
        out.push_back(n?sum/n:-1);
    }
    return out;
    """, headers="cmath", real=True)
def bilinear(a):
    w,h=a[:2]
    out=[]
    coords=a[2+w*h:]
    for x,y in zip(coords[::2],coords[1::2]):
        weights=[(max(0,1-abs(x-i))*max(0,1-abs(y-j)),a[2+j*w+i])
                 for i in range(w) for j in range(h) if a[2+j*w+i]>0]
        n=sum(t for t,d in weights)
        out.append(sum(t*d for t,d in weights)/n if n else -1)
    return out


@project("cv41", 3, "Temporal seam with bend penalties", """
    a=[bend,costImage]. Find an unbroken path top to bottom choosing one column
    per row. Neighboring columns differ by at most 1. Negative pixels are blocked.
    Cost is sum of chosen pixels plus bend each time two consecutive signed
    horizontal steps differ. No first step penalty. Return [minimum,*columns],
    lexicographically smallest column vector on ties, or [-1] if impossible.
    Rectangular nonempty image. Avoid enumerating entire paths.""",
    [[1,[[3]]]] + [[i%7, [[-1 if (i*r+x)%11==0 or (i%7==3 and r==2) else
                   (i+3*r+x*x)%6 for x in range(3+i%4)] for r in range(3+i)]]
                     for i in range(1,24)], [3,0], """
    b,image=a
    return [sum(map(min,image)),*(line.index(min(line)) for line in image)]
    """)
def seam(a):
    b,im=a
    layer={(i,None):(x,[i]) for i,x in enumerate(im[0]) if x>=0}
    for row in im[1:]:
        nxt={}
        for (x,d),(cost,seq) in layer.items():
            for j in (x-1,x,x+1):
                if 0<=j<len(row) and row[j]>=0:
                    k=j,j-x
                    candidate=cost+row[j]+b*(d is not None and d!=j-x),seq+[j]
                    nxt[k]=min(candidate,nxt.get(k,candidate))
        layer=nxt
    if not layer:
        return [-1]
    c,seq=min(layer.values())
    return [c,*seq]


@cpp_project("cv42", 3, "Stereo consistency along an occluded row", """
    a=[n,maxDisparity,penalty, n left samples, n right samples]. Align prefixes.
    A match between zero-based left i and right j costs absolute intensity
    difference and requires 0<=i-j<=maxDisparity. Skipping either sample costs
    penalty. Consume both rows completely. When backtracking minimum cost from
    the end prefer match, then skip left, then skip right. Emit total cost
    followed by disparity i-j for each left sample (-1 if skipped). n<=128.""",
    [[1,0,3,7,7]] + [[n,1+i%4,1+i%5,*[(k*i+3)%11 for k in range(n)],
              *[((k+1)*i+3)%11 for k in range(n)]] for i in range(1,24) for n in [i+3]],
    [0,0], "return Row(int(a.front())+1,0);", """
    int n=a[0],stride=n+1; double p=a[2];
    Row costs(stride*stride),out(stride,-1);
    std::vector<int> step(stride*stride);
    for (int i=0;i<=n;++i) for (int j=0;j<=n;++j) {
        int k=i*stride+j;
        if (!k) continue;
        costs[k]=1e20;
        auto update=[&](int back,double add) {
            double c=costs[k-back]+add;
            if (c<costs[k]) {costs[k]=c; step[k]=back;}
        };
        if (i && j && i>=j && i-j<=a[1])
            update(stride+1,std::abs(a[2+i]-a[2+n+j]));
        if (i) update(stride,p);
        if (j) update(1,p);
    }
    out[0]=costs.back();
    for (int k=int(costs.size())-1;k>0;k-=step[k])
        if (step[k]==stride+1) out[k/stride]=k/stride-k%stride;
    return out;
    """, headers="cmath")
def stereo(a):
    from functools import lru_cache
    n,m,p=a[:3]
    @lru_cache(None)
    def f(i,j):
        if not i or not j:
            return (i+j)*p,[-1]*i
        paths=[]
        if 0<=i-j<=m:
            c,x=f(i-1,j-1)
            paths.append((c+abs(a[2+i]-a[2+n+j]),x+[i-j]))
        c,x=f(i-1,j)
        paths.append((c+p,x+[-1]))
        c,x=f(i,j-1)
        paths.append((c+p,x))
        return min(paths,key=lambda v:v[0])
    c,x=f(n,n)
    return [c,*x]


@project("cv43", 3, "Closed regions with nested islands", """
    a is a nonempty binary image. Label foreground by 8-connectivity in order
    of first row-major pixel. Background uses 4-connectivity. A background
    component touching any image edge is exterior. For each foreground component
    emit [area,4-edge perimeter,number of DISTINCT interior background components
    sharing a side]. An interior component may touch more than one object.""",
    [[[1]]] + [[[int(x in (1,n-2) or y in (1,n-2) or (x==y and 2<x<n-3)
                 or (i%3==0 and x==3 and y==4)) if 0<x<n-1 and 0<y<n-1 else 0
                 for x in range(n)] for y in range(n)] for i in range(1,24) for n in [i+5]],
    [1,4,0], """
    s=sum(map(sum,a))
    return [s,4*s,0] if s else []
    """)
def objects(a):
    h,w=len(a),len(a[0])
    labels,groups,inside={},[],set()
    sides=((1,0),(-1,0),(0,1),(0,-1))
    for y in range(h):
        for x in range(w):
            if (x,y) in labels:
                continue
            fg=a[y][x]
            pts=[(x,y)]
            label=len(groups)
            labels[x,y]=label
            for u,v in pts:
                for dx,dy in sides+(((1,1),(1,-1),(-1,1),(-1,-1)) if fg else ()):
                    i,j=u+dx,v+dy
                    if 0<=i<w and 0<=j<h and (i,j) not in labels and a[j][i]==fg:
                        labels[i,j]=label
                        pts.append((i,j))
            if not fg and all(0<u<w-1 and 0<v<h-1 for u,v in pts):
                inside.add(label)
            groups.append((fg,pts))
    out=[]
    for k,(fg,pts) in enumerate(groups):
        if fg:
            adj=[labels.get((x+dx,y+dy)) for x,y in pts for dx,dy in sides]
            out.extend((len(pts),sum(v!=k for v in adj),len(set(adj)&inside)))
    return out


@cpp_project("cv44", 3, "Calibration from weighted correspondences", """
    a contains [x,y,u,v,weight] rows, weight nonnegative. Fit the orientation-
    preserving similarity u=c*x-s*y+tx, v=s*x+c*y+ty minimizing weighted sum
    of squared residuals. Emit [c,s,tx,ty] or [] if no positive weight or if all
    positive-weight inputs coincide. Source coordinates may share large offsets.
    Data are integers, including any noisy observations.""",
    [[0,0,0,0,1,1,0,1,0,1]] + [[z for j in range(6) for x,y in
           [(off+j*(i%4),off+j*j*(i%4))] for z in (x,y,2*x+y+5,-x+2*y-i,0 if j==2 else j+1)]
           for i in range(1,24) for off in [10**9 if i>=16 else i]],
    [1,0,0,0], "return {1,0,0,0};", """
    long double w=0,x=0,y=0,u=0,v=0;
    for (int j=0;j<int(a.size());j+=5) {
        long double p=a[j+4]; w+=p;
        x+=p*a[j]; y+=p*a[j+1]; u+=p*a[j+2]; v+=p*a[j+3];
    }
    if (!w) return {};
    x/=w; y/=w; u/=w; v/=w;
    long double dot=0,cross=0,n=0;
    for (int j=0;j<int(a.size());j+=5) {
        long double p=a[j+4], dx=a[j]-x,dy=a[j+1]-y,du=a[j+2]-u,dv=a[j+3]-v;
        dot+=p*(dx*du+dy*dv); cross+=p*(dx*dv-dy*du); n+=p*(dx*dx+dy*dy);
    }
    if (!n) return {};
    long double c=dot/n,s=cross/n;
    return {double(c),double(s),double(u-c*x+s*y),double(v-s*x-c*y)};
    """, real=True)
def similarity(a):
    from fractions import Fraction
    rows=list(zip(*(a[k::5] for k in range(5))))
    n=sum(r[4] for r in rows)
    if not n:
        return []
    x,y,u,v=[Fraction(sum(r[k]*r[4] for r in rows),n) for k in range(4)]
    pairs=[(i-x,j-y,m-u,b-v,w) for i,j,m,b,w in rows]
    denom=sum(w*(i*i+j*j) for i,j,m,b,w in pairs)
    if not denom:
        return []
    c=sum(w*(i*m+j*b) for i,j,m,b,w in pairs)/denom
    s=sum(w*(i*b-j*m) for i,j,m,b,w in pairs)/denom
    return list(map(float,(c,s,u-c*x+s*y,v-s*x-c*y)))


@project("cv45", 3, "Subpixel polygon coverage", """
    a=[width,height,polygon] in image coordinates. Polygon vertices are integer
    pairs, closed implicitly. For each pixel (x,y) in row-major order count
    samples (x+u/4,y+v/4), u,v in {1,3}, inside or ON the polygon boundary.
    Use the even-odd rule. Concave, self-intersecting and repeated edges possible.
    A zero-length edge only covers its own point.""",
    [[1,1,[[0,0],[1,0],[1,1],[0,1]]]] + [[i+2,5,[[0,0],[i+1,4],[i,4],[1,1],
           [1,1],[i+2,0],[0,4],[-1,i%4]]] for i in range(1,24)], [4],
    "return [4]*(a[0]*a[1])")
def polygon(a):
    w,h,pts=a
    pts=[(4*x,4*y) for x,y in pts]
    def hit(x,y):
        inside=False
        for (i,j),(u,v) in zip(pts,pts[1:]+pts[:1]):
            cross=(u-i)*(y-j)-(v-j)*(x-i)
            if cross==0 and min(i,u)<=x<=max(i,u) and min(j,v)<=y<=max(j,v):
                return True
            if (j>y)!=(v>y) and (cross>0)==(v>j):
                inside=not inside
        return inside
    return [sum(hit(4*x+i,4*y+j) for i in (1,3) for j in (1,3))
            for y in range(h) for x in range(w)]


@cpp_project("cv46", 3, "Rectified depth with principal point offsets", """
    a=[fx,baseline,cLeft,cRight,width, xLeft,xRight,...]. Positive integer fx and
    baseline. Disparity d=(xLeft-cLeft)-(xRight-cRight). Emit pairs [depth,bin].
    If d<=0 emit [-1,-1]. Else depth=fx*baseline/d rounded to nearest integer,
    ties to EVEN. Bin is floor((xLeft+xRight-cLeft-cRight)/2 + 0.5), replaced
    with -1 outside [0,width). All inputs are integers of magnitude <=10^7.
    Preserve the rounding helper API.""",
    [[1,2,0,0,3,2,1]] + [[2*i+1,2*i+1,i,-i,7, i+3,-i+1,i+5,-i+1,
              i+4,-i+4,i-1,-i-4,i+8,-i+7,i+5,-i-2] for i in range(1,24)],
    [2,2], """
    Row out;
    for (int j=5;j<int(a.size());j+=2) {
        out.push_back(quantize(a[0]*a[1],1)); out.push_back(a[j]);
    }
    return out;
    """, """
    Row out;
    for (int j=5;j<int(a.size());j+=2) {
        long long l=a[j]-a[2],r=a[j+1]-a[3],b=l+r+1;
        if (l<=r) { out.insert(out.end(),{-1,-1}); continue; }
        out.push_back(quantize(static_cast<long long>(a[0])*int(a[1]),l-r));
        out.push_back(b>=0 && b/2<a[4] ? b/2 : -1);
    }
    return out;
    """, helper=("inline long long quantize(long long n,long long d) { return n/d; }",
                 """inline long long quantize(long long n,long long d) {
    long long q=n/d,r=2*(n%d);
    return q+(r>d || (r==d && q%2));
}"""))
def rectified(a):
    from fractions import Fraction
    fx,b,l,r,w=a[:5]
    out=[]
    for x,y in zip(a[5::2],a[6::2]):
        d=x-l-y+r
        k=(x+y-l-r+1)//2
        out.extend((round(Fraction(fx*b,d)),k if 0<=k<w else -1) if d>0 else (-1,-1))
    return out
