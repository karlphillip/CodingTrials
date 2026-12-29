"""Copy-on-write transaction snapshots with durable commit boundaries."""
from controller.challenge.policies import build_pair


def records():
    for k in range(28):
        ops = [(1, 1, k+1), (2, 0, 0), (1, 2, 10), (3, 0, 0), (5, 0, 0)]
        if k % 4:
            ops += [(2, 0, 0), (1, 1, -3), (2, 0, 0), (1, 2, 25), (5, 0, 0),
                    (4, 0, 0), (3, 0, 0), (1, 3, 7), (6, 0, 0), (4, 0, 0)]
        if k >= 8 and k % 4:
            from random import Random
            rng = Random(781+k)
            for _ in range(k*2):
                op = rng.choice([1, 1, 1, 2, 2, 3, 4, 5, 6])
                ops.append((op, rng.randint(1, 3), rng.randint(-200, 200)) if op == 1 else (op, 0, 0))
        yield [0 if k in (3, 8, 24) else k+1, 3 if k % 4 else 0] + [v for op in ops for v in op]


def oracle(a):
    out = [int(a[0] > 0 and a[1] == 0)]
    durable, frames = [0]*4, [[0]*4]
    for op, key, z in zip(a[2::3], a[3::3], a[4::3]):
        if op == 1:
            frames[-1][key] += z
        if op == 2:
            frames.append(frames[-1].copy())
        if op in (3, 4) and len(frames) > 1:
            child = frames.pop()
            if op == 3:
                frames[-1] = child
        if op == 5 and len(frames) == 1:
            durable = frames[0].copy()
        if op == 6:
            frames = [durable.copy()]
        out.extend([len(frames)-1, sum(frames[-1]), sum(durable), *frames[-1][1:]])
    return out


API = "bool flushable(int dirty,int depth);"
POLICY = """
bool flushable(int dirty,int depth) { return dirty>0 && depth==0; }
Row probe(const Row& a) { return {double(flushable(a[0],a[1]))}; }
"""
REPLAY = """
#include <array>
#include <numeric>
using Page=std::array<int,4>;
Row replay(const Row& a) {
    Page disk{}, live{};
    std::vector<Page> undo;
    Row out;
    for(std::size_t i=2;i<a.size();i+=3) {
        int op=a[i];
        if(op==1) live[int(a[i+1])]+=a[i+2];
        if(op==2) undo.push_back(live);
        if((op==3 || op==4) && !undo.empty()) {
            if(op==4) live=undo.back();
            undo.pop_back();
        }
        if(op==5 && flushable(live!=disk,undo.size())) disk=live;
        if(op==6) { undo.clear(); live=disk; }
        out.push_back(undo.size());
        for(auto page:{live,disk}) out.push_back(std::accumulate(page.begin(),page.end(),0));
        out.insert(out.end(),live.begin()+1,live.end());
    }
    return out;
}
"""


STARTER = """
#include <array>
Row replay(const Row& a) {
    std::array<int,4> live{}, snapshot{}, disk{};
    bool open=false;
    Row out;
    for(std::size_t i=2;i<a.size();i+=3) {
        int op=a[i];
        if(op==1) live[int(a[i+1])]+=a[i+2];
        if(op==2) { snapshot=live; open=true; }
        if(op==4 && open) live=snapshot;
        if(op==3 || op==4) open=false;
        if(op==5) disk=live;
        if(op==6) live=disk;
        out.push_back(open);
        for(auto v:{live,disk}) out.push_back(v[1]+v[2]+v[3]);
        out.insert(out.end(),live.begin()+1,live.end());
    }
    return out;
}
"""


def build():
    return build_pair("CP-044", "Recover nested savepoints after a crash", """
    Header [dirtyCount,depth] contains two nonnegative counts ONLY for probe. Return [1] iff flushable
    (positive dirty count at depth zero), otherwise [0]. replay independently
    starts with three zero balances both live and on disk. Consume remaining
    (op,key,delta) triples. 1 adds signed delta to live key 1..3. 2 opens a
    nested savepoint. 3 commits the innermost into its parent, 4 rolls it back.
    Ignore 3/4 at depth zero. 5 flushes live to disk only at depth zero.
    6 simulates a crash, dropping every savepoint and restoring disk to live.
    Unused operands are zero. Append [depth,sum live,sum disk,live1,live2,live3]
    after every command. At most 100 commands, |delta| <=1000.
    """, records(), oracle, API, POLICY, REPLAY,
                      (POLICY.replace("dirty>0 && depth==0", "depth ? false : dirty!=0"),
                       REPLAY.replace("std::accumulate(page.begin(),page.end(),0)",
                                      "page[1]+page[2]+page[3]")),
                      (" && depth==0", ""), ("if(op==4)", "if(op==4 && undo.size()==1)"),
                      ("live=disk;", "live={};"), STARTER)
