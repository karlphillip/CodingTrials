"""Globally pack transient GPU resources with alignments and half-open lifetimes."""

from random import Random
from controller.challenge.policies import build_pair


def records():
    for k in range(28):
        rng = Random(13098+k)
        if k % 5 == 0:
            yield [10, k, k+2, k+1, k+3, k, k+2, 2, 1, k+1, k+3, 3, 2]
            continue
        # The long-lived buffer must leave an aligned hole for a later resource.
        jobs = [(0, 3, 2, 1), (0, 1, 3, 1), (1, 4, 4, 4)]
        for _ in range(k//6):
            start = rng.randrange(4)
            jobs.append((start, rng.randrange(start+1, 6), rng.randint(1, 4), rng.choice([1, 2, 4])))
        yield [6 if k in (3, 6) else 7+k%6, k, k+2, k+2, k+4] + [v for job in jobs for v in job]


def oracle(row):
    from functools import lru_cache
    cap, x, y, z, w = row[:5]
    jobs = [row[i:i+4] for i in range(5, len(row), 4)]

    @lru_cache(None)
    def place(i, occupied):
        if i == len(jobs):
            return [max(m.bit_length() for m in occupied)]
        first, end, size, align = jobs[i]
        options = []
        for pos in range(0, cap-size+1, align):
            mask = ((1 << size)-1) << pos
            if any(mask & m for m in occupied[first:end]):
                continue
            updated = list(occupied)
            for j in range(first, end):
                updated[j] |= mask
            child = place(i+1, tuple(updated))
            if child:
                options.append([child[0], pos, *child[1:]])
        return min(options, default=None)
    solution = place(0, (0,)*max(j[1] for j in jobs))
    return [int(max(x,z) < min(y,w)), *(solution or [-1])]


POLICY = """
bool overlap(int a, int b, int c, int d) { return a<d && c<b; }
Row probe(const Row& r) { return {double(overlap(r[1], r[2], r[3], r[4]))}; }
"""

SEARCH = """
#include <algorithm>
#include <functional>
Row replay(const Row& r) {
    int limit=r[0];
    Row offsets, best;
    std::function<void(int,int)> solve=[&](int i,int high) {
        if(i==int(r.size())) {
            Row next{double(high)};
            next.insert(next.end(),offsets.begin(),offsets.end());
            if(best.empty() || next<best) best=next;
            limit=high;
            return;
        }
        int size=r[i+2], align=r[i+3];
        for(int p=0;p+size<=limit;p+=align) {
            bool ok=true;
            for(int j=5;j<i;j+=4) {
                int q=offsets[(j-5)/4];
                if(overlap(r[i],r[i+1],r[j],r[j+1]) && p<q+r[j+2] && q<p+size)
                    ok=false;
            }
            if(ok) {
                offsets.push_back(p);
                solve(i+4,std::max(high,p+size));
                offsets.pop_back();
            }
        }
    };
    solve(5,0);
    return best.empty()?Row{-1}:best;
}
"""

OTHER = """
#include <array>
#include <functional>
Row replay(const Row& r) {
    std::array<unsigned,32> masks{};
    for(int bound=1;bound<=r[0];++bound) {
        Row answer{double(bound)};
        std::function<bool(int)> assign=[&](int i) {
            if(i==int(r.size())) return true;
            for(int p=0;p+r[i+2]<=bound;p+=int(r[i+3])) {
                unsigned bits=((1u<<int(r[i+2]))-1)<<p;
                unsigned used=0;
                for(int t=r[i];t<r[i+1];++t) used|=masks[t];
                if(bits&used) continue;
                for(int t=r[i];t<r[i+1];++t) masks[t]|=bits;
                answer.push_back(p);
                if(assign(i+4)) return true;
                answer.pop_back();
                for(int t=r[i];t<r[i+1];++t) masks[t]^=bits;
            }
            return false;
        };
        if(assign(5)) return answer;
    }
    return {-1};
}
"""


STARTER = """
Row replay(const Row& r) {
    int tail=0;
    Row result{0};
    for(int i=5;i<int(r.size());i+=4) {
        int align=r[i+3];
        int start=(tail+align-1)/align*align;
        tail=start+r[i+2];
        if(tail>r[0]) return {-1};
        result.push_back(start);
    }
    result[0]=tail;
    return result;
}
"""


def build():
    return build_pair("CP-045", "Pack transient GPU buffers across overlapping passes", """
    Implement the interval policy and exact memory planner. Header [capacity,a,b,c,d].
    overlap tests if the nonempty half-open lifetimes [a,b),[c,d) intersect. probe returns
    [overlap(a,b,c,d)] as 0 or 1. replay ignores a..d. The remaining records are
    [firstPass,endPass,bytes,alignment]. Each resource needs a fixed contiguous span in
    [0,capacity), starting at a multiple of its alignment, for [firstPass,endPass).
    Spans may alias only across disjoint lifetimes. Minimize peak address (maximum
    exclusive span end), then lexicographically minimize offsets in input order.
    Return [peak,*offsets] or [-1] if impossible. Requests can be reordered internally.
    1..7 resources, capacity 1..12, 0<=firstPass<endPass<=32, sizes 1..12, alignments
    in {1,2,4}. All fields are integers. The locked consumer concatenates probe and replay.
    """, records(), oracle, "bool overlap(int,int,int,int);", POLICY, SEARCH,
        (POLICY.replace("a<d && c<b", "!(d<=a || b<=c)"), OTHER),
        ("a<d && c<b", "a<=d && c<=b"), ("p+=align", "++p"),
        ("p+size<=limit", "p+size<limit"),
        STARTER)
