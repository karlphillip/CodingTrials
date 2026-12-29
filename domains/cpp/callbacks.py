"""CP-008. A gated reader pins an old generation while a writer publishes edits."""

from controller.challenge import project, variant


def cases():
    for k in range(28):
        n = 3 + k % 5
        yield [n, k % 4, int(k % 3 != 0), 1+k % n, 2+k % (n-1), k+11]


def oracle(row):
    n, op, edit, old, target, tag = row
    state = {i: tag+i for i in range(1, n+1)}
    first = list(state.values())
    if op in (1, 3):
        del state[old]
    if op in (2, 3):
        state[old] = 100+tag
    if edit:
        state[target] = 200+tag
        state.pop(1, None)
    return [1, *first, -1, int(op != 0 or edit and old in (1, target)), *[state[k] for k in sorted(state)], -2, 1]


SPEC = """
Implement Dispatcher for the render thread. put(id, f) inserts or atomically replaces
a void() listener. erase(id) removes it if present. fire() takes ONE coherent snapshot
of all registered callbacks, then invokes each exactly once in increasing ID order.
Copies of a std::function are allowed. A new publication must never invalidate a
snapshot. A writer must make progress while a callback is paused. Callbacks can call
put and erase on the same dispatcher. Never hold a publication lock across user code.
Objects captured by retired callbacks must be released after the last use, by the
return of the last operation holding a snapshot. All three methods must be thread safe.

The consumer pauses callback 0 using semaphores (no sleeps), optionally erases and/or
replaces a tracked callback, then resumes. Listener 1 may edit the dispatcher during
the first fire. The second fire observes all changes. The trace contains the alive
bit during the pause, first listener values, -1, the expired bit after the join,
second listener values, -2, and the number of tracked destructions after cleanup.
"""

CONSUMER = r"""
#include "types.hpp"
#include "engine.hpp"
#include <atomic>
#include <memory>
#include <semaphore>
#include <thread>
struct Lease {
    std::atomic<int>& count;
    explicit Lease(std::atomic<int>& c): count(c) {}
    ~Lease(){ ++count; }
};
Row solve(const Row& r) {
    int n=r[0], op=r[1], edit=r[2], old=r[3], target=r[4], tag=r[5];
    std::atomic<int> drops{0};
    std::binary_semaphore entered(0), proceed(0);
    Row trace;
    {
        Dispatcher d;
        bool first=true;
        d.put(0,[&] { if(first){entered.release(); proceed.acquire();} });
        std::weak_ptr<Lease> weak;
        for(int i=n;i>=1;--i) {
            std::shared_ptr<Lease> lease;
            if(i==old) { lease=std::make_shared<Lease>(drops); weak=lease; }
            d.put(i,[&,i,lease] {
                trace.push_back(tag+i);
                if(i==1 && first && edit){
                    d.erase(1);
                    d.put(target,[&]{trace.push_back(tag+200);});
                }
            });
        }
        std::thread reader([&]{ d.fire(); });
        entered.acquire();
        if(op&1) d.erase(old);
        if(op&2) d.put(old,[&]{trace.push_back(tag+100);});
        bool held=!weak.expired();
        proceed.release();
        reader.join();
        trace.insert(trace.begin(),held);
        trace.push_back(-1);
        trace.push_back(weak.expired());
        first=false;
        d.fire();
    }
    trace.push_back(-2);
    trace.push_back(drops.load());
    return trace;
}
"""

HEAD = """#pragma once
#include <functional>
#include <map>
#include <mutex>
#include <memory>
#include <vector>
class Dispatcher {
    using Fn=std::function<void()>;
    using Map=std::map<int,Fn>;
    std::mutex guard;
"""
API = """    Map listeners;
public:
    void put(int id, Fn f){
        std::lock_guard lock(guard);
        listeners[id]=std::move(f);
    }
    void erase(int id){
        std::lock_guard lock(guard);
        listeners.erase(id);
    }
"""
FIRE = """    void fire(){
        Map snapshot;
        { std::lock_guard lock(guard); snapshot=listeners; }
        for(auto& [key, fn]: snapshot) fn();
    }
};
"""
START = """    void fire(){
        std::vector<int> ids;
        { std::lock_guard lock(guard); for(auto& kv:listeners) ids.push_back(kv.first); }
        for(int id:ids) {
            Fn f;
            { std::lock_guard lock(guard);
              if(listeners.count(id)) f=listeners.at(id); }
            if(f) f();
        }
    }
};
"""
COW = """    std::shared_ptr<const Map> active=std::make_shared<Map>();
    void publish(int id, Fn f){
        std::shared_ptr<const Map> old;
        std::lock_guard lock(guard);
        auto copy=std::make_shared<Map>(*active);
        if(f) (*copy)[id]=std::move(f);
        else copy->erase(id);
        old=std::move(active);
        active=std::move(copy);
    }
public:
    void put(int id, Fn f){ publish(id,std::move(f)); }
    void erase(int id){ publish(id,{}); }
    void fire(){
        std::shared_ptr<const Map> snapshot;
        {std::lock_guard lock(guard); snapshot=active;}
        for(auto& kv:*snapshot) kv.second();
    }
};
"""


def build():
    good = HEAD+API+FIRE
    return project("CP-008", "Retire callbacks with an in-flight reader", SPEC, cases(), oracle,
                   CONSUMER, good, HEAD+COW, HEAD+API+START, {
                       "emplace": variant(good, ("listeners[id]=std::move(f);",
                                                 "listeners.emplace(id,std::move(f));")),
                       "tombstone": variant(good, ("listeners.erase(id);", "if(id==0) listeners.erase(id);")),
                       "pinned_generation": variant(good, ("Map listeners;", "Map listeners, previous;"),
                                                    ("snapshot=listeners;", "snapshot=previous=listeners;")),
                   })
