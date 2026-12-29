"""CP-032. Transactional replacement of raw, over-aligned, nonmovable buffers."""

from controller.challenge import project, variant


def cases():
    for k in range(28):
        n = 1+k % 6
        m = 1+k % 8
        yield [n, m, [-1, 0, m-1, m//2, -2][k % 5], k % 5, k+1]


def oracle(row):
    n, m, fail, retry, seed = row
    events = []
    def values(n, start):
        return list(range(start, start+n))
    first = values(n, seed)
    second = values(m, seed+100)
    third = values(retry, seed+200)
    if fail == -1:
        events.extend(reversed(first))
        active = second
    else:
        events.extend(reversed(second[:max(0, fail)]))
        active = first
    summary = [int(fail != -1), len(active), sum(active), 1, 1, 0]
    events.extend(reversed(active))
    events.extend(reversed(third))
    return summary+[len(third), sum(third), int(retry > 0), 0, 0, 2+int(retry > 0), *events]


SPEC = """
Implement Batch::replace in engine.hpp. The locked types describe a frame pool of
immovable, over-aligned objects. Use Pool::get(n) once for n>0 and never for zero.
No other storage allocations. Construct n contiguous Frame objects in increasing
index order, passing the pool and start+i. Do not copy or move frames. Every
successful construction needs exactly one destructor, in reverse order within each
batch. Release its raw block with Pool::give only after all its objects are gone.

On success retire the previous batch and publish the new one. On allocation or
construction failure propagate the original exception, destroy just the completed
prefix of the new batch, free its block and preserve the original pointer, size
and contents. Replacing with an empty batch clears it. The batch is reusable.
The locked consumer injects failure at a chosen constructor or during allocation,
inspects the surviving batch, retries, and checks the complete destruction trace.
"""

POOL = r"""#pragma once
#include "types.hpp"
#include <memory>
#include <new>
struct Pool;
struct alignas(64) Frame {
    Pool& pool;
    int id;
    Frame(Pool& p,int v);
    Frame(const Frame&)=delete;
    ~Frame();
};
struct Pool {
    int calls=0, blocks=0, live=0, fail=-1;
    bool reject=false;
    Row drops;
    Frame* get(int n) {
        ++calls;
        if(reject) throw std::bad_alloc{};
        auto p=std::allocator<Frame>{}.allocate(n);
        ++blocks;
        return p;
    }
    void give(Frame* p,int n) noexcept {
        --blocks;
        std::allocator<Frame>{}.deallocate(p,n);
    }
};
inline Frame::Frame(Pool& p,int v):pool(p),id(v){
    if(id==pool.fail) throw id;
    ++pool.live;
}
inline Frame::~Frame(){ --pool.live; pool.drops.push_back(id); }
struct Batch {
    Pool& pool;
    Frame* data=nullptr;
    int size=0;
    explicit Batch(Pool& p):pool(p){}
    Batch(const Batch&)=delete;
    void replace(int n,int start);
    void clear() noexcept {
        for(int i=size;i>0;--i) std::destroy_at(data+i-1);
        if(data) pool.give(data,size);
        data=nullptr; size=0;
    }
    ~Batch(){ clear(); }
};
"""
CONSUMER = r"""
#include "pool.hpp"
#include "engine.hpp"
Row solve(const Row& r){
    int n=r[0], m=r[1], fail=r[2], retry=r[3], seed=r[4];
    Pool p;
    p.drops.reserve(64);
    Row out;
    {
        Batch b(p);
        auto sum=[&]{int s=0; for(int i=0;i<b.size;i++) s+=b.data[i].id; return s;};
        b.replace(n,seed);
        auto prior=b.data;
        p.fail=fail>=0 ? seed+100+fail : -1;
        p.reject=fail==-2;
        int caught=0;
        try { b.replace(m,seed+100); }
        catch(int id) { caught=id==p.fail ? 1 : 2; }
        catch(const std::bad_alloc&) { caught=p.reject ? 1 : 2; }
        catch(...) { caught=2; }
        out={double(caught),double(b.size),double(sum()),double(fail==-1 || prior==b.data),
             double(p.blocks),double(p.live-b.size)};
        p.reject=false; p.fail=-1;
        b.replace(retry,seed+200);
        out.insert(out.end(),{double(b.size),double(sum()),double(p.blocks)});
    }
    out.insert(out.end(),{double(p.live),double(p.blocks),double(p.calls)});
    out.insert(out.end(),p.drops.begin(),p.drops.end());
    return out;
}
"""

HEAD = """#pragma once
#include "pool.hpp"
inline void Batch::replace(int n,int start) {
"""
GOOD = HEAD + """    Frame* next=n ? pool.get(n) : nullptr;
    int built=0;
    try {
        for(;built<n;++built) std::construct_at(next+built,pool,start+built);
    } catch(...) {
        while(built) std::destroy_at(next+ --built);
        pool.give(next,n);
        throw;
    }
    clear();
    data=next; size=n;
}
"""

OTHER = HEAD + """    struct Staging {
        Pool& p;
        int capacity;
        Frame* ptr;
        int used=0;
        ~Staging(){
            if(!ptr) return;
            for(int j=used;j>0;--j) ptr[j-1].~Frame();
            p.give(ptr,capacity);
        }
    } stage{pool,n,n?pool.get(n):nullptr};
    while(stage.used<n){
        new(stage.ptr+stage.used) Frame(pool,start+stage.used);
        ++stage.used;
    }
    std::swap(stage.ptr,data);
    stage.capacity=stage.used=size;
    size=n;
}
"""


def build():
    return project("CP-032", "Roll back a partially constructed frame batch", SPEC, cases(), oracle,
                   CONSUMER, GOOD, OTHER, variant(GOOD, ("    clear();\n", ""),
                                                 ("while(built) std::destroy_at(next+ --built);",
                                                  "for(int j=0;j<built;j++) std::destroy_at(next+j);"),
                                                 ("Frame* next=", "clear();\n    Frame* next=")), {
                       "forward_rollback": variant(GOOD, ("while(built) std::destroy_at(next+ --built);",
                                                          "for(int j=0;j<built;j++) std::destroy_at(next+j);")),
                       "swallow": variant(GOOD, ("throw;", "return;")),
                       "retain_empty": variant(GOOD, ("Frame* next=", "if(!n) return;\n    Frame* next=")),
                   }, files={"pool.hpp": POOL})
