"""C++20 maintenance projects with independent Python oracles."""

from controller.core.catalog import cpp_project

R = range(24)


@cpp_project("cp31", 1, "Packed signed instrumentation", """
    a=[bits,*bytes]. Decode contiguous little-endian bit fields of width 3..17
    with no alignment. The least significant bit of the first byte is first.
    Sign extend each field from two's complement. Ignore any incomplete tail.""",
    [[8, 1, 2]] + [[3+i%15, *[(j*83+11*i)%256 for j in range(i+3)]] for i in range(1,24)],
    [1,2], "return Row(a.begin()+1, a.end());", """
    Row out;
    int w = int(a[0]), n = 0;
    unsigned bits = 0;
    for (std::size_t j=1; j<a.size(); ++j) {
        bits |= unsigned(a[j]) << n;
        n += 8;
        while (n >= w) {
            int v = int(bits & ((1u << w)-1));
            if (v >= (1 << (w-1))) v -= 1 << w;
            out.push_back(v);
            bits >>= w;
            n -= w;
        }
    }
    return out;
    """)
def unpack(a):
    w, *data = a
    num = int.from_bytes(bytes(data), "little")
    s = 1 << (w-1)
    return [((num >> j) % (2*s) ^ s)-s for j in range(0,8*len(data)-w+1,w)]


@cpp_project("cp32", 1, "Reversible circular history", """
    a=[capacity,*ops]. Nonnegative ops append an ID evicting the oldest when full.
    -1 pops newest, -2 pops oldest, -3 reverses logical order. Emit each pop
    (-1 for empty). Capacity >= 1. Support constant time per operation.""",
    [[2,3,-1]] + [[1+i%6, -1, i, 11, -3, 5, -2, i+1, 3, 8, 9, 7, -3, -1, -2, -2, -1]
                      for i in range(1,24)], [3], """
    Row out, stack;
    for (std::size_t i=1;i<a.size();i++) {
        if (a[i]>=0) stack.push_back(a[i]);
        else if (a[i]!=-3) {
            out.push_back(stack.empty() ? -1 : stack.back());
            if (!stack.empty()) stack.pop_back();
        }
    }
    return out;
    """, """
    std::deque<double> q;
    bool rev=false;
    Row out;
    for (std::size_t j=1; j<a.size(); ++j) {
        double op=a[j];
        if (op==-3) { rev=!rev; continue; }
        if (op>=0) {
            if (rev) q.push_front(op); else q.push_back(op);
            if (q.size()>std::size_t(a[0])) {
                if (rev) q.pop_back(); else q.pop_front();
            }
        } else if (q.empty()) out.push_back(-1);
        else if ((op==-2)!=rev) { out.push_back(q.front()); q.pop_front(); }
        else { out.push_back(q.back()); q.pop_back(); }
    }
    return out;
    """, headers="deque")
def history(a):
    cap, *ops = a
    q, out = [], []
    for x in ops:
        if x == -3:
            q.reverse()
        elif x < 0:
            out.append(q.pop(0 if x == -2 else -1) if q else -1)
        else:
            q = (q+[x])[-cap:]
    return out


@cpp_project("cp33", 1, "Fixed point mixer", """
    a consists of [accumulator,sample,gain] triples of signed 32-bit integers.
    For each, multiply sample*gain exactly, divide by 65536 rounding to nearest
    (ties to even), THEN add accumulator and saturate to [-32768,32767].
    Emit one result per triple. Keep rounding in the policy header.""",
    [[0,2,65536]] + [[0,-i,32768, 0,i,32768, -i,32767,65537, i, -32769,65535,
                        0, -2147483648, -2147483648, i,0,9] for i in range(1,24)], [2], """
    Row out;
    for (std::size_t i=0;i<a.size();i+=3)
        out.push_back(a[i]+rounded(static_cast<long long>(a[i+1]*a[i+2])));
    return out;
    """, """
    Row out;
    for (std::size_t i=0;i<a.size();i+=3) {
        long long v=static_cast<long long>(a[i+1])*static_cast<long long>(a[i+2]);
        v=rounded(v)+static_cast<long long>(a[i]);
        out.push_back(v>32767 ? 32767 : (v < -32768 ? -32768 : v));
    }
    return out;
    """, helper=("inline long long rounded(long long n) { return n/65536; }", """
inline long long rounded(long long n) {
    long long q=n/65536, r=n%65536;
    if (r<0) r=-r;
    if (r>32768 || (r==32768 && q%2)) q+=n<0 ? -1 : 1;
    return q;
}"""))
def mixer(a):
    from fractions import Fraction
    return [max(-32768,min(32767,acc+round(Fraction(x*g,65536))))
            for acc,x,g in zip(a[::3],a[1::3],a[2::3])]


