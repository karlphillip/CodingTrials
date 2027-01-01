from controller.collection_tasks import python


from itertools import combinations


def cases():
    for k in range(28):
        t = 7 + k
        rows = [(0, 1, t), (1, 3, t + 1)]
        if k % 4:
            rows.extend([(0, 2, t + 3), (1, 4, t + 2), (0, 5, t + 7), (1, 6, t + 9)])
        if k == 2:
            rows.append((1, 11, t))
        if k >= 4 and k % 7:
            rows.extend(
                [
                    (0, 1 if k % 3 else 12, t + 2),
                    (1, 7, t),
                    (2, 0, t + k % 4),
                    (0, 8, t + k % 4 - int(k % 4 == 2)),
                    (1, 9, t + 7),
                    (0, 10, t + 5),
                ]
            )
        yield [1 + k % 3, *[n for row in rows for n in row]]


def oracle(row):
    pools = [{}, {}]
    pairs = set()
    seen = set()
    mark = -1
    ans = []
    for op, i, x in zip(*[iter(row[1:])] * 3):
        if op == 2:
            mark = x
            for u, v in pairs:
                if min(pools[0][u], pools[1][v]) <= mark:
                    del pools[0][u], pools[1][v]
            pools = [{k: v for k, v in d.items() if v > mark} for d in pools]
        elif i not in seen and x > mark:
            seen.add(i)
            pools[op][i] = x
        a, b = [sorted(d, key=lambda i: (d[i], i)) for d in pools]

        def options():
            for n in range(min(len(a), len(b)) + 1):
                for left in combinations(a, n):
                    for right in combinations(b, n):
                        z = tuple(zip(left, right))
                        delta = [abs(pools[0][l] - pools[1][r]) for l, r in z]
                        if all(d <= row[0] for d in delta):
                            yield -n, sum(delta), z

        now = set(min(options())[2])
        for sign, diff in [(-1, pairs - now), (1, now - pairs)]:
            for u, v in sorted(diff):
                ans.extend([sign, u, v])
        pairs = now
        ans.extend([0, len(a), len(b)])
    return ans


SPEC = """
solve(row) gets tolerance then triples [side,id,time] with nonnegative
times. Side 0/1 inserts a left/right event. Ignore any previously
accepted ID globally and any arrival at or below the watermark (initial
-1). Side 2 advances the watermark to time. Evict every event at or
below it AND each such event's current mate.
After each triple recompute a noncrossing one-to-one pairing of retained
events ordered on each side by (time,id), absolute time difference <=
tolerance. Maximize count, minimize total absolute difference, then
minimize the list of (left ID,right ID) pairs in left event order
lexicographically. Emit changes from the previous pairing as [-1,L,R]
for removals (including evictions), then [1,L,R] for additions, sorted
by ID pair within each group. End each step with [0,left size,right
size] counting all retained events. Return the concatenation.
"""
REF = """from functools import cache
def solve(row):
    pools=[[],[]]
    used=set()
    prev=set()
    mark=-1
    out=[]
    for op,i,x in zip(*[iter(row[1:])]*3):
        if op==2:
            mark=x
            gone={j for d in pools for t,j in d if t<=mark}
            for a,b in prev:
                if a in gone or b in gone:gone.update((a,b))
            pools=[[(t,j) for t,j in d if j not in gone] for d in pools]
        elif x>mark and i not in used:
            pools[op].append((x,i))
            pools[op].sort()
            used.add(i)
        l,r=pools
        @cache
        def match(a,b):
            if a==len(l) or b==len(r):return 0,0,()
            best=min(match(a+1,b),match(a,b+1))
            delta=abs(l[a][0]-r[b][0])
            if delta<=row[0]:
                n,c,tr=match(a+1,b+1)
                best=min(best,(n-1,c+delta,((l[a][1],r[b][1]),)+tr))
            return best
        now=set(match(0,0)[2])
        for s,g in ((-1,prev-now),(1,now-prev)):
            for pair in sorted(g):out.extend([s,*pair])
        out.extend([0,len(l),len(r)])
        prev=now
    return out
"""
ALT = """def solve(row):
    events={}
    seen=set()
    watermark=-1
    old=set()
    ans=[]
    for side,k,t in zip(*[iter(row[1:])]*3):
        if side==2:
            watermark=t
            for a,b in old:
                if min(events[a][0],events[b][0])<=t:
                    del events[a],events[b]
            events={i:v for i,v in events.items() if v[0]>t}
        elif t>watermark and k not in seen:
            events[k]=(t,side)
            seen.add(k)
        l,r=[sorted((u,i) for i,(u,s) in events.items() if s==j) for j in (0,1)]
        dp=[(0,0,[])]*(1+len(r))
        for x,i in l:
            nxt=[dp[0]]
            for j,(y,h) in enumerate(r):
                options=[nxt[-1],dp[j+1]]
                if abs(x-y)<=row[0]:
                    n,w,p=dp[j]
                    options.append((n-1,w+abs(x-y),p+[(i,h)]))
                nxt.append(min(options))
            dp=nxt
        new=set(dp[-1][2])
        for a,b in sorted(old-new):ans.extend([-1,a,b])
        for a,b in sorted(new-old):ans.extend([1,a,b])
        ans.extend([0,len(l),len(r)])
        old=new
    return ans
"""
START = """def solve(row):
    a=b=0;left=None
    out=[]
    for side,i,t in zip(*[iter(row[1:])]*3):
        a+=side==0
        b+=side==1
        if side==0:left=(i,t)
        if side==1 and left and abs(left[1]-t)<=row[0]:out.extend([1,left[0],i]);left=None
        out.extend([0,a,b])
    return out
"""


def build():
    return python(
        "PY-057",
        "Event-time join with corrections",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {
            "late": ("x>mark", "x>=mark"),
            "dedup": (" and i not in used", ""),
            "mate": ("gone.update((a,b))", "pass"),
        },
    )
