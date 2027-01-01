from controller.collection_tasks import python


from random import Random


def cases():
    for k in range(28):
        rnd = Random(513 + k)
        days = 3 + k % 4 if k < 4 else 5 + k % 6
        rest = 1 if k < 4 else 1 + k % 2
        data = [rest, days if k < 4 else 2 + k % 3]
        for i in range(days):
            mask = rnd.choice([3, 5, 6, 7, 9, 10, 11, 13, 14, 15])
            absent = 0 if k < 4 else rnd.choice([0, 1, 2, 4, 8])
            data.extend([mask, absent, *(rnd.randrange(5) for j in range(4))])
        if k == 1:
            data = [1, 4, 3, 0, 0, 1, 3, 4, 1, 0, 0, 1, 2, 3, 6, 0, 1, 2, 3, 4]
        yield data


def oracle(row):
    gap, limit = row[:2]
    shifts = list(zip(*[iter(row[2:])] * 6))

    def plans(a, total):
        if len(a) == len(shifts):
            yield total, max(a.count(i) for i in range(4)), *a
            return
        mask, away, *cost = shifts[len(a)]
        for i in range(4):
            if (mask & ~away) >> i & 1 and i not in a[-gap:] and a.count(i) < limit:
                yield from plans(a + [i], total + cost[i])

    return list(min(plans([], 0), default=(-1,)))


SPEC = """
solve(row) gets [rest,limit] then up to 16 consecutive shifts, each
[qualified_mask,absent_mask,cost0,cost1,cost2,cost3]. Assign a single
qualified present person (bit i for person i, i=0..3) per shift.
No person may cover more than limit shifts or repeat in the previous
rest shifts (rest=1 or 2). Minimize lexicographically
[total cost, maximum individual count, person for shift 0, person for
shift 1, ...]. Return this entire vector, or [-1] when impossible.
"""
REF = """def solve(row):
    gap,limit=row[:2]
    dp={((),(0,0,0,0)):(0,())}
    for mask,absent,*prices in zip(*[iter(row[2:])]*6):
        nxt={}
        for (recent,load),(cost,path) in dp.items():
            for i,w in enumerate(prices):
                if i in recent or load[i]>=limit or not (mask & ~absent) & (1<<i):continue
                l=list(load)
                l[i]+=1
                key=((recent+(i,))[-gap:],tuple(l))
                value=(cost+w,path+(i,))
                if key not in nxt or value<nxt[key]:nxt[key]=value
        dp=nxt
    return min(([c,max(load),*a] for (_,load),(c,a) in dp.items()),default=[-1])
"""
ALT = """from functools import cache
def solve(row):
    rest,cap,*r=row
    @cache
    def best(i,used,last):
        if i==len(r):return (0,max(used))
        a,b,*c=r[i:i+6]
        opts=[]
        for x in range(4):
            if x in last or used[x]==cap or not (a>>x&1) or b>>x&1:continue
            u=tuple(v+(x==j) for j,v in enumerate(used))
            suffix=best(i+6,u,(x,)+last[:rest-1])
            if suffix:opts.append((c[x]+suffix[0],suffix[1],x,*suffix[2:]))
        return min(opts,default=None)
    return list(best(0,(0,)*4,()) or (-1,))
"""
START = """def solve(row):
    rest,limit=row[:2]
    path=[]
    total=0
    for m,b,*p in zip(*[iter(row[2:])]*6):
        choices=[(v,i) for i,v in enumerate(p) if m&~b&(1<<i) and i not in path[-rest:] and path.count(i)<limit]
        if not choices:return [-1]
        cost,i=min(choices)
        total+=cost
        path.append(i)
    return [total,max(path.count(i) for i in range(4)),*path]
"""


def build():
    return python(
        "PY-056",
        "Minimum-cost crew rotation",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {
            "absence": ("mask & ~absent", "mask"),
            "rest": ("[-gap:]", "[-1:]"),
            "quota": ("load[i]>=limit", "load[i]>limit"),
        },
    )