@cpp_project("cp34", 1, "Epoch reconstruction with late packets", """
    a=[last,*timestamps]. last is an absolute tick. Inputs are 16-bit low words.
    For each select the closest absolute tick to the high-water mark, preferring
    the older on a tie. Emit it even if negative, but never lower the mark.
    Tick magnitudes stay below 2^50.""",
    [[0,7]] + [[65536*(i if i<16 else 2**30+i)+65530, i, 65534, i+3, i+32771, 3, 50000]
                for i in range(1,24)], [7], "return Row(a.begin()+1,a.end());", """
    long long hi=static_cast<long long>(a.front());
    Row out;
    for (std::size_t i=1;i<a.size();++i) {
        long long diff=(static_cast<long long>(a[i])-hi)%65536;
        if (diff>=32768) diff-=65536;
        if (diff < -32768) diff+=65536;
        long long tick=hi+diff;
        if (tick>hi) hi=tick;
        out.push_back(tick);
    }
    return out;
    """)
def epoch(a):
    hi, *xs = a
    out = []
    for v in xs:
        tick = hi + (v-hi+32768)%65536-32768
        out.append(tick)
        hi = max(hi,tick)
    return out


@cpp_project("cp35", 2, "Band-limited monotonic queue", """
    a=[width,*samples]. For every prefix, use at most its last width values.
    Emit pairs [oldest index of the minimum, newest index of the maximum].
    Absolute zero-based sample indices. Positive width. Total linear time.""",
    [[1,3]] + [[2+i%8, *[(j*i)%7-3 for j in range(i+8)], 1,1,-7,-7,4,4]
                  for i in range(1,24)], [0,0], """
    Row out;
    for (int i=0;i<int(a.size())-1;++i) {
        out.push_back(i); out.push_back(i);
    }
    return out;
    """, """
    Row out;
    std::deque<int> lo,hi;
    for (int j=1;j<int(a.size());++j) {
        if (!lo.empty() && lo.front()<=j-int(a[0])) lo.pop_front();
        if (!hi.empty() && hi.front()<=j-int(a[0])) hi.pop_front();
        while (!lo.empty() && a[lo.back()]>a[j]) lo.pop_back();
        while (!hi.empty() && a[hi.back()]<=a[j]) hi.pop_back();
        lo.push_back(j); hi.push_back(j);
        out.push_back(lo.front()-1); out.push_back(hi.front()-1);
    }
    return out;
    """, headers="deque")
def extrema(a):
    n,*xs = a
    out = []
    for j in range(len(xs)):
        r = range(max(0,j-n+1),j+1)
        out.extend((min(r,key=lambda k: (xs[k],k)), max(r,key=lambda k: (xs[k],k))))
    return out


@cpp_project("cp36", 2, "Fragment coverage acknowledgements", """
    a=[length,offset,size,...]. Fragments describe half-open byte ranges, possibly
    out of bounds. Clip to [0,length). Emit after each insertion the contiguous
    prefix length and total UNIQUE covered bytes. Sizes nonnegative, length
    positive, coordinates up to +/- 4 billion. Storage must scale with fragments.""",
    [[7,0,3]] + [[4_000_000_000 if i>=16 else i+16, i,4, i+2,9, -i, 2*i, 0,0,
               i,3, i+12,1, 0,i+12, 3999999999,5] for i in range(1,24)], [3,3], """
    Row out;
    double sum=0;
    for (std::size_t j=2;j<a.size();j+=2) {
        sum+=a[j]; out.push_back(sum); out.push_back(sum);
    }
    return out;
    """, """
    Row out;
    std::map<double,double> spans;
    double total=0;
    for (std::size_t j=1;j<a.size();j+=2) {
        double l=std::max(0.,a[j]), r=std::min(a[0],a[j]+a[j+1]);
        if (l<r) {
            auto it=spans.lower_bound(l);
            if (it!=spans.begin() && std::prev(it)->second>=l) --it;
            while (it!=spans.end() && it->first<=r) {
                l=std::min(l,it->first); r=std::max(r,it->second);
                total-=it->second-it->first;
                it=spans.erase(it);
            }
            spans[l]=r; total+=r-l;
        }
        out.push_back(spans.contains(0)?spans.at(0):0); out.push_back(total);
    }
    return out;
    """, headers="map iterator algorithm")
