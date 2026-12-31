from controller.collection_tasks import graphics


from random import Random


def cases():
    for k in range(28):
        rnd = Random(k + 124)
        n = 5 + k % 7
        m = n if k < 4 else n + k % 4
        yield [
            n,
            m,
            k % 3 - 1,
            0 if k < 4 else k % 5 - 2,
            int(k >= 4 and k % 7 == 0),
            k + 2,
            *[rnd.randrange(12, 82) for _ in range(n)],
            *[rnd.randrange(8, 89) for _ in range(m)],
            *[rnd.randrange(7, 12) for _ in range(n)],
            *[rnd.randrange(7, 12) for _ in range(m)],
        ]


def oracle(row):
    n, m, d, j, cut, w = row[:6]
    c = row[6 : 6 + n]
    b = row[6 + n : 6 + n + m]
    z = row[6 + n + m :]
    out = []
    for i, x in enumerate(c):
        q = ((4 * i + 2 + d + j) * m) // (4 * n)
        yes = not cut and 0 <= q < m and abs(z[i] - z[n + q]) <= 1
        ns = c[max(0, i - 1) : i + 2]
        y = sorted((min(ns), b[q], max(ns)))[1] if yes else x
        out.extend([int(yes), (x * (32 - w) + w * y) / 32])
    return out


SPEC = """
One scanline [n,m,motion,jitterDelta,cut,weight,current n,history m,
currentDepth n,historyDepth m]. Values are linear luminance. For current
pixel i add (motion+jitterDelta)/4 to its center i+0.5, scale by m/n and
floor for the history index. Reject outside history, on cut, or absolute
depth difference >1. For a valid sample clamp history to the min/max of
the current pixel and its existing immediate neighbors. Blend history
fraction weight/32. Emit [acceptedBit,linearResult] pairs, unchanged
current on rejection. Negative coordinates must not truncate to zero.
"""
HEAD = """
    int n=r[0],m=r[1],z=6+n+m;
    Row out;
"""
REF = HEAD + """
    for(int i=0;i<n;++i){
        int q=std::floor((i+.5+(r[2]+r[3])/4)*m/n);
        double x=r[6+i],y=x;
        bool valid=!r[4] && q>=0 && q<m && std::abs(r[z+i]-r[z+n+q])<=1;
        if(valid){
            auto [lo,hi]=std::minmax_element(r.begin()+6+std::max(0,i-1),r.begin()+6+std::min(n,i+2));
            y=std::clamp(r[6+n+q],*lo,*hi);
        }
        out.push_back(valid);out.push_back(std::lerp(x,y,r[5]/32));
    }
    return out;
"""
ALT = HEAD + """
    for(int i=0;i<n;++i){
        int t=int(4*i+2+r[2]+r[3])*m,j=t/(4*n);
        double x=r[6+i],a=r[6+std::max(i-1,0)],b=r[6+std::min(i+1,n-1)];
        if(r[4]||t<0||j>=m||std::abs(r[z+i]-r[z+n+j])>=2)out.insert(out.end(),{0,x});
        else{
            double old=std::max(std::min({a,x,b}),std::min(r[6+n+j],std::max({a,x,b})));
            out.insert(out.end(),{1,x+(old-x)*r[5]/32});
        }
    }
    return out;
"""
START = HEAD + """
    for(int i=0;i<n;++i)out.insert(out.end(),{0,r[6+i]});
    return out;
"""


def build():
    return graphics(
        "CG-058",
        "Temporal reconstruction",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {"jitter": ("r[2]+r[3]", "r[2]"), "resize": (")*m/n", ")"), "cut": ("!r[4] &&", "")},
        floating=True,
    )
