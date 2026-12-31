from controller.collection_tasks import problem


def cases():
    for k in range(28):
        yield [
            10 + k,
            1 + k % 3,
            1 if k % 7 == 0 else 3 + k % 8,
            1 if k < 4 else 1 + k % 4,
            0 if k < 4 else k % 3,
            k % 2,
            1 + k % 4,
        ]


def oracle(row):
    v, s, w, p, op, invalid, n = row
    return [1, 1, 1, 1, 1, v + w - 1, 1, 1, 1, 1]


SPEC = """
Implement Pool. publish(slot, shared_ptr<const Image>) atomically replaces one slot.
Return a per-slot version starting at 1, increasing on every success even after
retire. Null input returns 0 without consuming a version or changing a slot.
pin(slot,version,x) returns an aliasing shared_ptr<const int> to pixel x of that
live image (stride is measured in ints), or empty for a stale version, absent
slot or invalid index. retire(slot,version) removes only that live version once.
All operations are thread safe. No pixel copies or hidden strong references.
Old pins keep the original image alive across replacement, retirement and pool
destruction. A pinned reader must never stall writers. Slots are nonnegative.
Input is [base,slot,width,stride,action,invalid,readers]. The consumer checks
identity, invalid bounds, version reuse, publication while readers are parked,
and release after the last thread discards its pin.
"""
API = """#pragma once
#include <memory>
#include <vector>
struct Image {
    int width, stride;
    std::vector<int> data;
    Image(int v,int n,int p):width(n),stride(p),data(n*p,-77){
        for(int i=0;i<n;++i) data[i*p]=v+i;
    }
};
using Frame=std::shared_ptr<const Image>;
using Pin=std::shared_ptr<const int>;
"""

PROBE = """#include "engine.hpp"
#include <thread>
#include <latch>
#include <barrier>
#include <atomic>
Row solve(const Row& r){
    const int v=r[0],s=r[1],w=r[2],p=r[3],op=r[4],n=r[6];
    auto pool=std::make_unique<Pool>();
    auto frame=std::make_shared<Image>(v,w,p);
    std::weak_ptr<const Image> weak=frame;
    auto raw=frame->data.data()+(w-1)*p;
    auto gen=pool->publish(s,std::move(frame));
    auto other=pool->publish(s+9,std::make_shared<Image>(90,1,1));
    Row out{double(gen==1 && other==1),double(!pool->pin(s,gen,-1)&&!pool->pin(s,gen,w))};
    std::barrier start(n+1);
    std::latch ready(n),release(1);
    std::atomic<int> valid{0},read{0};
    std::vector<std::jthread> threads;
    for(int i=0;i<n;++i) threads.emplace_back([&]{
        start.arrive_and_wait();
        auto a=pool->pin(s,gen,w-1);
        if(a && a.get()==raw && !weak.owner_before(a) && !a.owner_before(weak)) ++valid;
        ready.count_down();
        release.wait();
        if(a && *a==v+w-1) ++read;
    });
    start.arrive_and_wait();
    bool ok=true;
    for(int j=0;j<20;++j) ok &= pool->publish(s+1,std::make_shared<Image>(j,w,p))==unsigned(j+1);
    ready.wait();
    if(r[5]) ok &= !pool->publish(s,{});
    out.push_back(ok && !pool->retire(s,gen+1));
    auto a=pool->pin(s,gen,w-1);
    out.push_back(a && a.get()==raw);
    out.push_back(valid.load()==n);
    out.push_back(a?*a:-1); a.reset();
    if(op==1) ok &= pool->retire(s,gen) && !pool->retire(s,gen) && !pool->pin(s,gen,0);
    if(op){
        auto next=pool->publish(s,std::make_shared<Image>(v+90,w,p));
        auto b=pool->pin(s,next,0);
        ok &= next==gen+1 && b && *b==v+90 && !pool->pin(s,gen,0);
    }
    out.push_back(ok && bool(pool->pin(s+9,other,0)));
    pool.reset();
    out.push_back(weak.use_count()==n);
    release.count_down();
    threads.clear();
    out.push_back(read.load()==n);
    out.push_back(weak.expired());
    return out;
}
"""
REF = """#pragma once
#include "image.hpp"
#include <map>
#include <mutex>
class Pool {
    std::mutex m;
    struct Slot { unsigned version=0; Frame frame; };
    std::map<int,Slot> slots;
public:
    unsigned publish(int i,Frame f){
        if(!f) return 0;
        std::lock_guard lock(m);
        auto& s=slots[i];
        s.frame=std::move(f);
        return ++s.version;
    }
    Pin pin(int i,unsigned v,int x){
        std::lock_guard lock(m);
        auto& s=slots[i];
        auto& f=s.frame;
        if(!f || v!=s.version || x<0 || x>=f->width) return {};
        return {f,&f->data[x*f->stride]};
    }
    bool retire(int i,unsigned v){
        std::lock_guard lock(m);
        auto& s=slots[i];
        if(!s.frame || v!=s.version) return false;
        s.frame.reset();
        return true;
    }
};
"""
ALT = """#pragma once
#include "image.hpp"
#include <unordered_map>
#include <shared_mutex>
#include <mutex>
class Pool {
    std::shared_mutex mutex;
    std::unordered_map<int,unsigned> epoch;
    std::unordered_map<int,Frame> active;
public:
    unsigned publish(int k,Frame f){
        if(!f) return 0;
        std::unique_lock lock(mutex);
        active.insert_or_assign(k,std::move(f));
        return ++epoch[k];
    }
    Pin pin(int k,unsigned version,int x){
        std::shared_lock lock(mutex);
        if(!active.contains(k)||epoch.at(k)!=version) return {};
        Frame f=active.at(k);
        if(unsigned(x)>=unsigned(f->width)) return {};
        auto ptr=f->data.data()+f->stride*x;
        return Pin(std::move(f),ptr);
    }
    bool retire(int k,unsigned v){
        std::unique_lock lock(mutex);
        return active.contains(k) && epoch.at(k)==v && active.erase(k);
    }
};
"""
START = """#pragma once
#include "image.hpp"
#include <map>
#include <mutex>
class Pool {
    std::mutex m;
    std::map<int,Frame> images;
    std::map<int,unsigned> versions;
public:
    unsigned publish(int k,Frame f){
        if(!f)return 0;
        std::lock_guard lock(m);
        images[k]=f;
        return ++versions[k];
    }
    Pin pin(int k,unsigned v,int x){
        std::lock_guard lock(m);
        auto f=images[k];
        if(!f||v!=versions[k]||x!=0)return {};
        return {f,f->data.data()};
    }
    bool retire(int,unsigned){return false;}
};
"""


def build():
    return problem(
        "CP-053",
        "Concurrent image buffer pool",
        SPEC,
        cases(),
        oracle,
        PROBE,
        REF,
        ALT,
        START,
        {
            "pitch": ("x*f->stride", "x"),
            "recycle": ("s.frame.reset();", "s.frame.reset(); s.version=0;"),
            "stale": ("v!=s.version || x<0", "x<0"),
        },
        files={"image.hpp": API},
    )
