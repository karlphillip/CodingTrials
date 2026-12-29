"""Alignment, pinned suballocations and stale client handles."""
from controller.challenge.policies import build_pair


def records():
    for k in range(28):
        ops = [(1, 1, 5, 1), (1, 2, 4, 4)]
        if k % 5:
            ops += [(1, 3, 3, 1), (2, 2, 1, 0), (0, 2, 1, 0), (0, 1, 1, 0),
                    (1, 1, 4, 2), (0, 1, 1, 0), (3, 2, 1, 0), (0, 2, 1, 0),
                    (1, 4, 6+k % 3, 4), (0, 3, 1, 0), (1, 5, 12, 8)]
        if k >= 8 and k % 5:
            from random import Random
            rng = Random(999+k)
            for _ in range(15+k):
                op = rng.choice([0, 1, 1, 2, 3])
                ops.append((op, rng.randint(1, 7), rng.randint(1, 9 if op == 1 else 2),
                            rng.choice([1, 2, 4, 8]) if op == 1 else 0))
        yield [20+k, 8 if k % 5 else 3, 4] + [v for op in ops for v in op]


def oracle(a):
    cap, x, align = a[:3]
    out = [x+(-x) % align]
    generation, live = {}, {}
    for op, key, z, step in zip(*(a[i::4] for i in range(3, 7))):
        if op == 1 and key not in live:
            used = {u for p, n, _ in live.values() for u in range(p, p+n)}
            for pos in range(0, cap-z+1, step):
                if not used.intersection(range(pos, pos+z)):
                    live[key] = [pos, z, 0]
                    generation[key] = generation.get(key, 0)+1
                    break
        elif key in live and generation[key] == z:
            if op == 0 and not live[key][2]:
                del live[key]
            if op in (2, 3):
                live[key][2] = max(0, live[key][2] + (1 if op == 2 else -1))
        out.extend([live.get(key, [-1])[0], generation.get(key, 0), cap-sum(r[1] for r in live.values())])
    return out


API = "int align_up(int address,int alignment);"
POLICY = """
int align_up(int x,int a) { return (x+a-1)/a*a; }
Row probe(const Row& a) { return {double(align_up(a[1],a[2]))}; }
"""
REPLAY = """
#include <map>
#include <algorithm>
struct Block { int start=-1, size=0, generation=0, pins=0; };
Row replay(const Row& a) {
    std::map<int,Block> table;
    int capacity=a[0], freeBytes=capacity;
    Row out;
    for(std::size_t i=3;i<a.size();i+=4) {
        int op=a[i], z=a[i+2], step=a[i+3];
        auto& b=table[int(a[i+1])];
        if(op==1 && b.start<0) {
            for(int p=0;p+z<=capacity;) {
                int next=p;
                for(auto& [key,v]:table)
                    if(v.start>=0 && p<v.start+v.size && p+z>v.start)
                        next=std::max(next,v.start+v.size);
                if(next==p) { b={p,z,b.generation+1,0}; freeBytes-=z; break; }
                p=align_up(next,step);
            }
        } else if(op!=1 && b.start>=0 && z==b.generation) {
            if(op==2) ++b.pins;
            if(op==3 && b.pins) --b.pins;
            if(op==0 && !b.pins) { freeBytes+=b.size; b.start=-1; }
        }
        out.insert(out.end(),{double(b.start),double(b.generation),double(freeBytes)});
    }
    return out;
}
"""


STARTER = """
#include <map>
Row replay(const Row& a) {
    Row out;
    std::map<int,int> addresses;
    int tail=0, freeBytes=a[0];
    for(std::size_t i=3;i<a.size();i+=4) {
        int id=a[i+1], size=a[i+2];
        if(a[i]==1 && !addresses.count(id)) {
            int p=align_up(tail,a[i+3]);
            if(p+size<=a[0]) {
                addresses[id]=p;
                tail=p+size;
                freeBytes-=size;
            }
        }
        out.insert(out.end(),{addresses.count(id)?double(addresses.at(id)):-1.,
                              double(addresses.count(id)),double(freeBytes)});
    }
    return out;
}
"""


def build():
    return build_pair("CP-042", "Pinned staging arena with recycled handles", """
    Header [capacity,x,alignment]. probe returns [align_up(x,alignment)] rounded
    toward positive infinity, preserving aligned addresses. replay consumes the
    remaining (op,id,z,step) commands. Start with an empty byte arena [0,capacity).
    op 1 allocates z bytes at the lowest free contiguous address divisible by step.
    Ignore live IDs and requests that do not fit. Increment the ID's generation
    on each success, initially zero. Other ops use z as a generation and ignore
    step. Ignore stale or missing handles. 2 increments pin count, 3 decrements
    to a minimum of zero. 0 frees an unpinned block immediately, ignoring pinned
    frees. Each allocation starts unpinned. After EVERY command append [address
    of that ID or -1, last generation even if freed, total free bytes].
    Nonnegative fields <=4096, positive sizes and power-of-two alignments.
    """, records(), oracle, API, POLICY, REPLAY,
                      (POLICY.replace("(x+a-1)/a*a", "(x+a-1)&-a"),
                       REPLAY.replace("p=align_up(next,step);", "p+=step;")),
                      ("(x+a-1)/a*a", "x ? (x/a+1)*a : 0"),
                      (" && !b.pins", ""), (" && z==b.generation", ""), STARTER)