def coverage(a):
    out, ranges = [], []
    for offset, size in zip(a[1::2],a[2::2]):
        ranges.append((max(0,offset),min(a[0],offset+size)))
        prefix = end = total = 0
        for l,r in sorted(ranges):
            if l <= prefix:
                prefix = max(prefix,r)
            total += max(0,r-max(end,l))
            end = max(end,r)
        out.extend((prefix,total))
    return out


@cpp_project("cp37", 2, "Rotating DMA buffer ownership", """
    a=[slots,op,index,generation,...]. Each slot starts free at generation zero.
    op 0 acquires the first free slot scanning cyclically from a cursor initially
    zero. Increment its generation and set refs to 1. Cursor moves one past it.
    Emit [slot,generation] or [-1,-1] if full. Ops 1 and 2 retain or release
    the supplied handle. Emit new refcount, or -1 for a stale, free or invalid
    handle. Refcount zero frees the slot. Slot count 1..16.""",
    [[1,0,0,0]] + [[1+i%3, *([0,0,0]*(1+i%3)), 0,0,0, 1,0,1, 2,0,1, 2,0,1,
                 0,0,0, 1,0,1, 2,0,2, 1,i,1, 2,-1,1,
                 *[v for j in range(i) for v in (j%3,j%2,j//3+1)]] for i in range(1,24)], [0,1], """
    Row out;
    for (std::size_t j=1;j<a.size();j+=3)
        if (!a[j]) { out.push_back(0); out.push_back(1); } else out.push_back(-1);
    return out;
    """, """
    int n=int(a[0]), next=0;
    std::vector<int> gen(n), refs(n);
    Row out;
    for (int j=1;j<int(a.size());j+=3) {
        int op=int(a[j]), k=int(a[j+1]);
        if (!op) {
            int d=0;
            while (d<n && refs[(next+d)%n]) ++d;
            if (d==n) { out.insert(out.end(),{-1,-1}); continue; }
            k=(next+d)%n; next=(k+1)%n; refs[k]=1;
            out.push_back(k); out.push_back(++gen[k]);
        } else if (k<0 || k>=n || !refs[k] || gen[k]!=a[j+2]) out.push_back(-1);
        else { refs[k]+=op==1?1:-1; out.push_back(refs[k]); }
    }
    return out;
    """)
def dma(a):
    n=a[0]
    refs, gen, out, cursor = {}, [0]*n, [], 0
    for op,k,g in zip(a[1::3],a[2::3],a[3::3]):
        if not op:
            slot = next(((cursor+j)%n for j in range(n) if (cursor+j)%n not in refs),None)
            if slot is None:
                out.extend((-1,-1))
                continue
            gen[slot]+=1
            cursor=(slot+1)%n
            refs[slot]=1
            out.extend((slot,gen[slot]))
        elif k in refs and g==gen[k]:
            refs[k]+=1 if op==1 else -1
            out.append(refs[k])
            if not refs[k]:
                del refs[k]
        else:
            out.append(-1)
    return out


@cpp_project("cp38", 2, "Interleaved delta channels", """
    a=[channels,tag,payload,...]. Each channel starts at zero. A negative tag
    -(k+1) sets channel k to the signed payload. A nonnegative tag k adds a
    ZigZag delta decoded from unsigned 32-bit payload (0,1,2,3 map to 0,-1,1,-2).
    Clamp the stored result to signed 32-bit after every step. Emit the changed
    value each time. Tags always reference valid channels. Keep policy separate.""",
    [[1,-1,10]] + [[2,-1,2147483647-i, 0,64, 1,2*i+1, 1,4294967295, 0,1, -2,0, 1,i]
                 for i in range(1,24)], [10], """
    Row out;
    for (std::size_t j=1;j<a.size();j+=2)
        out.push_back(a[j]<0?a[j+1]:delta(static_cast<unsigned>(a[j+1])));
    return out;
    """, """
    Row out, state(static_cast<std::size_t>(a[0]));
    for (std::size_t j=1;j<a.size();j+=2) {
        int tag=int(a[j]), k=tag<0 ? -tag-1 : tag;
        double v=tag<0 ? a[j+1] : state[k]+delta(static_cast<unsigned>(a[j+1]));
        state[k]=v>2147483647.?2147483647.:(v< -2147483648.?-2147483648.:v);
        out.push_back(state[k]);
    }
    return out;
    """,
    helper=("inline long long delta(unsigned x) { return x/2; }",
            "inline long long delta(unsigned x) { return x%2 ? -1LL-(x/2) : x/2; }"))
def deltas(a):
    s, out = [0]*a[0],[]
    for k,v in zip(a[1::2],a[2::2]):
        if k<0:
            k=-k-1
            s[k]=v
        else:
            s[k]=max(-2**31,min(2**31-1,s[k]+((v>>1)^-(v&1))))
        out.append(s[k])
    return out


@cpp_project("cp39", 2, "Overlapping scatter transfers", """
    a=[n, n initial values, then src,dst,count triples]. Copy cyclically modulo n.
    Each transfer reads a snapshot BEFORE that transfer. Later writes win if a
    destination repeats. Transfers see earlier writes. Emit the final buffer.
    Starts are in range and count is nonnegative. n >= 1.""",
    [[2,4,9]] + [[i+3, *range(i+3), 0,1,i+2, i,2,i+6, 1,0,i%5] for i in range(1,24)],
    [4,9], """
    int n=int(a[0]);
    Row b(a.begin()+1,a.begin()+1+n);
    for (int j=n+1;j<int(a.size());j+=3)
        for (int k=0;k<a[j+2];++k) b[(int(a[j+1])+k)%n]=b[(int(a[j])+k)%n];
    return b;
    """, """
    int n=int(a[0]);
    Row b(a.begin()+1,a.begin()+1+n);
    for (int j=n+1;j<int(a.size());j+=3) {
        Row before=b;
        for (int k=0;k<a[j+2];++k)
            b[(int(a[j+1])+k)%n]=before[(int(a[j])+k)%n];
    }
    return b;
    """)
def scatter(a):
    n=a[0]
    b=a[1:n+1]
    for s,d,c in zip(a[n+1::3],a[n+2::3],a[n+3::3]):
        tmp=[b[(s+i)%n] for i in range(c)]
        for i,v in enumerate(tmp):
            b[(d+i)%n]=v
    return b


@cpp_project("cp40", 2, "Fractional token bucket", """
    a=[capacity,p,q, t,cost,...]. Bucket starts full at t=0. Add p/q tokens per
    tick capped at capacity. For each request, deduct its cost only if available.
    Emit [accepted 0/1, whole tokens left] pairs. Preserve fractional credit.
    Times nondecreasing up to 10^15, remaining inputs positive integers <=10^6.
    Avoid overflow and floating drift even over a long idle interval.""",
    [[4,1,1,0,2]] + [[5, i, i+2, 0,5, 1,1, 2,1, 3,1, 5,1, 7,1,
              *[x for j in range(i) for x in (8+j, j%4+1)],
              10**15 if i>=16 else i+8, 6, 10**15, 5, 10**15, 1] for i in range(1,24)],
    [1,2], """
    Row out;
    for (std::size_t j=4;j<a.size();j+=2) {
        out.push_back(a[j]<=a[0]); out.push_back(a[0]-a[j]);
    }
    return out;
    """, """
    long long p=a[1], q=a[2], cap=q*static_cast<long long>(a[0]), left=cap, last=0;
    Row out;
    for (std::size_t j=3;j<a.size();j+=2) {
        long long t=a[j], dt=t-last, cost=q*static_cast<long long>(a[j+1]);
        left=dt>=(cap-left+p-1)/p?cap:left+dt*p;
        last=t;
        out.push_back(cost<=left);
        if (cost<=left) left-=cost;
        out.push_back(left/q);
    }
    return out;
    """)
def bucket(a):
    from fractions import Fraction
    cap,p,q=a[:3]
    balance,prev,out=cap,0,[]
    for t,c in zip(a[3::2],a[4::2]):
        balance=min(cap,balance+Fraction((t-prev)*p,q))
        good=balance>=c
        balance-=c*good
        out.extend((int(good),int(balance)))
        prev=t
    return out


@cpp_project("cp41", 3, "Lane assignment with prohibited moves", """
    a=[n, row-major n by n costs]. -1 means forbidden. Assign distinct columns
    to rows, minimizing total cost and then the column vector lexicographically.
    Emit [cost,*columns] with zero-based columns, or [-1] if impossible.
    n=1..12. Allowed costs 0..10^9. Avoid factorial enumeration.""",
    [[1,7]] + [[n, *[(-1 if (r+c+i)%6==0 or (i%7==3 and not r) else
                   ((r*7+c*3+i)%5)*(10**8 if i>=16 else i)) for r in range(n) for c in range(n)]]
              for i in range(1,24) for n in [2+i%8 if i<16 else 9+i%4]],
    [7,0], """
    int n=a[0]; Row out{0};
    for (int i=0;i<n;++i) { out[0]+=a[1+i*n+i]; out.push_back(i); }
    return out;
    """, """
    int n=a[0], end=(1<<n)-1;
    std::vector<double> cost(end+1,1e15);
    std::vector<int> next(end+1,-1);
    cost[end]=0;
    for (int mask=end-1;mask>=0;--mask) {
        int row=std::popcount(unsigned(mask));
        for (int j=0;j<n;++j) if (!(mask&(1<<j))) {
            double c=a[1+n*row+j], v=c+cost[mask|(1<<j)];
            if (c>=0 && v<cost[mask]) { cost[mask]=v; next[mask]=j; }
        }
    }
    if (next[0]<0) return {-1};
    Row out{cost[0]};
    for (int mask=0;mask!=end;mask|=1<<next[mask]) out.push_back(next[mask]);
    return out;
    """, headers="bit")
def lanes(a):
    n=a[0]
    states={0:(0,[])}
    for row in range(n):
        tmp={}
        for mask,(w,path) in states.items():
            for j in range(n):
                c=a[1+row*n+j]
                k=mask | (1<<j)
                if c>=0 and k!=mask:
                    v=w+c,path+[j]
                    tmp[k]=min(v,tmp.get(k,v))
        states=tmp
    if not states:
        return [-1]
    w,path=next(iter(states.values()))
    return [w,*path]


@cpp_project("cp42", 3, "Live links with parallel leases", """
    a=[n,op,u,v,...]. Maintain an undirected multigraph of n vertices initially
    empty. 1 adds one edge, -1 removes one if present. 0 queries connectivity
    and emits [0/1,size of u's component]. Self-loops are valid, isolated vertices
    count, queries must reflect deletions. Vertices are zero-based, n<=64.""",
    [[2,0,1,1]] + [[i+3,1,0,1, 1,1,0, 1,1,i+2, 0,0,i+2, -1,0,1, 0,1,0,
               -1,1,0, -1,1,0, 0,0,1, 1,i,i, 0,i,1, 1,0,i+2, 0,0,0,
              *[v for k in range(i) for v in (1,k,k+1, 0,k+1,0, -1 if k%4==0 else 1,k,k+1)]]
                 for i in range(1,24)],
    [1,1], """
    Row out;
    for (std::size_t j=1;j<a.size();j+=3)
        if (!a[j]) { out.push_back(a[j+1]==a[j+2]); out.push_back(1); }
    return out;
    """, """
    int n=a[0]; std::vector<int> e(n*n);
    Row out;
    for (int j=1;j<int(a.size());j+=3) {
        int op=a[j], u=a[j+1], v=a[j+2];
        if (op) {
            if (op>0 || e[u*n+v]) e[u*n+v]=e[v*n+u]=e[u*n+v]+op;
        } else {
            std::vector<int> q{u}, seen(n); seen[u]=1;
            for (std::size_t k=0;k<q.size();++k) for (int x=0;x<n;++x)
                if (e[q[k]*n+x] && !seen[x]) { q.push_back(x); seen[x]=1; }
            out.push_back(seen[v]); out.push_back(q.size());
        }
    }
    return out;
    """)
def links(a):
    from collections import Counter
    e,out=Counter(),[]
    for op,u,v in zip(a[1::3],a[2::3],a[3::3]):
        key=tuple(sorted((u,v)))
        if op:
            e[key]=max(0,e[key]+op)
        else:
            group={u}
            while True:
                more=group.union(*(set(k) for k,c in e.items() if c and group.intersection(k)))
                if more==group:
                    break
                group=more
            out.extend((int(v in group),len(group)))
    return out


@cpp_project("cp43", 3, "Optimal segmented uplink", """
    a=[maxPacket,header,*bytes]. Bytes are unsigned 0..255. Split into nonempty
    packets of length <= maxPacket. Each costs header plus length times the
    minimum number of bits needed for the maximum byte (zero takes one bit).
    Minimize total bits, then packet count, then lexicographic vector of lengths.
    Return [bits,*lengths]. Positive maxPacket, nonnegative header. Separate the
    width helper from planning.""",
    [[2,3,1]] + [[2+i%6, i%10, *[(j*i)%4 if j%7 else 128 for j in range(i+6)]]
                for i in range(1,24)], [4,1], """
    Row out{a[1]};
    for (int j=2;j<int(a.size());++j) out[0]+=width(int(a[j]));
    out.push_back(a.size()-2);
    return out;
    """, """
    int n=int(a.size())-2;
    std::vector<int> cost(n+1),count(n+1),take(n+1);
    for (int i=n-1;i>=0;--i) {
        cost[i]=1000000000;
        int w=1;
        for (int l=1;l<=a[0] && i+l<=n;++l) {
            w=std::max(w,width(int(a[i+l+1])));
            int v=cost[i+l]+int(a[1])+w*l, c=count[i+l]+1;
            if (v<cost[i] || (v==cost[i] && c<count[i]))
                { cost[i]=v; count[i]=c; take[i]=l; }
        }
    }
    Row out{double(cost[0])};
    for (int i=0;i<n;i+=take[i]) out.push_back(take[i]);
    return out;
    """, headers="algorithm", helper=("inline int width(int x) { return x>1?8:1; }",
      "inline int width(int x) { int w=1; while (x>>=1) ++w; return w; }"))
def segment(a):
    limit,header,*xs=a
    best=[(0,0,[])]
    for j in range(1,len(xs)+1):
        choices=[]
        for i in range(max(j-limit,0),j):
            c,n,parts=best[i]
            w=max(1,max(xs[i:j]).bit_length())
            choices.append((c+header+w*(j-i),n+1,parts+[j-i]))
        best.append(min(choices))
    c,n,parts=best[-1]
    return [c,*parts]


@cpp_project("cp44", 3, "Circular fuel reserve", """
    a=[capacity,fill,cost,...] describes a ring. For each start station output
    the least nonnegative integer initial fuel needed to complete one lap, or
    -1 if impossible. At each station fill up to the cap, then pay the cost.
    Amounts are nonnegative up to 10^9. Up to 128 stations. No unit-by-unit search.""",
    [[4,3,1]] + [[cap, *[z for j in range(2+i%9) for z in
                     ((j*5+i)%7*scale, (j*3+i)%6*scale)]]
            for i in range(1,24) for scale in [10**8 if i>=16 else 1] for cap in [(3+i%5)*scale]],
    [0], """
    Row out;
    for (int j=1;j<int(a.size());j+=2)
        out.push_back(a[j]>=a[j+1]?0:a[j+1]-a[j]);
    return out;
    """, """
    int n=int(a.size()/2); Row out;
    for (int start=0;start<n;++start) {
        double need=0;
        for (int j=n-1;j>=0;--j) {
            int k=1+2*((j+start)%n);
            need+=a[k+1];
            if (need>a[0]) { need=-1; break; }
            need=std::max(0.,need-a[k]);
        }
        out.push_back(need);
    }
    return out;
    """, headers="algorithm")
def fuel(a):
    stations=list(zip(a[1::2],a[2::2]))
    out=[]
    for i in range(len(stations)):
        low,high=-1,a[0]+1
        while high-low>1:
            mid=level=(low+high)//2
            for supply,cost in stations[i:]+stations[:i]:
                level=min(a[0],level+supply)-cost
                if level<0:
                    break
            if level>=0:
                high=mid
            else:
                low=mid
        out.append(high if high<=a[0] else -1)
    return out


@cpp_project("cp45", 3, "Periodic maintenance interlock", """
    Each [start,period] pair (nonnegative start, positive period) describes all
    start+k*period ticks, k>=0. Return [first common tick, repeat period] or [-1]
    when inconsistent. Periods need not be coprime. Starts <=10^12, periods <=10^6,
    LCM <=10^12. Avoid scanning individual ticks.""",
    [[2,3]] + [[i,4, i+2,6, i+8+(840*10**8 if i>=16 else 0), 5+(i%3), i+int(i%4==1), 8]
                 for i in range(1,24)], [2,3], "return {a[0],a[1]};", """
    long long t=0, step=1, first=0;
    for (std::size_t j=0;j<a.size();j+=2) {
        long long s=a[j], p=a[j+1], g=std::gcd(step,p);
        if ((s-t)%g) return {-1};
        if (s>first) first=s;
        while ((t-s)%p) t+=step;
        step*=p/g;
    }
    if (t<first) t+=((first-t+step-1)/step)*step;
    return {double(t),double(step)};
    """, headers="numeric")
def interlock(a):
    from math import gcd,lcm
    t,m=0,1
    for s,p in zip(a[::2],a[1::2]):
        g=gcd(m,p)
        if (s-t)%g:
            return [-1]
        fac=((s-t)//g*pow(m//g,-1,p//g))%(p//g)
        t+=fac*m
        m=lcm(m,p)
    start=max(a[::2])
    return [t+max(0,(start-t+m-1)//m)*m,m]


@cpp_project("cp46", 3, "Snapshot-consistent topological rebuild", """
    a=[n, op,u,v,...]. Start with an empty directed graph. Op 1 tries adding
    u->v. Reject cycles including self-loops atomically. Duplicate edges succeed
    idempotently. Op -1 removes an edge if present. Emit 1 on success, 0 on
    rejection or missing removal. Op 0 emits the entire lexicographically smallest
    topological order instead. Nodes 0..n-1, n<=32.""",
    [[2,0,0,0]] + [[i+2,1,i,0,1,0,i+1,1,i+1,i,0,0,0,1,0,i+1,-1,0,i+1,
              -1,0,i+1,1,i+1,i,1,i,i,0,0,0] for i in range(1,24)], [0,1], """
    Row out;
    for (int j=1;j<int(a.size());j+=3) {
        if (a[j]) out.push_back(1);
        else for (int v=0;v<a[0];++v) out.push_back(v);
    }
    return out;
    """, """
    int n=a[0];
    std::vector<int> e(n*n);
    auto order=[&]() {
        Row result; std::vector<int> deg(n);
        for (int k=0;k<n*n;++k) deg[k%n]+=e[k];
        while (true) {
            int u=0;
            while (u<n && deg[u]!=0) ++u;
            if (u==n) return result;
            result.push_back(u); deg[u]=-1;
            for (int v=0;v<n;++v) deg[v]-=e[u*n+v];
        }
    };
    Row out;
    for (int j=1;j<int(a.size());j+=3) {
        int k=int(a[j+1])*n+int(a[j+2]);
        if (a[j]==0) {
            Row seq=order(); out.insert(out.end(),seq.begin(),seq.end());
        } else if (a[j]<0) { out.push_back(e[k]); e[k]=0; }
        else { e[k]=1; e[k]=int(order().size())==n; out.push_back(e[k]); }
    }
    return out;
    """)
def topology(a):
    import graphlib
    edges,out=set(),[]
    for op,u,v in zip(a[1::3],a[2::3],a[3::3]):
        if not op:
            left=set(range(a[0]))
            while left:
                k=min(left-{y for x,y in edges if x in left})
                left.remove(k)
                out.append(k)
        elif op<0:
            out.append(int((u,v) in edges))
            edges.discard((u,v))
        else:
            edges.add((u,v))
            graph=graphlib.TopologicalSorter()
            for x,y in edges:
                graph.add(y,x)
            try:
                graph.prepare()
                out.append(1)
            except graphlib.CycleError:
                edges.remove((u,v))
                out.append(0)
    return out
