"""Earliest-arrival routing across phased periodic links."""
from controller.challenge.policies import build_pair


def records():
    for k in range(28):
        if k == 26:
            chain = [5, 0, 0, 64, 63]
            for u in range(4):
                chain.extend([u, u+1, 64, 63-u, 64])
            yield chain
            continue
        t = 10+k
        period = 5+k % 3
        phase = t % period
        test = t if k % 5 == 0 else t+1
        edges = [(0, 1, period, phase, 2), (1, 2, 1, 0, 1)]
        if k % 5:
            edges = [(1, 3, 5, (t+1) % 5, 2), (3, 4, 1, 0, 3),
                     (2, 1, 1, 0, 1), (0, 1, period, phase, 12),
                     (0, 2, 2, t % 2, 1), (3, 0, 1, 0, 1)] + edges
        if k >= 8 and k % 5:
            from random import Random
            rng = Random(189+k)
            for _ in range(k):
                p = rng.randint(1, 8)
                edges.append((rng.randrange(6), rng.randrange(6), p, rng.randrange(p), rng.randint(1, 12)))
            rng.shuffle(edges)
        yield [6, t, test, period, phase] + [v for edge in edges for v in edge]


def oracle(a):
    n, start, test, period, phase = a[:5]
    best = [start]+[-1]*(n-1)
    # Waiting never hurts feasibility, so a fastest simple route suffices.
    # Each link costs at most p-1 ticks waiting plus its traversal time.
    horizon = (n-1)*max((p-1+d for p, d in zip(a[7::5], a[9::5])), default=0)
    for time in range(start, start+horizon+1):
        for u, v, p, f, d in zip(*(a[i::5] for i in range(5, 10))):
            if 0 <= best[u] <= time and time % p == f and (best[v] < 0 or time+d < best[v]):
                best[v] = time+d
    return [test+(phase-test) % period, *best]


API = "int depart(int time,int period,int phase);"
POLICY = """
int depart(int t,int p,int f) { return t+(f+p-t%p)%p; }
Row probe(const Row& a) { return {double(depart(a[2],a[3],a[4]))}; }
"""
REPLAY = """
#include <algorithm>
Row replay(const Row& a) {
    int n=a[0];
    Row best(n,-1);
    best[0]=a[1];
    for(int pass=1;pass<n;++pass) {
        for(std::size_t i=5;i<a.size();i+=5) {
            int u=a[i], v=a[i+1];
            if(best[u]<0) continue;
            int arrival=depart(best[u],a[i+2],a[i+3])+a[i+4];
            if(best[v]<0 || arrival<best[v]) best[v]=arrival;
        }
    }
    return best;
}
"""


STARTER = """
Row replay(const Row& a) {
    Row best(int(a[0]),-1);
    best[0]=a[1];
    for(std::size_t i=5;i<a.size();i+=5) {
        int u=a[i], v=a[i+1];
        if(best[u]>=0) best[v]=depart(best[u],a[i+2],a[i+3])+a[i+4];
    }
    return best;
}
"""


def build():
    return build_pair("CP-043", "Earliest delivery on periodic transport links", """
    Header [node count,start,test,period,phase]. depart(t,p,f) returns the first
    integer time >= t with remainder f modulo p. probe returns [depart(test,
    period,phase)]. replay receives the whole row. Remaining tuples are directed
    links (from,to,p,f,travel). A message starts at node 0 at start. Waiting is
    allowed and transfers at exact arrival are valid. Return the earliest arrival
    at each node in ID order including the source, -1 if unreachable. Links may be
    parallel, cyclic or out of order. 1..16 nodes numbered from 0, 1<=p,travel<=64,
    0<=f<p, 0<=start,test<=10000. No dependence on previous calls.
    """, records(), oracle, API, POLICY, REPLAY,
                      (POLICY.replace("return t+(f+p-t%p)%p;", "while(t%p!=f) ++t; return t;"),
                       REPLAY.replace("std::size_t i=5;i<a.size();i+=5", "int i=int(a.size())-5;i>=5;i-=5")),
                      ("t+(f+p-t%p)%p", "t"), ("pass<n", "pass<2"),
                      (" || arrival<best[v]", ""), STARTER)
