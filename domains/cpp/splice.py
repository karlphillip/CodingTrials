from controller.collection_tasks import problem


def cases():
    for k in range(28):
        n = 6 + k % 6
        start = k % 3
        yield [
            k + 1,
            n,
            start,
            1 if k % 8 == 0 else 1 + k % 3,
            int(k >= 4 and k % 2),
            (n if k % 4 in (0, 3) else start + 1),
            int(k >= 4 and k % 3 == 2),
            1 + k % 3,
        ]


def oracle(row):
    x, n, i, count, same, j, erase, duplicates = row
    a = list(range(n))
    b = list(range(n, 2 * n))
    dest = a if same else b
    if not (same and i <= j <= i + count):
        before = dest[j] if j < n else None
        chunk = a[i : i + count]
        del a[i : i + count]
        pos = dest.index(before) if before is not None else len(dest)
        dest[pos:pos] = chunk
    if erase:
        dest.remove(i)
    return [1, *[x + v for v in a], -1, *[x + v for v in b]]


SPEC = """
Implement transfer(List& a,List& b,int i,int count,int j,bool erase).
Move the range [i,i+count) of a before ORIGINAL position j of b, preserving
order. A self-transfer with j in [i,i+count] is a no-op. Then, even after
a no-op, if erase is true erase the originally first transferred node using
its retained iterator. Positions are valid and count is positive. No allocation,
copying or moving records. All other iterators and addresses must stay valid.
Equal keys are distinct records. Return the iterator to the first moved node,
or its successor after erasure, possibly the destination end.
"""
API = """#pragma once
#include <list>
struct Item {
    int key,id;
    inline static int destroyed=0;
    Item(int k,int i):key(k),id(i){}
    ~Item(){++destroyed;}
    Item(const Item&)=delete;
};
using List=std::list<Item>;
"""
PROBE = """#include "engine.hpp"
#include <iterator>
Row solve(const Row& r){
    const int x=r[0],n=r[1],i=r[2],count=r[3],j=r[5];
    List a,b;
    std::vector<List::iterator> handles;
    std::vector<Item*> addr;
    for(int k=0;k<2*n;++k){
        auto& dst=k<n?a:b;
        dst.emplace_back(k%int(r[7]),k+x);
        handles.push_back(std::prev(dst.end()));
        addr.push_back(&dst.back());
    }
    List& dst=r[4]?a:b;
    auto old=handles[i];
    Item::destroyed=0;
    auto ret=transfer(a,dst,i,count,j,r[6]);
    bool ok=Item::destroyed==int(r[6]);
    for(auto& list:{&a,&b}) for(auto& node:*list){
        int k=node.id-x;
        if(k<0||k>=2*n||addr[k]!=&node||node.key!=k%int(r[7]))return {-2};
        ok &= &*handles[k]==&node;
    }
    if(!r[6])ok &= old==ret;
    else {
        int pos=r[4]?(j<i?j:std::max(i,j-count)):j;
        ok &= pos<=int(dst.size()) && ret==std::next(dst.begin(),pos);
    }
    Row trace{double(ok)};
    for(auto& e:a)trace.push_back(e.id);
    trace.push_back(-1);
    for(auto& e:b)trace.push_back(e.id);
    return trace;
}
"""
HEAD = """#pragma once
#include "item.hpp"
#include <iterator>
#include <algorithm>
inline List::iterator transfer(List& a,List& b,int i,int n,int j,bool erase){
    auto first=std::next(a.begin(),i);
    auto last=std::next(first,n);
    auto pos=std::next(b.begin(),j);
"""
REF = HEAD + """
    if(&a!=&b || j<i || j>i+n)b.splice(pos,a,first,last);
    if(erase)return b.erase(first);
    return first;
}
"""
ALT = HEAD + """
    if(&a!=&b || !(j>=i && j<=i+n)){
        auto cursor=first;
        while(cursor!=last){auto node=cursor++; b.splice(pos,a,node);}
    }
    auto result=first;
    if(erase)b.erase(result++);
    return result;
}
"""
START = HEAD + """
    if(&a!=&b)b.splice(pos,a,first);
    return first;
}
"""


def build():
    return problem(
        "CP-054",
        "Stable iterators across container mutations",
        SPEC,
        cases(),
        oracle,
        PROBE,
        REF,
        ALT,
        START,
        {
            "internal": ("if(&a!=&b || j<i || j>i+n)", "if(&a!=&b)"),
            "retained": ("if(erase)return", "if(false)return"),
            "successor": ("return b.erase(first);", "{b.erase(first);return b.end();}"),
        },
        files={"item.hpp": API},
    )
