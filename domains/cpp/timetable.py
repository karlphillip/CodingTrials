"""Periodic routes, a finite fare budget, and one optional express pass."""
from heapq import heappop, heappush
from random import Random

from controller.challenge import project, variant


def cases():
    for k in range(28):
        rng = Random(313+k)
        n = 5+k//2
        row = [n, k+1, 2*k%19]
        for j in range(3*n):
            u = j % n
            v = (u+1) % n if j < n else rng.randrange(n)
            period = rng.randrange(2, 15)
            row += [u, v, period, rng.randrange(period), rng.randrange(1, 10), rng.randrange(6)]
        yield row


def oracle(row):
    n, budget, start = row[:3]
    heap = [(start, 0, 0, 0)]
    visited = set()
    while heap:
        time, paid, used, node = heappop(heap)
        if node == n-1:
            return [time, paid, used]
        if (paid, used, node) in visited:
            continue
        visited.add((paid, used, node))
        for u, v, period, phase, length, cost in zip(*[iter(row[3:])]*6):
            if node == u and paid+cost <= budget:
                wait = (phase-time) % period
                heappush(heap, (time+wait+length, paid+cost, used, v))
                if not used:
                    heappush(heap, (time+length, paid+cost, 1, v))
    return [-1, -1, -1]


HEADER = """#pragma once
#include "types.hpp"
#include <algorithm>
#include <array>
#include <queue>
#include <functional>
"""
REFERENCE = HEADER + """
inline Row route(const Row& r) {
    using State = std::array<int,4>;
    std::priority_queue<State,std::vector<State>,std::greater<State>> q;
    q.push({int(r[2]),0,0,0});
    bool done[20][31][2]{};
    while(!q.empty()) {
        auto [t,paid,used,node]=q.top();
        q.pop();
        if(node==r[0]-1) return {double(t),double(paid),double(used)};
        if(done[node][paid][used]) continue;
        done[node][paid][used]=true;
        for(int i=3;i<int(r.size());i+=6) {
            int amount=paid+int(r[i+5]);
            if(r[i]!=node || amount>r[1]) continue;
            int dest=r[i+1], period=r[i+2], phase=r[i+3], end=t+int(r[i+4]);
            int wait=(phase+period-t%period)%period;
            q.push({end+wait,amount,used,dest});
            if(!used) q.push({end,amount,1,dest});
        }
    }
    return {-1,-1,-1};
}
"""
OTHER = HEADER + """
inline Row route(const Row& r) {
    constexpr int inf=100000;
    int n=r[0], b=r[1], time[20][31][2];
    for(auto& costs:time) for(auto& pair:costs) pair[0]=pair[1]=inf;
    time[0][0][0]=r[2];
    // Waiting is allowed. Removing a cycle can never worsen the optimum.
    for(int pass=1;pass<n;++pass) for(int i=3;i<int(r.size());i+=6) {
        int a=r[i],z=r[i+1],p=r[i+2],s=r[i+3],d=r[i+4],c=r[i+5];
        for(int j=0;j+c<=b;++j) for(int k=0;k<2;++k) {
            int t=time[a][j][k];
            if(t==inf) continue;
            int departure=s+p*std::max(0,(t-s+p-1)/p);
            auto& out=time[z][j+c];
            out[k]=std::min(out[k],departure+d);
            if(!k) out[1]=std::min(out[1],t+d);
        }
    }
    Row result={inf,0,0};
    for(int j=0;j<=b;++j) for(int k=0;k<2;++k)
        if(time[n-1][j][k]<result[0]) result={double(time[n-1][j][k]),double(j),double(k)};
    return result[0]==inf ? Row{-1,-1,-1} : result;
}
"""
START = HEADER + """
inline Row route(const Row& r) {
    int t=r[2], paid=0, node=0;
    for(int i=3;i<int(r.size());i+=6) {
        if(node!=r[i] || paid+r[i+5]>r[1]) continue;
        while(t%int(r[i+2])!=r[i+3]) ++t;
        t+=r[i+4]; paid+=r[i+5]; node=r[i+1];
        if(node==r[0]-1) return {double(t),double(paid),0};
    }
    return {-1,-1,-1};
}
"""


def build():
    edits = {"pass": ("if(!used)", "if(false)"), "fare": ("amount>r[1]", "amount>=r[1]"),
             "departure": ("(phase+period-t%period)%period", "phase+period-t%period")}
    return project("CP-046", "Route periodic transfers with a consumable express pass", """
    Implement route(Row) for [stations,budget,startTime] and a list of directed
    links [from,to,period,phase,duration,fare]. Station IDs are zero-based.
    Begin at station 0. Waiting is free. Departures occur at nonnegative times
    congruent to phase modulo period. An arrival may connect at the same instant.
    Once per journey you MAY skip a wait and depart immediately on one link,
    paying regular fare. Sum of fares must not exceed budget. Return the
    lexicographically least [arrivalTime,totalFare,passUsed] at the final station,
    passUsed 0 or 1. Return [-1,-1,-1] if impossible. All inputs are integers.
    Stations 2..20, budget 0..30, startTime 0..20, up to 60 links, periods and
    durations 1..15, phase in [0,period), fares 0..5. Cycles and parallel links allowed.
    """, cases(), oracle, '#include "engine.hpp"\nRow solve(const Row& r){return route(r);}',
        REFERENCE, OTHER, START, {k: variant(REFERENCE, edit) for k, edit in edits.items()})
