from controller.collection_tasks import graphics


from random import Random


def cases():
    for k in range(28):
        rng = Random(550 + k)
        w, h = 4 + k % 6, 4 + k % 5
        row = [w, h, int(k >= 4 and k % 2), 1 if k < 4 else k % 3, k + 20]
        for j in range(w * h):
            row.append(0 if k >= 4 and k % 5 == 1 and j == w * h - 1 else rng.randint(1, 85))
        yield row


def oracle(row):
    w, h, rev, near, depth = row[:5]
    out = []
    for y in range(h):
        for x in range(w):
            z = row[5 + y * w + x]
            visible = near == 0 or not z or (depth >= z if rev else depth <= z)
            out.append(int(visible))
    # Query an entire suffix rectangle starting at each pixel.
    return [
        int(any(out[j * w + i] for j in range(y, h) for i in range(x, w)))
        for y in range(h)
        for x in range(w)
    ]


SPEC = """
Row [w,h,reverse,nearFlag,depth, row-major occluder samples]. A zero
sample is uncovered. Return a row-major visibility bit for EVERY suffix
rectangle [x,w) × [y,h) at the given constant query depth. Any uncovered
or passing sample makes it visible. Smaller depth normally wins, larger wins
if reverse=1, ties pass. nearFlag=0 means crossing the near plane and must
always be kept. Other values are fully in front. Account for odd borders.
Use O(w*h) work by sharing reduction results across the hierarchy.
"""
HEAD = """
    int w=r[0],h=r[1];
    Row a(w*h);
"""
REF = HEAD + """
    for(int y=h-1;y>=0;--y)for(int x=w-1;x>=0;--x){
        int i=y*w+x;
        double z=r[5+i];
        a[i]=(!r[3] || z==0 || (r[2]?r[4]>=z:r[4]<=z)
              || (x+1<w&&a[i+1]) || (y+1<h&&a[i+w]));
    }
    return a;
"""
ALT = HEAD + """
    double sign=r[2]?-1:1;
    Row col(w,-1e20);
    for(int y=h-1;y>=0;--y){
        double worst=-1e20;
        for(int x=w-1;x>=0;--x){
            int i=y*w+x;
            double v=r[5+i];
            col[x]=std::max(col[x],v?sign*v:1e20);
            worst=std::max(worst,col[x]);
            a[i]=r[3]==0||sign*r[4]<=worst;
        }
    }
    return a;
"""
START = HEAD + "    return Row(w*h,1);"


def build():
    return graphics(
        "CG-056",
        "Conservative hierarchical depth",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {"reversed": ("r[2]?", "false?"), "uncovered": ("z==0", "false"), "near": ("!r[3]", "false")},
    )
