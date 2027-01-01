from controller.collection_tasks import python


from random import Random


def cases():
    for k in range(28):
        rnd = Random(k + 181)
        n = 3 if not k % 4 else 6 + k % 3
        offsets = [0, 0, 0] if k < 4 else [0, k % 4 - 2, 3 - k % 6]
        data = [4 + k % 3, *offsets]
        for j in range(n):
            cam = j % 3
            start = cam * 5 + 2 * (j // 3) + rnd.randrange(3)
            data.extend([cam, start, start + 2, rnd.randrange(11), rnd.randrange(11)])
        yield data


def oracle(row):
    miss = row[0]
    tracks = list(zip(*[iter(row[4:])] * 5))
    edges = []
    for i, (a, _, end, x, y) in enumerate(tracks):
        for j, (b, start, _, u, v) in enumerate(tracks):
            gap = start + row[1 + b] - end - row[1 + a]
            if a < b and 1 <= gap <= 6 * (b - a):
                cost = abs(x - u) + abs(y - v) + gap + 2 * (b - a - 1)
                if cost <= 2 * miss:
                    edges.append((i, j, cost - 2 * miss))
    n = len(tracks)

    def paths(start, occupied, links, value):
        yield [value, *links]
        for idx in range(start, len(edges)):
            i, j, d = edges[idx]
            if not links[i] and j not in occupied:
                new = links[:]
                new[i] = j + 1
                yield from paths(idx + 1, occupied | {j}, new, value + d)

    return min(paths(0, set(), [0] * n, 2 * n * miss))


SPEC = """
solve(row) takes a miss price, three camera clock offsets, then records
[camera,start,end,u,v] in input order with 2D appearance descriptor (u,v).
Add the corresponding offset to each timestamp. Each track can have at
most one predecessor and one successor. Link camera a to b only if a<b
and corrected gap (next start minus previous end) is in [1,6*(b-a)].
Charge Manhattan distance between descriptors plus gap plus 2 per skipped
camera. Charge miss independently for every missing predecessor or
successor. Minimize [total price, successor of track 1,...] lexicographically,
using 1-based track IDs and 0 for no link. Return that vector. At most
12 tracks. A frame-by-frame greedy assignment can be suboptimal.
"""
REF = """from functools import cache
def solve(row):
    price=row[0]
    ofs=row[1:4]
    tracks=list(zip(*[iter(row[4:])]*5))
    @cache
    def best(i,mask):
        if i==len(tracks):return [price*(len(tracks)-mask.bit_count())]
        a,_,e,x,y=tracks[i]
        options=[]
        for j,(b,s,_,u,v) in enumerate(tracks):
            gap=s+ofs[b]-e-ofs[a]
            if a>=b or mask>>j&1 or not 1<=gap<=6*(b-a):continue
            w,*path=best(i+1,mask|1<<j)
            options.append([w+gap+abs(x-u)+abs(y-v)+2*(b-a-1),j+1,*path])
        w,*path=best(i+1,mask)
        return min([[price+w,0,*path],*options])
    return best(0,0)
"""
ALT = """def solve(row):
    p,*ofs=row[:4]
    data=[(a,s+ofs[a],e+ofs[a],u,v) for a,s,e,u,v in zip(*[iter(row[4:])]*5)]
    plans={frozenset():[2*p*len(data)]}
    for a,_,e,u,v in data:
        nxt={}
        for used,(w,*ids) in plans.items():
            choices=[(used,[w,*ids,0])]
            for j,(b,s,_,x,y) in enumerate(data):
                if j in used or a>=b or not 0<s-e<=6*(b-a):continue
                delta=abs(x-u)+abs(v-y)+s-e+2*(b-a-1)-2*p
                choices.append((used|{j},[w+delta,*ids,j+1]))
            for k,val in choices:nxt[k]=min(nxt.get(k,val),val)
        plans=nxt
    return min(plans.values())
"""
START = """def solve(row):
    n=(len(row)-4)//5
    return [2*n*row[0]]+[0]*n
"""


def build():
    return python(
        "CV-060",
        "Multi-camera trajectory stitching",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {
            "offset": ("s+ofs[b]-e-ofs[a]", "s-e"),
            "travel_window": ("1<=gap", "0<=gap"),
            "missed_camera": ("2*(b-a-1)", "0"),
        },
    )
