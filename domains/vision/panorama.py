from controller.collection_tasks import python


from random import Random
from itertools import product


def cases():
    for k in range(28):
        rnd = Random(k + 87)
        n = 1 if k % 4 == 0 else 2
        diff = 0 if k < 4 else k % 7
        cut = int(k >= 4 and k % 3 == 0)
        costs = [rnd.randrange(14) for j in range(15 * n)]
        if k >= 4:
            costs[k % 15] = -1
        yield [diff, cut, 2 + k % 3, *costs]


def oracle(row):
    _, cut, bend, *cost = row

    def dist(a, b):
        return min(abs(a - b), 5 - abs(a - b))

    def options(start):
        for p in product(range(5), repeat=3):
            values = [cost[start + 5 * j + x] for j, x in enumerate(p)]
            if min(values) < 0 or any(dist(a, b) > 1 for a, b in zip(p, p[1:])):
                continue
            yield sum(values) + bend * int((p[0] + p[2] - 2 * p[1]) % 5 != 0), p

    def solutions():
        for w, p in options(0):
            if len(cost) == 15:
                yield [w, *p]
            else:
                for v, q in options(15):
                    penalty = 0 if cut else sum(3 * dist(a, b) for a, b in zip(p, q))
                    yield [w + v + penalty, *p, *q]

    return min(solutions(), default=[-1])


SPEC = """
Implement seam(frames,bend). Each frame contains left and right grayscale
3x5 panoramas, right exposure offset, validity mask and cut flag. Select
one valid column per row per frame. Columns wrap. Signed steps between
adjacent rows must be -1,0,1. Pixel cost is abs(left-(right-offset)) in
signed arithmetic. Pay bend whenever consecutive steps differ within a
frame. Between consecutive frames also pay 3 times circular distance
between columns at every matching row unless the later frame starts a
cut. Return [minimum total energy, all columns in frame then row order],
breaking ties lexicographically, or [-1] if infeasible.
"""
PROBE = """import numpy as np
from engine import seam
def solve(row):
    offset,cut,bend,*cost=row
    frames=[]
    for i,d in enumerate(np.array(cost).reshape(-1,3,5)):
        left=np.fromfunction(lambda v,u:100+v*5+u,(3,5)).astype('uint8')
        right=(left+offset+d*np.where(left%2,1,-1)).astype('uint8')
        frames.append((left,right,offset,d>=0,bool(i and cut)))
    return seam(frames,bend)
"""
REF = """from itertools import product
def seam(frames,bend):
    prev={():[0]}
    for l,r,offset,ok,cut in frames:
        costs=abs(l.astype(int)-r.astype(int)+offset)
        dp={}
        for i,a,b in product(range(5),range(-1,2),range(-1,2)):
            p=(i,(i+a)%5,(i+a+b)%5)
            if not all(ok[j,x] for j,x in enumerate(p)):continue
            v=sum(int(costs[j,x]) for j,x in enumerate(p))+bend*(a!=b)
            for q,(w,*history) in prev.items():
                delta=sum(min(abs(x-y),5-abs(x-y)) for x,y in zip(p,q))
                option=[w+v+(0 if cut else 3*delta),*history,*p]
                if p not in dp or option<dp[p]:dp[p]=option
        prev=dp
    return min(prev.values(),default=[-1])
"""
ALT = """from itertools import product
def seam(frames,bend):
    def search(f,path,energy):
        if f==len(frames):
            yield [energy,*path]
            return
        a,b,d,m,cut=frames[f]
        for p in product(range(5),repeat=3):
            step=[(y-x)%5 for x,y in zip(p,p[1:])]
            if {2,3}&set(step) or not all(m[i,j] for i,j in enumerate(p)):continue
            s=sum(abs(int(a[i,j])+d-int(b[i,j])) for i,j in enumerate(p))
            if not cut:s+=sum(3*min((x-y)%5,(y-x)%5) for x,y in zip(p,path[-3:]))
            yield from search(f+1,path+list(p),energy+s+bend*(step[0]!=step[1]))
    return min(search(0,[],0),default=[-1])
"""
START = REF.replace("0 if cut else 3*delta", "0")


def build():
    return python(
        "CV-059",
        "Occlusion-aware panorama seam",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {
            "exposure": ("int)+offset", "int)"),
            "cut": ("0 if cut else 3*delta", "3*delta"),
            "mask": ("if not all", "if False and not all"),
        },
        PROBE,
    )
