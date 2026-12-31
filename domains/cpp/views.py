from controller.collection_tasks import problem


def cases():
    for k in range(28):
        yield [
            k + 1,
            0 if k < 4 else k % 3,
            1 if k < 4 else k % 5 + 1,
            2 + k % 4,
            int(k >= 4 and k % 2),
            0 if k % 7 == 0 else 8 + k % 9,
        ]


def oracle(row):
    x, skip, step, limit, reverse, n = row
    vals = [x + i * step for i in range(n)]

    def read():
        a = [(v + step) * v for v in (vals[::-1] if reverse else vals) if v % 3]
        return a[skip : skip + limit]

    a = read()
    vals[:] = [v + 3 for v in vals]
    return [1, *a, -1, *read()]


SPEC = """
Write select(const vector<int>&,int skip,int step,int limit,bool reverse).
Return a lazy C++20 forward range view over the caller's existing vector.
Visit in reverse order when requested. Exclude multiples of three, skip the
first skip ACCEPTED elements, return at most limit values v*(v+step).
No copies of the input or eager scans. Call measure(v,step) exactly once
per dereference, never for discarded items. Parameters outlive no call.
The view must reflect later element changes that preserve divisibility.
Input is [base,skip,step,limit,reverse,n]. The probe counts evaluations.
"""
API = """#pragma once
#include <ranges>
#include <vector>
inline int calls=0;
inline int measure(int v,int step){++calls;return (v+step)*v;}
"""
PROBE = """#include "engine.hpp"
Row solve(const Row& r){
    int step=r[2], n=r[5]; std::vector<int> a;
    for(int i=0;i<n;++i)a.push_back(i*step+r[0]);
    calls=0;
    auto sel=select(a,r[1],step,r[3],r[4]);
    static_assert(std::ranges::view<decltype(sel)> && std::ranges::forward_range<decltype(sel)>);
    Row out{double(calls==0)};
    for(int pass=0;pass<2;++pass){
        if(pass){out.push_back(-1);for(auto& x:a)x+=3;}
        for(int v:sel)out.push_back(v);
    }
    out[0]*=calls==int(out.size())-2;
    return out;
}
"""
HEAD = """#pragma once
#include "metrics.hpp"
inline auto select(const std::vector<int>& a,int skip,int step,int limit,bool reverse){
    namespace v=std::views;
"""
REF = HEAD + """
    return v::iota(0,int(a.size()))
        | v::transform([&a,reverse](int i){return a[reverse?a.size()-1-i:i];})
        | v::filter([](int x){return x%3!=0;})
        | v::drop(skip) | v::take(limit)
        | v::transform([step](int x){return measure(x,step);});
}
"""
ALT = HEAD + """
    auto range=v::iota(0,int(a.size()));
    auto get=[&a,reverse](int i){return reverse?*(a.rbegin()+i):a.at(i);};
    auto ids=v::filter(range,[get](int i){return bool(get(i)%3);});
    return v::transform(v::take(v::drop(ids,skip),limit),[get,step](int i){return measure(get(i),step);});
}
"""
START = HEAD + """
    return a | v::take(limit) | v::transform([step](int v){return measure(v,step);});
}
"""


def build():
    return problem(
        "CP-059",
        "Lazy range-processing pipeline",
        SPEC,
        cases(),
        oracle,
        PROBE,
        REF,
        ALT,
        START,
        {
            "reverse": ("reverse?a.size()-1-i:i", "i"),
            "skip": ("v::drop(skip)", "v::drop(0)"),
            "capture": ("measure(x,step)", "measure(x,1)"),
        },
        files={"metrics.hpp": API},
    )
