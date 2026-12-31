from controller.collection_tasks import problem


from random import Random


def cases():
    for k in range(28):
        if k in (4, 5):
            yield [4, 1 if k == 4 else 2, 0, int(k == 4), 1, 0, 1, 1, 2, 0, 0, 1, 2, 1, 0, 1, 3, 2, 1, 0]
            continue
        rng = Random(601 + k)
        n = 4 + k % 4
        edges = [(0, 1, 1, 4, 0), (1, n - 1, 4, 1, 0), (0, n - 1, 9, 1, 0)]
        if k >= 4:
            edges.extend([(0, 2, 1, 1, 1), (2, n - 1, 1, 1, 0), (0, 1, 2, 1, 0)])
            for _ in range(k % 9):
                a, b = rng.sample(range(n), 2)
                edges.append((a, b, rng.randrange(1, 7), rng.randrange(4), rng.randrange(3)))
        yield [
            n,
            1 + (k + 2) % 6,
            0 if k < 4 else k % 3,
            0 if k < 4 else 1 + k % 2,
            k + 3,
            *[v for e in edges for v in e],
        ]


def oracle(row):
    n, b, permit, rebate, penalty = row[:5]
    edges = list(zip(*[iter(row[5:])] * 5))

    def visit(path, left, used, t):
        u = path[-1]
        if u == n - 1:
            return (t, b - left, len(path), path)
        out = []
        for a, v, d, f, p in edges:
            if a != u or v in path or p & ~permit:
                continue
            for cut in (False, True):
                if cut and (used or not rebate):
                    continue
                cost = max(0, f - rebate * cut)
                if cost <= left:
                    z = visit(path + [v], left - cost, used or cut, t + d + penalty * cut)
                    if z:
                        out.append(z)
        return min(out, default=None)

    ans = visit([0], b, False, 0)
    return [ans[0], ans[1], *ans[3]] if ans else [-1]


SPEC = """
Write Row route(const Row&). The row starts [nodeCount,budget,permitBits,
couponDiscount,couponTime] then directed [from,to,time,fare,requiredBits] edges.
Start at 0, reach nodeCount-1. All required bits must be held. At most once,
when discount>0, reduce an edge fare by discount (floor 0) and add couponTime.
Never exceed budget. Minimize total time, then fare paid, then edge count,
then the lexicographic node sequence. Return [time,paid,...nodes] or [-1].
Parallel edges and cycles are legal. Times positive, fares nonnegative,
2..12 nodes, up to 60 edges, budget<=32, all other numbers 0..100.
"""
HEAD = """#pragma once
#include "types.hpp"
#include <queue>
#include <map>
#include <tuple>
#include <algorithm>
using Label=std::tuple<int,int,int,Row,bool>;
inline Row route(const Row& r){
    int n=r[0],b=r[1],perm=r[2],d=r[3],lag=r[4];
"""
REF = HEAD + """
    std::priority_queue<Label,std::vector<Label>,std::greater<Label>> heap;
    std::map<std::tuple<int,int,bool>,bool> seen;
    heap.emplace(0,0,1,Row{0},false);
    while(!heap.empty()){
        auto [t,paid,h,path,used]=heap.top(); heap.pop();
        int u=path.back();
        if(u==n-1){path.insert(path.begin(),{double(t),double(paid)});return path;}
        if(!seen.emplace(std::tuple{u,paid,used},true).second)continue;
        for(size_t j=5;j<r.size();j+=5){
            if(r[j]!=u || (int(r[j+4])&~perm))continue;
            for(int c=0;c<=int(!used && d>0);++c){
                int f=paid+std::max(0,int(r[j+3])-c*d);
                if(f>b)continue;
                Row p=path;p.push_back(r[j+1]);
                heap.emplace(t+r[j+2]+c*lag,f,h+1,p,used||c);
            }
        }
    }
    return {-1};
}
"""
ALT = HEAD + """
    using Key=std::tuple<int,int,bool>;
    std::map<Key,Label> states;
    states[{0,0,false}]={0,0,1,{0},false};
    for(int i=1;i<n;++i){
        auto prev=states;
        for(auto& [key,v]:prev){
            auto [u,paid,used]=key;
            for(size_t j=5;j<r.size();j+=5)if(u==r[j]&&(int(r[j+4])|perm)==perm){
                for(int c:{0,1}){
                    if(c&&(used||!d))continue;
                    int f=paid+std::max(0,int(r[j+3])-d*c);
                    if(f>b)continue;
                    auto p=std::get<3>(v);p.push_back(r[j+1]);
                    Key z{int(r[j+1]),f,used||c};
                    Label next{int(std::get<0>(v)+r[j+2])+c*lag,f,int(p.size()),p,used||c};
                    if(!states.count(z)||next<states[z])states[z]=next;
                }
            }
        }
    }
    Label best{100000,0,0,{},false};
    for(auto& [key,v]:states)if(std::get<0>(key)==n-1)best=std::min(best,v);
    auto [t,f,h,p,u]=best;
    if(!h)return {-1};
    p.insert(p.begin(),{double(t),double(f)});return p;
}
"""
START = HEAD + """
    for(size_t j=5;j<r.size();j+=5)
        if(r[j]==0&&r[j+1]==n-1&&r[j+3]<=b)return {r[j+2],r[j+3],0,r[j+1]};
    return {-1};
}
"""


def build():
    return problem(
        "CP-060",
        "Optimal routing under resource constraints",
        SPEC,
        cases(),
        oracle,
        '#include "engine.hpp"\nRow solve(const Row& r){return route(r);}',
        REF,
        ALT,
        START,
        {
            "access": ("int(r[j+4])&~perm", "0"),
            "discount": ("!used && d>0", "false"),
            "labels": ("std::tuple{u,paid,used}", "std::tuple{u,0,used}"),
        },
    )
