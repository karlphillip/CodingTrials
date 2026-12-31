from controller.collection_tasks import python


from random import Random


def cases():
    for k in range(28):
        rnd = Random(76 + k)
        rows = [[0, 0, 1, k + 3, 1, 1]]
        for j in range(1, 1 + k % 7):
            rows.append(
                [
                    j if k < 4 else rnd.randrange(j + 1),
                    rnd.randrange(5),
                    rnd.randrange(5, 9),
                    rnd.randrange(0, 7) if k < 4 else rnd.randrange(-30, 20),
                    1 if k < 4 else (10**9 if k % 3 == 0 and j == 1 else 1 + j % 4),
                    1 + j % 3,
                ]
            )
        yield [n for a in rows for n in a]


def oracle(row):
    hist = [[None] * 9]
    out = []
    for parent, l, h, x, w, q in zip(*[iter(row)] * 6):
        a = hist[parent].copy()
        a[l:h] = [(x, w)] * (h - l)
        hist.append(a)
        values = sorted(item for item in a if item)
        total = sum(b for _, b in values)
        rank = min(v for v, _ in values if 4 * sum(b for a, b in values if a <= v) >= total * q)
        out.extend([sum(a * b for a, b in values), rank])
    return out


SPEC = """
solve(row) gets records [parent,lo,hi,value,weight,quartile]. Version 0
has nine empty slots. Each record creates the next version (1-based) by
copying any earlier parent and assigning slots [lo,hi) one weighted value
each, replacing all prior contributions there. Emit the weighted sum and
the smallest value whose cumulative weight times 4 is at least quartile
times total weight, over all nonempty slots of the new version. Values may
be negative and duplicate, weights positive up to 10^9. Avoid expanding them.
"""
REF = """def solve(row):
    versions=[{}]
    ans=[]
    for p,l,h,x,w,q in zip(*[iter(row)]*6):
        state=versions[p].copy()
        for i in range(l,h):state[i]=(x,w)
        versions.append(state)
        ans.append(sum(a*b for a,b in state.values()))
        need=q*sum(b for a,b in state.values())
        for a,b in sorted(state.values()):
            need-=4*b
            if need<=0:
                ans.append(a)
                break
    return ans
"""
ALT = """def solve(row):
    versions=[[]];out=[]
    for j in range(0,len(row),6):
        p,l,h,v,w,q=row[j:j+6]
        new=versions[p]+[(l,h,v,w)]
        versions.append(new)
        freq={}
        done=set()
        for a,b,x,m in reversed(new):
            ids=set(range(a,b))-done
            done.update(ids)
            if ids:freq[x]=freq.get(x,0)+m*len(ids)
        target=(sum(freq.values())*q+3)//4
        med=min(x for x in freq if sum(v for a,v in freq.items() if a<=x)>=target)
        out.extend([sum(a*v for a,v in freq.items()),med])
    return out
"""
START = """def solve(row):
    out=[]
    for p,l,h,x,w,q in zip(*[iter(row)]*6):out.extend([x*w*(h-l),x])
    return out
"""


def build():
    return python(
        "PY-055",
        "Versioned range statistics",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {
            "branch": ("versions[p]", "versions[-1]"),
            "mass": ("=(x,w)", "=(x,1)"),
            "sign": ("=(x,w)", "=(abs(x),w)"),
        },
    )
