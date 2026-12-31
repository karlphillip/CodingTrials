"""Plan typed transient allocations. The locked consumer accepts any optimal order."""
from functools import lru_cache
from random import Random

from controller.challenge import project, variant


def cases():
    for k in range(28):
        rng = Random(880+k)
        n = 4+k % 5
        order = list(range(n))
        rng.shuffle(order)
        reads = [0]*n
        for i, node in enumerate(order):
            for src in order[:i]:
                if rng.randrange(3) == 0:
                    reads[node] |= 1 << src
        if k % 6 == 2:
            reads[order[0]] |= 1 << order[-1]
            reads[order[-1]] |= 1 << order[0]
        if k % 6 == 0:
            reads = [0]*(n-1) + [(1 << (n-1))-1]
        yield [n, k+1, 4+k % 3, *[rng.randrange(2) for _ in range(n)], *reads]


def oracle(row):
    # For each scheduled subset, live sets are order-independent. Preserve
    # both class maxima, as a scalar partial optimum is insufficient.
    n, wa, wb = row[:3]
    kinds, masks = row[3:3+n], row[3+n:]

    @lru_cache(None)
    def visit(done, a, b):
        pending = [i for i in range(n) if not done >> i & 1]
        if not pending:
            return wa*a + wb*b
        live = [kinds[j] for j in range(n) if done >> j & 1
                and any(masks[i] >> j & 1 for i in pending)]
        values = []
        for i in pending:
            if not masks[i] & ~done:
                now = live + [kinds[i]]
                values.append(visit(done | 1 << i, max(a, now.count(0)), max(b, now.count(1))))
        return min(values, default=-1)
    return [visit(0, 0, 0)]


SPEC = """
Implement Plan compile(const Graph&) for 1..8 passes. Input row is
[n,colorBytes,depthBytes, n class IDs, n read masks]. Each pass writes
a distinct texture version of its class (0 color, 1 depth), including
resolves and readbacks. Bit j of reads[i] means pass i reads version j.
Schedule each pass once, with all producers strictly earlier. Output
Plan.order lists pass IDs, Plan.slot[i] is the physical slot of pass i
(indexed by pass ID, not time). Slot IDs are 0..n-1 per class with
separate namespaces. A version lives from the start of its producer
through the END of its final consumer, or through its producer if unused.
No aliasing a live version, including during its last read. A slot may
then be reused for a compatible version. Minimize total allocated bytes:
sum over classes of number of DISTINCT slots used times class cost.
Any optimal valid plan is accepted. Return two empty vectors on a cycle.
The consumer simulates the reads and writes. It reports -1 on declared
cycle, -2 on an invalid plan, or the allocated byte count on success.
"""

API = """#pragma once
#include "types.hpp"
#include <algorithm>
#include <numeric>
#include <functional>
#include <array>
struct Graph { int n; int cost[2]; std::vector<int> kind,reads; };
struct Plan { std::vector<int> order,slot; };
"""

CONSUMER = """#include "engine.hpp"
Row solve(const Row& r){
    int n=r[0];
    Graph g{n,{int(r[1]),int(r[2])},{},{}};
    for(int i=0;i<n;++i){g.kind.push_back(r[3+i]); g.reads.push_back(r[3+n+i]);}
    Plan p=compile(g);
    if(p.order.empty() && p.slot.empty()) return {-1};
    if(int(p.order.size())!=n || int(p.slot.size())!=n) return {-2};
    for(int u:p.slot) if(u<0 || u>=n) return {-2};
    int owner[2][8]{},done=0,total=0;
    for(int i:p.order){
        if(i<0 || i>=n || (done>>i&1) || (g.reads[i]&~done)) return {-2};
        int& dest=owner[g.kind[i]][p.slot[i]];
        if(!dest) total+=g.cost[g.kind[i]];
        dest=i+1;
        for(int j=0;j<n;++j)
            if((g.reads[i]>>j&1) && owner[g.kind[j]][p.slot[j]]!=j+1) return {-2};
        done|=1<<i;
    }
    return {double(total)};
}
"""

HEAD = """#pragma once
#include "graph.hpp"
inline Plan compile(const Graph& g){
    int best=1000000000,n=g.n;
    Plan result;
"""

REFERENCE = HEAD + """    std::vector<int> order,slots(n);
    std::function<void(int,int,int)> search=[&](int done,int a,int b){
        int cost=a*g.cost[0]+b*g.cost[1];
        if(cost>=best) return;
        if(done==(1<<n)-1){
            best=cost; result={order,slots}; return;
        }
        int live=0;
        for(int i=0;i<n;++i) if(!(done>>i&1)) live|=g.reads[i];
        for(int i=0;i<n;++i){
            if((done>>i&1) || (g.reads[i]&~done)) continue;
            int blocked=0;
            for(int j:order) if(g.kind[j]==g.kind[i] && (live>>j&1)) blocked|=1<<slots[j];
            int s=0;
            while(blocked>>s&1) ++s;
            slots[i]=s;
            order.push_back(i);
            search(done|(1<<i),g.kind[i]?a:std::max(a,s+1),g.kind[i]?std::max(b,s+1):b);
            order.pop_back();
        }
    };
    search(0,0,0);
    return result;
}
"""

OTHER = HEAD + """    std::vector<int> order(n),pos(n),slot(n);
    std::iota(order.begin(),order.end(),0);
    do {
        int done=0;
        for(int i:order){
            if(g.reads[i]&~done) break;
            done|=1<<i;
        }
        if(done!=(1<<n)-1) continue;
        for(int k=0;k<n;++k) pos[order[k]]=k;
        std::array<std::vector<int>,2> end;
        for(int i:order){
            int last=pos[i];
            for(int j=0;j<n;++j) if(g.reads[j]>>i&1) last=std::max(last,pos[j]);
            auto& e=end[g.kind[i]];
            int s=0;
            while(s<int(e.size()) && e[s]>=pos[i]) ++s;
            if(s==int(e.size())) e.push_back(0);
            e[s]=last;
            slot[i]=s;
        }
        int v=int(end[0].size())*g.cost[0]+int(end[1].size())*g.cost[1];
        if(v<best){best=v;result={order,slot};}
    } while(std::next_permutation(order.begin(),order.end()));
    return result;
}
"""

STARTER = HEAD + """    for(int i=0;i<n;i++){
        result.order.push_back(i);
        result.slot.push_back(i);
    }
    return result;
}
"""


def build():
    edits = {"alias": ("live|=g.reads[i]", "live|=0"),
             "compatibility": ("g.kind[j]==g.kind[i] && ", ""),
             "first_order": ("if(cost>=best)", "if(!result.order.empty())")}
    return project("CG-052", "Compile a render graph with transient targets", SPEC, cases(), oracle,
                   CONSUMER, REFERENCE, OTHER, STARTER,
                   {k: variant(REFERENCE, v) for k, v in edits.items()}, files={"graph.hpp": API})
