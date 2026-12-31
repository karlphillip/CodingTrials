from controller.collection_tasks import problem


from random import Random


def cases():
    for k in range(28):
        rng = Random(170 + k)
        n = 5 + k % 7
        pin = 0 if k < 4 else rng.randrange(1 << n) if k % 3 == 0 else 0
        kind = [1, 0, 0, 1, 1] + [rng.randrange(2) for _ in range(n - 5)]
        reads = [0, 1, 1, 4, 2] + [rng.randrange(1 << i) for i in range(5, n)]
        if k % 7 == 3:
            reads[0] = 8
        if k in (4, 5, 6, 7):
            kind, reads, n, pin = [1, 0, 0, 1, 1], [0, 1, 1, 4, 2], 5, 0
        yield [n, 1 if k < 4 else k + 1, 4 if k < 4 else (2 * k + 1 if k % 2 else 3), pin, *kind, *reads]


def oracle(row):
    n, w, d, p = row[:4]
    kind, reads = row[4 : 4 + n], row[4 + n :]
    active = {0: {(0, 0)}}
    for _ in range(n):
        after = {}
        for mask, peaks in active.items():
            live = p
            for i, m in enumerate(reads):
                if not (mask >> i) & 1:
                    live |= m
            held = [kind[i] for i in range(n) if (mask & live) >> i & 1]
            for i, m in enumerate(reads):
                if mask >> i & 1 or m & ~mask:
                    continue
                l = held + [kind[i]]
                after.setdefault(mask | 1 << i, set()).update(
                    (max(a, l.count(0)), max(b, l.count(1))) for a, b in peaks
                )
        active = after
    return [min((a * w + b * d for a, b in active.get((1 << n) - 1, ())), default=-1)]


SPEC = """
Return vector<int> schedule(const Row&) listing each pass exactly once in
an order minimizing total transient bytes, or empty on a cycle. The locked
allocator takes the first free compatible slot and checks every dependency.
Row: [n,colorCost,depthCost,pinnedMask,n kinds,n read masks]. 1..13 passes,
kind 0=color, 1=depth. Bit j of reads[i] requires j before i. Each pass
writes a fresh resource that lives through the END of its final consumer,
at least its producer. Pinned outputs stay alive through frame end.
Cost is the sum of peak slot counts per class times their positive costs.
Any optimal valid order is accepted. Avoid enumerating permutations.
"""
PROBE = """#include "engine.hpp"
Row solve(const Row& r){
    int n=r[0],done=0,live=0;
    auto order=schedule(r);
    if(order.empty())return {-1};
    if(int(order.size())!=n)return {-2};
    int owner[2][14]{},cost=0;
    for(int i:order){
        if(i<0||i>=n||(done>>i&1)||(int(r[4+n+i])&~done))return {-2};
        int c=r[4+i],slot=0;
        while(owner[c][slot]&live)++slot;
        if(!owner[c][slot])cost+=r[1+c];
        owner[c][slot]=1<<i;done|=1<<i;
        live=r[3];
        for(int j=0;j<n;++j)if(!(done>>j&1))live|=int(r[n+4+j]);
    }
    return {double(cost)};
}
"""
HEAD = """#pragma once
#include "types.hpp"
#include <map>
#include <bit>
#include <algorithm>
inline std::vector<int> schedule(const Row& r){
    int n=r[0],full=(1<<n)-1,depth=0;
    for(int i=0;i<n;++i)if(r[4+i])depth|=1<<i;
"""
REF = HEAD + """
    using Pair=std::pair<int,int>;
    std::vector<std::map<Pair,std::vector<int>>> dp(full+1);
    dp[0][{0,0}]={};
    for(int s=0;s<full;++s){
        if(dp[s].empty())continue;
        int live=int(r[3]);
        for(int i=0;i<n;++i)if(!(s>>i&1))live|=int(r[4+n+i]);
        for(int i=0;i<n;++i){
            if((s>>i&1)||(int(r[n+4+i])&~s))continue;
            unsigned now=(s&live)|(1<<i);
            int a=std::popcount(now&~depth),b=std::popcount(now&depth);
            auto& target=dp[s|1<<i];
            for(auto& [old,path]:dp[s]){
                Pair peak{std::max(a,old.first),std::max(b,old.second)};
                if(!target.count(peak)){
                    auto p=path;p.push_back(i);target.emplace(peak,std::move(p));
                }
            }
        }
    }
    double best=1e30;
    std::vector<int> out;
    for(auto& [p,path]:dp[full]){
        double cost=r[1]*p.first+r[2]*p.second;
        if(cost<best){best=cost;out=path;}
    }
    return out;
}
"""
ALT = HEAD + """
    std::vector<int> best;
    double score=1e30;
    for(int colors=0;colors<=n;++colors){
        std::vector<int> d(full+1,n+1),pred(full+1);
        d[0]=0;
        for(int m=0;m<full;++m)if(d[m]<=n){
            int mask=r[3];
            for(int j=0;j<n;++j)if(!(m&(1<<j)))mask|=int(r[4+n+j]);
            int c=std::popcount(unsigned(m&mask&~depth));
            int b=std::popcount(unsigned(m&mask&depth));
            for(int j=0;j<n;++j){
                if((m&(1<<j))||(int(r[4+n+j])&~m)||c+1-r[4+j]>colors)continue;
                int next=m|(1<<j),peak=std::max(d[m],b+int(r[4+j]));
                if(peak<d[next]){d[next]=peak;pred[next]=j;}
            }
        }
        if(d[full]>n||colors*r[1]+d[full]*r[2]>=score)continue;
        score=colors*r[1]+d[full]*r[2];
        best.clear();
        for(int m=full;m;m^=1<<pred[m])best.push_back(pred[m]);
        std::reverse(best.begin(),best.end());
    }
    return best;
}
"""
START = HEAD + """
    std::vector<int> order;
    for(int i=0;i<n;++i)order.push_back(i);
    return order;
}
"""


def build():
    return problem(
        "CG-057",
        "Weighted render graph scheduling",
        SPEC,
        cases(),
        oracle,
        PROBE,
        REF,
        ALT,
        START,
        {
            "cost": ("r[1]*p.first+r[2]*p.second", "p.first+100*p.second"),
            "pin": ("int live=int(r[3]);", "int live=0;"),
            "lifetime": ("unsigned now=(s&live)|(1<<i);", "unsigned now=(s&live&~int(r[4+n+i]))|(1<<i);"),
        },
    )
