from controller.collection_tasks import graphics


from random import Random


def cases():
    for k in range(28):
        rnd = Random(601 + k)
        rows = [[0, 0, 1, 1], [1, 0, 1, 0]]
        if k % 7 == 0:
            rows[1][2] = 2
        for j in range(2 + k % 6):
            rows.append([j % 2, rnd.randrange(2), 1 << rnd.randrange(3), rnd.randrange(2)])
        if k < 4 or k % 7 == 0:
            for a in rows:
                a[0] = 0
        if k >= 4:
            rows.extend(
                [[0, 1, 3, 0], [1, 1, 2, 1], [0, 0, 5, 0], [1, 0, 4, 0], [0, 0, 4, 1]][
                    : 0 if k % 7 == 0 else 1 + k % 5
                ]
            )
        yield [k + 1, *[x for a in rows for x in a]]


def oracle(row):
    ops = list(zip(*[iter(row[1:])] * 4))
    n = len(ops)
    # Construct transitive reachability in authored order. A conflicting pair
    # requires a direct wait iff no intervening causality chain covers it.
    need = []
    for j, (q, r, a, w) in enumerate(ops):
        need.append(
            {i for i, (p, s, b, v) in enumerate(ops[:j]) if p == q or r == s and a & b and (w or v)}
        )
    for j in range(n):
        for i in list(need[j]):
            need[j].update(need[i])
    waits = []
    for j, before in enumerate(need):
        for i in sorted(before):
            if ops[i][0] != ops[j][0] and not any(i in need[h] for h in before):
                waits.extend([i, j])
    return [len(waits) // 2, *waits]


SPEC = """
Row [firstTimelineValue, then (queue,allocation,mipMask,writeBit) tuples].
Compile a minimum set of cross-queue timeline waits. Operations have 0-based
global indices, in intended serial order. Each of two queues preserves its
own order. Two operations conflict iff the backing allocation matches,
their masks intersect and either writes. Each conflict must retain serial
order in every possible interleaving. Each wait [i,j] must be a direct
cross-queue conflicting pair i<j, with i signaling firstTimelineValue+i.
Waits are transitive through both queue orders. Return [waitCount, i,j,...]
using operation indices sorted by j then i. Up to 48 operations per row.
"""
REF = """
    int n=(r.size()-1)/4;
    unsigned long long reach[48]{};
    Row result{0};
    for(int j=0;j<n;++j){
        auto b=&r[1+4*j];
        for(int i=j-1;i>=0;--i){
            auto a=&r[1+4*i];
            if(reach[j]>>i&1)continue;
            if(a[0]!=b[0]){
                if(a[1]!=b[1]||!(int(a[2])&int(b[2]))||(!a[3]&&!b[3]))continue;
                result.insert(result.end(),{double(i),double(j)});
                ++result[0];
            }
            reach[j]|=reach[i]|(1ULL<<i);
        }
    }
    return result;
"""
ALT = """
    int n=(r.size()-1)/4;
    bool e[48][48]{};
    for(int a=0;a<n;++a)for(int b=a+1;b<n;++b){
        int i=1+4*a,j=1+4*b;
        e[a][b]=r[i]==r[j] || (r[i+1]==r[j+1]&&(int(r[i+2])&int(r[j+2]))&&(r[i+3]||r[j+3]));
    }
    for(int k=0;k<n;++k)for(int i=0;i<k;++i)for(int j=k+1;j<n;++j)e[i][j]|=e[i][k]&&e[k][j];
    Row out{0};
    for(int j=1;j<n;++j)for(int i=0;i<j;++i)if(e[i][j]&&r[i*4+1]!=r[j*4+1]){
        bool implied=false;
        for(int k=i+1;k<j;++k)implied|=e[i][k]&&e[k][j];
        if(!implied){++out[0];out.push_back(i);out.push_back(j);}
    }
    return out;
"""
START = """
    Row out{0};
    for(int j=5;j<int(r.size());j+=4)
        if(r[j]!=r[j-4]&&r[j+1]==r[j-3]&&r[j+2]==r[j-2]&&r[j-1]){
            ++out[0];out.push_back((j-5)/4);out.push_back((j-1)/4);
        }
    return out;
"""


def build():
    return graphics(
        "CG-060",
        "Cross-queue resource barriers",
        SPEC,
        cases(),
        oracle,
        REF,
        ALT,
        START.replace("r[j]!=r[j-4]", "r[j]==r[j-4]"),
        {
            "alias": ("!(int(a[2])&int(b[2]))", "a[2]!=b[2]"),
            "war": ("(!a[3]&&!b[3])", "!a[3]"),
            "transitivity": ("reach[i]|(1ULL<<i)", "(1ULL<<i)"),
        },
    )
