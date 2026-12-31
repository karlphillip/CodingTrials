from controller.collection_tasks import python


import heapq


def cases():
    for k in range(28):
        a, b, c = 10 + k, 80 + k, 140 + k
        source = [a, b, c, a, b, a]
        target = [a, b, c] if k % 3 else [a, 7]
        if k >= 4 and k % 7:
            target = [
                [a, b] * 6 + [c],
                [a, b, c, 3, a, b, c, 4, a, b, c, 5, a, b, c],
                [a, a, a, a, 1, a, a, a, a, 2, a, a, a, a],
                [a, b, c, 2, 4, 5, a, b, c, 2, 4, 5],
            ][k % 4]
            if k % 5 == 1:
                target = [a, b] * 5
            if k % 5 == 0:
                target = [a, a, a]
        yield [k % 5 + 1, len(source), *source, *target]


def oracle(row):
    limit, n, *r = row
    source, target = r[:n], r[n:]
    frontier = [(0, 0, 0)]
    seen = set()
    while frontier:
        cost, i, d = heapq.heappop(frontier)
        if i == len(target):
            return [cost]
        if (i, d) in seen:
            continue
        seen.add((i, d))
        heapq.heappush(frontier, (cost + 2, i + 1, d))
        for end in range(i + 2, len(target) + 1):
            segment = target[i:end]
            if bytes(segment) in bytes(source):
                heapq.heappush(frontier, (cost + 3, end, d))
            for back in range(1, i + 1):
                if target[i - back : end - back] == segment:
                    price = 1 if back == d else 2 if back <= limit else 5
                    heapq.heappush(frontier, (cost + price, end, back))


SPEC = """
Implement encode(source,target,limit) for byte strings up to 48 bytes.
Return any minimum-cost list of triples. (0,byte,1) emits a literal for 2.
(1,offset,length) copies a contiguous source slice for 3. (2,distance,length)
copies from distance bytes back in the output, one byte at a time (overlap
allowed). Charge 1 for reusing the last type-2 distance, otherwise 2 if
distance <= limit or 5 if larger. Other commands do not reset this memory.
Both copies require length >=2. The probe executes the patch, rejecting
invalid ranges or output with [-1], and returns its cost.
"""
PROBE = """from engine import encode
def solve(row):
    threshold,n,*r=row
    src,dst=bytes(r[:n]),bytes(r[n:])
    out=bytearray()
    last=price=0
    for op,k,count in encode(src,dst,threshold):
        if not all(type(z) is int for z in (op,k,count)) or not 1<=count<=len(dst)-len(out):return [-1]
        if op==0 and 0<=k<256 and count==1:
            out.append(k)
            price+=2
        elif op==1 and k>=0 and count>=2 and k+count<=len(src):
            out.extend(src[k:k+count])
            price+=3
        elif op==2 and 0<k<=len(out) and count>=2:
            for _ in range(count):out.append(out[-k])
            price+=1 if k==last else 2 if k<=threshold else 5
            last=k
        else:return [-1]
    return [price] if out==dst else [-1]
"""
REF = """from functools import cache
def encode(source,target,limit):
    @cache
    def best(i,d):
        if i==len(target):return 0,[]
        def step(op,k,n,price):
            w,tail=best(i+n,k if op==2 else d)
            return w+price,[(op,k,n)]+tail
        options=[step(0,target[i],1,2)]
        for n in range(2,len(target)-i+1):
            p=source.find(target[i:i+n])
            if p>=0:options.append(step(1,p,n,3))
            for k in range(1,i+1):
                if target[i-k:i-k+n]==target[i:i+n]:
                    options.append(step(2,k,n,1 if k==d else 2 if k<=limit else 5))
        return min(options)
    return best(0,0)[1]
"""
ALT = """def encode(source,target,limit):
    dp=[{} for _ in range(len(target)+1)]
    dp[0][0]=(0,[])
    for i,x in enumerate(target):
        for d,(w,path) in dp[i].items():
            def add(t,k,n,p):
                j=i+n
                key=k if t==2 else d
                z=(w+p,path+[(t,k,n)])
                if key not in dp[j] or dp[j][key]>z:dp[j][key]=z
            add(0,x,1,2)
            for t,s,end in ((1,source,len(source)),(2,target,i)):
                for j in range(end):
                    k=j if t==1 else i-j
                    price=3 if t==1 else 1 if k==d else 2 if k<=limit else 5
                    for a,b,n in zip(target[i:],s[j:],range(1,len(target)+1)):
                        if a!=b:break
                        if n>=2:add(t,k,n,price)
    return min(dp[-1].values())[1]
"""
START = """def encode(source,target,limit):
    return [(0,x,1) for x in target]
"""


def build():
    return python(
        "PY-060",
        "Optimal patch reconstruction",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START,
        {
            "overlap": ("if target[i-k:", "if k>=n and target[i-k:"),
            "reuse": ("1 if k==d", "1 if False"),
            "threshold": ("k<=limit", "k<limit"),
        },
        PROBE,
    )
