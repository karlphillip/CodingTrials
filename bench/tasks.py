"""Public contracts, deliberately small oracles, and reproducible held-out inputs.

A record has a single scoring domain. Language is an independent reporting tag.
Each function is self-contained so a Python reference can run in the same worker.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import math
import random
from dataclasses import dataclass
from typing import Callable

DOMAINS = ("Python", "C++", "Vision", "Graphics")
GENERATED = 16


@dataclass
class Task:
    id: str
    domain: str
    title: str
    oracle: Callable
    cases: list
    expected: list
    cpp: str
    mutant: tuple[str, str]
    floating: bool

    @property
    def lang(self):
        return "cpp" if self.cpp else "py"

    @property
    def spec(self):
        return " ".join(inspect.getdoc(self.oracle).split())

    @property
    def signature(self):
        return self.cpp or f"def {self.oracle.__name__}{inspect.signature(self.oracle)}:"

    def reference(self):
        if self.cpp:
            from .references import CPP
            return CPP[self.id]
        return inspect.getsource(self.oracle)

    def wrong_solution(self):
        before, after = self.mutant
        code = self.reference()
        assert code.count(before) == 1, (self.id, before)
        return code.replace(before, after)

    def prompt(self):
        lang = "C++20" if self.cpp else "Python 3.11"
        protocol = ("Use the signature exactly. Include all needed standard headers. No main()."
                    if self.cpp else "Use the signature given. Return a flat list of numbers.")
        fmt = ("Each value must be finite and within 1e-6 + 1e-6 * abs(expected)."
               if self.floating else "Output integer values exactly.")
        samples = "\n".join(f"{self.oracle.__name__}({', '.join(map(str, args))}) -> {out}"
                            for args, out in zip(self.cases[:2], self.expected[:2]))
        return (f"Write one {lang} function using only the standard library. {protocol} "
                "Return source only. No stdin, stdout, files, tests or external dependencies. "
                "A harness makes multiple independent calls. All array indices are zero-based. "
                "All lists are flat. Array arguments in the examples use list notation. "
                "Matrices and images are row-major. Inputs have valid sizes.\n\n"
                f"{self.signature}\n{self.spec}\n{fmt}\n\nExamples\n{samples}")


def align_samples(times, queries, age):
    """For each query q return the last index i with times[i] <= q and q-times[i] <= age,
    or -1. Times are nondecreasing, possibly empty or repeated. Queries may be out of order.
    Times, queries and nonnegative age are integer milliseconds."""
    import bisect
    ans = []
    for q in queries:
        i = bisect.bisect_right(times, q)-1
        ans.append(i if i >= 0 and q-times[i] <= age else -1)
    return ans


def decode_frames(stream):
    """Parse bytes (0..255). An unescaped 126 starts a frame, discarding any incomplete
    frame. Ignore bytes outside a frame. Inside a frame 125 escapes the next raw byte,
    decoding it by XOR with 32, even when it is 125 or 126. First decoded byte is payload
    length, then that many decoded bytes. Emit length followed by payload into a single
    flat list, then wait for a new frame. Zero length is legal. Drop partial frames at EOF."""
    answer, data, esc = [], None, False
    for b in stream:
        if esc:
            b ^= 32
            esc = False
        elif b == 126:
            data = []
            continue
        elif data is None:
            continue
        elif b == 125:
            esc = True
            continue
        data.append(b)
        if len(data) == data[0] + 1:
            answer.extend(data)
            data = None
    return answer


def build_order(n, edges):
    """Modules are 0..n-1. Consecutive pairs u,v in edges require u before v.
    Return the lexicographically smallest valid ordering of all modules, or [-1]
    if impossible. Duplicate edges, self loops and disconnected modules are possible.
    0 <= n <= 100."""
    import heapq
    incoming = [0]*n
    graph = [[] for _ in range(n)]
    for a,b in zip(edges[::2],edges[1::2]):
        incoming[b] += 1
        graph[a].append(b)
    todo = [i for i in range(n) if not incoming[i]]
    heapq.heapify(todo)
    answer = []
    while todo:
        a = heapq.heappop(todo)
        answer.append(a)
        for b in graph[a]:
            incoming[b] -= 1
            if not incoming[b]:
                heapq.heappush(todo,b)
    return answer if len(answer)==n else [-1]


def rolling_median(times, values, width):
    """For each arriving sample i return twice the median of values[j] where
    j <= i and times[i]-width < times[j] <= times[i]. Times are nondecreasing
    with possible ties. Even count uses the mean of the middle two. All inputs
    are integers, width > 0, at most 500 samples."""
    result = []
    for i,t in enumerate(times):
        v = sorted(x for s,x in zip(times[:i+1],values[:i+1]) if t-width < s)
        result.append(v[(len(v)-1)//2]+v[len(v)//2])
    return result


def coverage(spans, k):
    """Consecutive integer pairs are unsorted half-open intervals [a,b), a<=b.
    Return the maximal disjoint half-open intervals covered by at least k input
    intervals (positive k, duplicates count). Merge touching results. Flatten
    start,end pairs in ascending order. Endpoints in [-10^9,10^9]."""
    from collections import Counter
    delta = Counter()
    for a,b in zip(spans[::2],spans[1::2]):
        delta[a] += 1
        delta[b] -= 1
    result, count = [], 0
    for x in sorted(delta):
        prev, count = count, count + delta[x]
        if (prev >= k) != (count >= k):
            result.append(x)
    return result


def headings(times, degrees, queries):
    """Times are strictly increasing integers, one per heading in [0,360).
    For each query time linearly interpolate degrees on the shortest circular
    arc, choosing increasing degrees for an exact 180 degree tie. Normalize to
    [0,360). Outside the range clamp to the nearest endpoint. At least one sample."""
    import bisect
    result = []
    for q in queries:
        i = bisect.bisect_right(times,q)-1
        if i < 0 or i == len(times)-1:
            result.append(degrees[max(i,0)])
            continue
        d = (degrees[i+1]-degrees[i]) % 360
        if d > 180:
            d -= 360
        result.append((degrees[i] + d*(q-times[i])/(times[i+1]-times[i])) % 360)
    return result


def unwrap(ticks):
    """Unwrap 16-bit readings (0..65535) into signed cumulative values. The first
    unwrapped value equals the first reading. Each later increment is the unique
    signed difference modulo 65536 in [-32768,32767]. Empty input gives empty output.
    At most 1000 readings."""
    out = ticks[:1]
    for a,b in zip(ticks,ticks[1:]):
        out.append(out[-1]+(b-a+32768)%65536-32768)
    return out


def ring(capacity, ops):
    """Simulate an initially empty FIFO with capacity 0..100. Each nonnegative
    integer pushes a value, evicting the oldest when full. Capacity zero discards
    every push. -1 pops and emits the oldest or -1 when empty. -2 emits the
    current size without mutation. Return all emissions in order."""
    from collections import deque
    q = deque(maxlen=capacity)
    out = []
    for x in ops:
        if x == -2:
            out.append(len(q))
        elif x == -1:
            out.append(q.popleft() if q else -1)
        else:
            q.append(x)
    return out


def sums16(w,h,stride,buf):
    """Return one sum per row of unsigned 16-bit little-endian pixels. buf contains
    bytes as integers. Each of h rows occupies stride bytes. Its first 2*w bytes
    are pixels, the rest padding. Stride can be odd. 0<=w,h<=100 and stride>=2*w."""
    return [sum(int.from_bytes(bytes(buf[i:i+2]),'little') for i in range(y*stride,y*stride+2*w,2))
            for y in range(h)]


def cache_misses(capacity, keys):
    """Simulate an initially empty fully associative LRU cache. Return the indices
    in keys of misses. Both hits and insertions make a key most recently used.
    Evict least recent on overflow. Keys are signed integers, capacity 0..100.
    At most 1000 accesses."""
    from collections import OrderedDict
    q = OrderedDict()
    out = []
    for i,k in enumerate(keys):
        if k not in q:
            out.append(i)
        q[k] = True
        q.move_to_end(k)
        if len(q)>capacity:
            q.popitem(last=False)
    return out


def schedule(jobs):
    """A single nonpreemptive worker starts at t=0. Jobs are consecutive triples
    (release, duration, priority) in input order. Whenever idle choose among all
    released unfinished jobs the lowest priority number, then earliest release,
    then lowest job index. Jump to the next release if none available. Return
    completion times in original order. Fields are integers in [0,1000], including
    possible zero duration. At most 100 jobs."""
    remain = set(range(len(jobs)//3))
    out, now = [0]*len(remain), 0
    while remain:
        now = max(now, min(jobs[3*i] for i in remain))
        k = min((i for i in remain if jobs[3*i]<=now), key=lambda i:(jobs[3*i+2],jobs[3*i],i))
        now += jobs[3*k+1]
        out[k] = now
        remain.remove(k)
    return out


def peak_index(values, width):
    """Return the index in the original array of the largest sample in each
    full sliding window of width consecutive elements, ordered by start.
    Ties use the most recent index. Width is positive and may exceed the
    number of signed samples (at most 1000)."""
    return [max(range(i,i+width),key=lambda j:(values[j],j))
            for i in range(len(values)-width+1)]


def warp(w,h,image,m):
    """Resample the grayscale image onto a w by h canvas. Output pixel (x,y) has
    integer center. m=[a,b,c,d,e,f] maps that center to source (a*x+b*y+c,d*x+e*y+f).
    Use bilinear interpolation on the integer lattice with zero for each neighbor outside
    the image. No rounding or clamping. Return the flat floating image. Positive sizes."""
    from math import floor
    out = []
    for y in range(h):
        for x in range(w):
            u,v = m[0]*x+m[1]*y+m[2],m[3]*x+m[4]*y+m[5]
            total = 0.0
            for j in (floor(v),floor(v)+1):
                for i in (floor(u),floor(u)+1):
                    if 0<=i<w and 0<=j<h:
                        total += image[j*w+i]*(1-abs(u-i))*(1-abs(v-j))
            out.append(total)
    return out


def regions(w,h,mask):
    """Find all 8-connected foreground components in the binary mask (1 is foreground).
    Emit [xmin,ymin,xmax,ymax,area] per component, flattened, in order of its first
    foreground pixel in row-major scan. Maxima are inclusive. Width and height positive."""
    remaining = {i for i,v in enumerate(mask) if v}
    out = []
    while remaining:
        start = min(remaining)
        remaining.remove(start)
        q = [start]
        for i in q:
            x,y = i%w,i//w
            for a in range(max(0,x-1),min(w,x+2)):
                for b in range(max(0,y-1),min(h,y+2)):
                    j = b*w+a
                    if j in remaining:
                        remaining.remove(j)
                        q.append(j)
        xs = [i%w for i in q]
        out.extend([min(xs),min(q)//w,max(xs),max(q)//w,len(q)])
    return out


def suppress(boxes, threshold):
    """Each detection is six consecutive integers [class,score,x0,y0,x1,y1].
    Boxes are nonempty and half-open. Process by descending score then ascending
    input index. Keep a detection unless its intersection over union with any
    previously kept detection of the same class strictly exceeds threshold
    (a float in [0,1]). Return kept indices in processing order."""
    b = [boxes[i:i+6] for i in range(0,len(boxes),6)]
    def area(t):
        return (t[4]-t[2])*(t[5]-t[3])
    def reject(s,t):
        i = max(0,min(s[4],t[4])-max(s[2],t[2])) * max(0,min(s[5],t[5])-max(s[3],t[3]))
        return s[0]==t[0] and i/(area(s)+area(t)-i) > threshold
    kept = []
    for i in sorted(range(len(b)),key=lambda i:(-b[i][1],i)):
        if not any(reject(b[i],b[j]) for j in kept):
            kept.append(i)
    return kept


def project(points, camera):
    """For each camera-space XYZ triple with Z>0, let x=X/Z, y=Y/Z,
    r2=x*x+y*y, f=1+k1*r2+k2*r2*r2. Apply radial and tangential lens distortion
    xd=x*f+2*p1*x*y+p2*(r2+2*x*x), yd=y*f+p1*(r2+2*y*y)+2*p2*x*y.
    camera=[fx,fy,cx,cy,k1,k2,p1,p2]. Emit [fx*xd+cx, fy*yd+cy] per point.
    For Z<=0 emit [-1,-1]. Return flattened pairs in input order without clipping."""
    fx,fy,cx,cy,k1,k2,p1,p2 = camera
    out = []
    for X,Y,Z in zip(points[::3],points[1::3],points[2::3]):
        if Z<=0:
            out.extend([-1,-1])
            continue
        x,y = X/Z,Y/Z
        q = x*x+y*y
        s = 1+q*(k1+k2*q)+2*(p1*y+p2*x)
        out.extend([cx+fx*(x*s+p2*q), cy+fy*(y*s+p1*q)])
    return out


def sobel(w,h,image):
    """Compute Sobel x and y derivatives of a grayscale byte image using correlation.
    X kernel rows [-1,0,1],[-2,0,2],[-1,0,1]. Y is its transpose. Reflect borders
    without repeating the edge pixel (-1 maps to 1, size maps to size-2). A singleton
    dimension always maps to zero. Emit interleaved signed gx,gy per pixel, unscaled.
    Positive sizes."""
    def sample(x,y):
        def bound(z,n):
            return 0 if n==1 else min(abs(z),2*n-2-z)
        return image[bound(y,h)*w+bound(x,w)]
    out = []
    for y in range(h):
        for x in range(w):
            out.extend([sum((2-abs(d))*(sample(x+1,y+d)-sample(x-1,y+d)) for d in [-1,0,1]),
                        sum((2-abs(d))*(sample(x+d,y+1)-sample(x+d,y-1)) for d in [-1,0,1])])
    return out


def stereo(w,h,left,right,limit):
    """Compute integer disparity of two rectified grayscale byte images. For each
    left pixel (x,y), minimize 3x3 sum of absolute differences with right pixel
    (x-d,y), 0<=d<=limit. Both windows must lie completely inside the images.
    Break ties by choosing smaller d. Emit -1 if no legal match. Return w*h
    disparities, positive sizes, 0<=limit<=16."""
    out = []
    for y in range(h):
        for x in range(w):
            if not (0<x<w-1 and 0<y<h-1):
                out.append(-1)
                continue
            indices = [w*j+i for j in range(y-1,y+2) for i in range(x-1,x+2)]
            out.append(min(range(min(limit,x-1)+1),
                           key=lambda d:sum(abs(left[i]-right[i-d]) for i in indices)))
    return out


def normals(matrix, vectors):
    """Transform nonzero normal triples by the inverse transpose of a nonsingular
    3x3 linear transform using column vectors. Normalize each result to unit length.
    Preserve the sign implied by the inverse transpose, including for mirrored
    transforms. Return flattened xyz triples. No translation or projection."""
    import math
    def cross(a,b):
        x,y,z = a
        u,v,w = b
        return [y*w-z*v,z*u-x*w,x*v-y*u]
    a,b,c = matrix[:3],matrix[3:6],matrix[6:]
    rows = [cross(b,c),cross(c,a),cross(a,b)]
    sign = 1 if sum(x*y for x,y in zip(a,rows[0])) > 0 else -1
    result = []
    for i in range(0,len(vectors),3):
        q = [sum(x*y for x,y in zip(row,vectors[i:i+3])) for row in rows]
        length = math.hypot(*q)
        result.extend(sign*x/length for x in q)
    return result


def near_clip(triangle, near):
    """Clip an ordered triangle of [x,y,z,u] vertices to z>=near in camera space.
    Traverse the directed edges (2,0),(0,1),(1,2). Emit a linearly interpolated
    intersection only when the endpoints are strictly on opposite sides, then
    emit the end vertex if inside or on-plane. Interpolate all four components.
    Return the flattened sequence, even if it has fewer than three vertices."""
    vertices = [triangle[i:i+4] for i in range(0,12,4)]
    out = []
    for a,b in zip(vertices[-1:]+vertices,vertices):
        if (a[2]-near)*(b[2]-near) < 0:
            t = (near-a[2])/(b[2]-a[2])
            out.extend(x+t*(y-x) for x,y in zip(a,b))
        if b[2]>=near:
            out.extend(b)
    return out


def composite(layers, background):
    """One pixel receives layers of five consecutive numbers [depth,r,g,b,alpha].
    Colors are straight (unassociated), linear, in [0,1]. Smaller depth is closer.
    At equal depth the earlier input layer is closer. Composite using source-over
    onto opaque linear RGB background. Return only the resulting RGB triple."""
    out = list(background)
    starts = sorted(range(0,len(layers),5),key=lambda i:layers[i])
    for i in reversed(starts):
        _,r,g,b,a = layers[i:i+5]
        out = [c*a+(1-a)*d for c,d in zip([r,g,b],out)]
    return out


def ray_box(box, rays):
    """Closed axis-aligned box [xmin,ymin,zmin,xmax,ymax,zmax]. Each ray is
    [ox,oy,oz,dx,dy,dz] with nonzero direction (components may be zero).
    Return flattened [t_enter,t_exit] pairs for origin+t*direction restricted
    to t>=0. A tangent counts. Miss is [-1,-1]. Do not normalize directions."""
    result = []
    for i in range(0,len(rays),6):
        lo,hi = 0.0,float('inf')
        for k in range(3):
            o,d = rays[i+k],rays[i+3+k]
            if d==0:
                if not box[k]<=o<=box[k+3]:
                    hi = -1
            else:
                a,b = sorted([(box[k]-o)/d,(box[k+3]-o)/d])
                lo,hi = max(a,lo),min(b,hi)
        result.extend([lo,hi] if hi>=lo else [-1,-1])
    return result


def perspective(vertices, weights):
    """Three vertices are given as consecutive [clip_w,u,v] triples with clip_w>0.
    For each triple of screen barycentric weights in vertex order, return perspective-
    correct u,v. Each vertex attribute is weighted by its screen weight divided
    by its clip_w, then normalized by the sum of those adjusted weights. Weights
    are nonnegative and sum to one. Return flattened pairs."""
    result = []
    for i in range(0,len(weights),3):
        q = [weights[i+j]/vertices[3*j] for j in range(3)]
        result.extend(sum(a*b for a,b in zip(q,vertices[k::3]))/sum(q) for k in (1,2))
    return result


def zbuffer(w,h,triangles):
    """Render a w*h ID buffer. Every 9 integers form three screen-space xyz vertices
    of a triangle. Pixel (x,y) samples (x+0.5,y+0.5), y down. Include all edges,
    either winding. Skip zero screen area. Interpolate z affinely in screen space.
    Smaller depth wins, then lower triangle index on exact ties. Return one input
    triangle index per pixel, -1 for background. Positive sizes <=32. Coordinates
    and depths in [-50,50]. Offscreen geometry is allowed."""
    from fractions import Fraction
    best = [None]*(w*h)
    for k in range(0,len(triangles),9):
        x0,y0,z0,x1,y1,z1,x2,y2,z2 = triangles[k:k+9]
        det = (x1-x0)*(y2-y0)-(x2-x0)*(y1-y0)
        if not det:
            continue
        for p in range(w*h):
            dx,dy = 2*(p%w-x0)+1,2*(p//w-y0)+1
            a = Fraction(dx*(y2-y0)-dy*(x2-x0),2*det)
            b = Fraction(dy*(x1-x0)-dx*(y1-y0),2*det)
            if a>=0 and b>=0 and a+b<=1:
                key = (z0+a*(z1-z0)+b*(z2-z0), k//9)
                if best[p] is None or key<best[p]:
                    best[p] = key
    return [v[1] if v else -1 for v in best]


def suite(seed=20261221):
    tasks = []
    r = random.Random()
    ri = r.randint
    def ints(n, low, high):
        return [ri(low,high) for _ in range(n)]
    def flat(rows):
        return [x for row in rows for x in row]
    def add(key, title, fn, fixed, gen, mutation, *, cpp="", fp=False):
        r.seed(f"engineering.1|{seed}|{key}")
        domain = dict(py="Python",cp="C++",cv="Vision",cg="Graphics")[key[:2]]
        signature = ""
        if cpp:
            typ = {"v":"std::vector<int>", "d":"std::vector<double>", "i":"int"}
            names = list(inspect.signature(fn).parameters)
            assert len(cpp)==len(names)
            args = ", ".join(typ[t]+" "+n for t,n in zip(cpp,names))
            signature = typ["d" if fp else "v"]+" "+fn.__name__+"("+args+")"
        assert len(fixed)==4
        cases = fixed + [gen() for _ in range(GENERATED)]
        expected = [fn(*args) for args in cases]
        tasks.append(Task(key,domain,title,fn,cases,expected,signature,mutation,fp))

    add("py01","As-of telemetry join",align_samples,[
        ([2,5,5,9],[0,2,5,8,7],2), ([],[5],4),
        ([0,0,2],[0,2,1],0), ([3,5,9],[3,4,9,10,11],1)],
        lambda:(sorted(ints(30,0,50)),ints(20,-3,55),ri(0,8)),
        ("bisect_right","bisect_left"))
    def frame_case():
        data = []
        for _ in range(7):
            payload = r.choices([125,94,0,126,255,1,7],k=ri(0,5))
            data += ints(ri(0,3),0,100) + [126,len(payload)]
            for x in payload:
                data += [125,x^32] if x in (125,126) or ri(0,4)==0 else [x]
        return (data[:len(data)-ri(0,4)],)
    add("py02","Escaped stream framing",decode_frames,[
        ([9,126,2,10,11,126,0],), ([126,1,125,94,126,2,7],),
        ([126,3,8,126,1,125,126,126,0,125,126,1,1],), ([125,126,2,125,125,125,93,126,1,125],)],
        frame_case,("b ^= 32","b ^= 0"))
    def graph_case():
        n = ri(2,32)
        order = r.sample(range(n),n)
        e = [r.sample(range(n),2) for _ in range(n)]
        if ri(0,2):
            e = [sorted(pair) for pair in e]
        return n,[order[x] for x in flat(e+e[:3])]
    add("py03","Deterministic build order",build_order,[
        (4,[1,0,1,2]), (3,[0,1,1,0]), (5,[2,0,2,0,4,1]), (2,[1,1])],
        graph_case,("return answer if len(answer)==n else [-1]","return answer"))
    add("py04","Time-window median",rolling_median,[
        ([0,1,2,4],[1,8,3,2],2), ([],[],3),
        ([1,1,1,2],[1,1,-1,7],1), ([0,2,4,6],[-8,-10,0,1],4)],
        lambda:(sorted(ints(40,0,50)),ints(40,-20,20),ri(1,12)),
        ("t-width < s","t-width <= s"))
    add("py05","Interval coverage",coverage,[
        ([0,3,2,7,5,9],2), ([2,5,0,2],1),
        ([-10**9,10**9,2,2,1,3,1,3],3), ([10,11,11,13,12,16,13,15],2)],
        lambda:(flat(sorted(ints(2,-15,25)) for _ in range(14)),ri(1,7)),
        ("prev >= k","prev > k"))
    def heading_case():
        t = sorted(r.sample(range(100),ri(2,10)))
        return t,ints(len(t),0,359),ints(12,-10,110)
    add("py06","Circular interpolation",headings,[
        ([0,10],[350,10],[-1,5,10,20]), ([0,2],[200,20],[1]),
        ([4],[0],[0,1,4,9]), ([1,3,5],[1,359,179],[4,2,1])],
        heading_case,("if d > 180","if d >= 180"),fp=True)

    add("cp01","Counter unwrapping",unwrap,[
        ([65534,1,0,65535],), ([],), ([0,32768,0,32767,65535],), ([10,65535,0,65534],)],
        lambda:(ints(40,0,65535),),("delta >= 32768","delta > 32768"),cpp="v")
    add("cp02","Bounded FIFO",ring,[
        (2,[1,2,3,-2,-1,-1,-1]), (0,[3,-2,-1]), (1,[-1,1,2,-1,-2]), (3,[1,1,2,3,-1,-2,-1])],
        lambda:(ri(0,7),r.choices([-1,-1,-2,0,3,8,10],k=64)),
        ("q.pop_front(); // evict","q.pop_back(); // evict"),cpp="iv")
    def stride_case():
        w,h = ri(1,13),ri(1,10)
        stride = 2*w+ri(0,8)
        return w,h,stride,ints(stride*h,0,255)
    add("cp03","Padded 16-bit scanlines",sums16,[
        (1,2,3,[1,2,0,255,1,9]), (0,2,1,[3,2]),
        (2,2,5,[255,255,255,255,4,0,1,0,0,8]), (1,0,2,[])],
        stride_case,("y*stride","y*2*w"),cpp="iiiv")
    add("cp04","LRU cache trace",cache_misses,[
        (2,[1,2,1,3,1]), (0,[1,1]), (2,[-1,-1,2,-1,3,2]), (1,[])],
        lambda:(ri(0,6),ints(42,-3,4)),("else q.erase(it);","else continue;"),cpp="iv")
    add("cp05","Nonpreemptive scheduler",schedule,[
        ([1,3,5,2,4,1,1,1,0],), ([],),
        ([9,0,0,1,10,2,2,3,0,9,1,0],), ([0,4,0,3,1,2,2,1,2,2,5,2],)],
        lambda:(flat([ri(0,60),ri(0,8),ri(0,4)] for _ in range(20)),),
        ("jobs[3*i+2],jobs[3*i],i","jobs[3*i],jobs[3*i+2],i"),cpp="v")
    add("cp06","Sliding peak index",peak_index,[
        ([1,3,3,0,1],3), ([1],2), ([-1,-1,-2,-1,-1],2), ([],1)],
        lambda:(ints(65,-5,5),ri(1,18)),("<= values[i]","< values[i]"),cpp="vi")

    def image(n=1, binary=False):
        w,h = ri(1,11),ri(1,10)
        return w,h,ints(w*h*n,0,1 if binary else 255)
    def warp_case():
        w,h,a = image()
        return w,h,a,[r.uniform(.5,1.3),r.uniform(-.3,.3),r.uniform(-2,2),
                      r.uniform(-.3,.3),r.uniform(.5,1.3),r.uniform(-2,2)]
    add("cv01","Inverse bilinear warp",warp,[
        (2,1,[10,20],[1,0,.5,0,1,0]), (1,1,[40],[1,0,-.5,0,1,.5]),
        (2,2,[1,2,3,4],[0,1,0,-1,0,1]), (2,2,[1,2,3,4],[1,0,-.3,0,1,-.4])],
        warp_case,("0<=i<w and 0<=j<h","0<i<w and 0<=j<h"),fp=True)
    add("cv02","Connected components",regions,[
        (2,2,[1,0,0,1]), (4,1,[1,0,1,1]),
        (3,3,[1,0,1,0,1,0,0,1,1]), (1,2,[0,0])],
        lambda:image(binary=True),("if j in remaining:","if j in remaining and (x==a or y==b):"))
    def box_case():
        def box():
            x,y = ri(-3,4),ri(-3,4)
            return [ri(0,2),ri(1,5),x,y,x+ri(1,8),y+ri(1,8)]
        return flat(box() for _ in range(20)),r.choice([0,.125,.25,.5,.75,1])
    add("cv03","Class-aware suppression",suppress,[
        ([1,8,0,0,2,2,1,9,0,0,2,2,2,8,0,0,2,2],.4), ([],.5),
        ([0,1,0,0,2,2,0,1,0,0,2,1],.5), ([0,3,-1,0,1,1,0,2,1,0,2,1],0)],
        box_case,("> threshold",">= threshold"))
    def lens_case():
        return (flat([ri(-5,5),ri(-5,5),ri(-1,15)] for _ in range(16)),
                [700,680,320,240]+[r.uniform(-.1,.1) for _ in range(4)])
    add("cv04","Distorted pinhole projection",project,[
        ([2,1,2,0,0,-1],[10,20,1,2,0,0,0,0]), ([1,0,1],[1,1,0,0,.1,0,0,0]),
        ([0,1,0,1,2,2],[5,4,0,0,0,0,.02,-.04]), ([],[1,2,3,4,5,6,7,8])],
        lens_case,("2*c[6]*x*y","0*c[6]*x*y"),cpp="dd",fp=True)
    add("cv05","Signed Sobel gradient",sobel,[
        (3,1,[5,8,9]), (1,1,[100]), (1,3,[100,50,5]), (3,2,[8,1,9,1,20,3])],
        image,("if (a<0) return 1;","if (a<0) return 0;"),cpp="iiv")
    def stereo_case():
        w,h = ri(4,14),ri(3,10)
        a = ints(w*h,0,100)
        shift = ri(1,3)
        return w,h,a,a[shift:]+ints(shift,0,100),ri(0,6)
    add("cv06","Rectified stereo matching",stereo,[
        (3,3,[0]*9,[0]*9,4), (2,1,[1,2],[2,1],2),
        (5,3,[0]*15,[0]*15,4), (5,3,[0,1,2,3,4]*3,[1,2,3,4,5]*3,3)],
        stereo_case,("cost < best","cost <= best"),cpp="iivvi")

    def normal_case():
        def scale():
            return r.choice([-4,-2,-1,.5,1,2,4])
        return ([scale(),ri(-2,2),0,0,scale(),ri(-2,2),0,0,scale()],
                flat([ri(-5,5),ri(-5,5),scale()] for _ in range(9)))
    add("cg01","Normal transform",normals,[
        ([2,0,0,0,1,0,0,0,1],[2,0,0,0,3,4]), ([-1,0,0,0,1,0,0,0,1],[1,0,0]),
        ([2,1,0,0,1,2,0,0,-1],[1,1,1]), ([1,0,0,0,1,0,0,0,1],[])],
        normal_case,("sign*x/length","x/length"),fp=True)
    add("cg02","Near-plane clipping",near_clip,[
        ([0,0,0,0,2,0,2,1,0,2,2,1],1), ([0,0,1,0,1,0,1,0,0,1,1,1],2),
        ([0,1,0,1,2,2,1,2,4,3,0,3],1), ([0,1,1,1,2,2,1,2,4,3,4,3],1)],
        lambda:(ints(12,-5,9),ri(1,4)),("if b[2]>=near","if b[2]>near"),fp=True)
    def rgb():
        return [r.random() for _ in range(3)]
    add("cg03","Depth-sorted alpha",composite,[
        ([1,1,0,0,.5,2,0,0,1,.5],[0,0,0]), ([],[.5,.4,.3]),
        ([2,1,0,0,1,2,0,1,0,1],[0,0,1]), ([0,0,1,0,0,2,1,0,1,.5],[0,1,0])],
        lambda:(flat([ri(0,4),*rgb(),r.random()] for _ in range(8)),rgb()),
        ("in reversed(starts)","in starts"),fp=True)
    box = [-1,-1,-1,1,1,1]
    add("cg04","Ray and box intervals",ray_box,[
        (box,[-2,0,0,2,0,0,0,0,0,1,1,0]), (box,[2,0,0,0,1,0]),
        (box,[2,0,0,-1,1,0,2,0,0,1,0,0]), (box,[-1,-1,0,0,0,-2])],
        lambda:(ints(3,-5,-1)+ints(3,1,5),flat(ints(3,-7,7)+[ri(-2,2),ri(-2,2),r.choice([-1,1])] for _ in range(20))),
        ("lo<=hi","lo<hi"),cpp="dd",fp=True)
    def persp_case():
        def weights():
            a,b,c = ints(3,1,9)
            return [i/(a+b+c) for i in [a,b,c]]
        return (flat([r.uniform(.1,10),r.random(),r.random()] for _ in range(3)),
                flat(weights() for _ in range(9)))
    add("cg05","Perspective-correct UVs",perspective,[
        ([1,0,0,2,1,0,1,0,1],[.5,.5,0]), ([1,0,0,1,1,0,1,0,1],[.25,.25,.5]),
        ([.1,1,2,8,-2,3,5,2,2],[0,0,1,0,1,0]), ([1,2,3,4,5,6,7,8,9],[])],
        persp_case,("/vertices[3*j]","/1.0"),cpp="dd",fp=True)
    tri = [0,0,2,2,0,2,0,2,2]
    add("cg06","Triangle ID rasterizer",zbuffer,[
        (2,2,tri), (1,2,[]), (3,2,tri+tri+[0]*9), (3,2,tri+[0,2,1,2,0,3,0,0,0])],
        lambda:(ri(3,10),ri(3,10),ints(9*ri(2,7),-3,13)),
        ("depth < best[p]","depth <= best[p]"),cpp="iiv")
    return tasks


def fingerprint(obj):
    s = json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",",":"))
    return hashlib.sha256(s.encode()).hexdigest()
