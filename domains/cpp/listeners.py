from controller.collection_tasks import problem


def cases():
    for k in range(28):
        yield [
            k + 21,
            1 + k % 3,
            int(k >= 4 and k % 2),
            int(k >= 4 and k % 3 == 1),
            int(k >= 4 and k % 4 == 2),
            k % 2,
        ]


def oracle(row):
    x, n, priority, throws, removes, replace = row
    old = [x + 1, x + 2] + ([] if throws else [x + 3])
    if priority:
        old.reverse()
    new = [x + 1] + ([x + 20] if replace else []) + ([] if removes else [x + 3]) + [x + 4]
    if throws and not removes:
        new.remove(x + 3)
    if priority and not (throws or removes):
        new.remove(x + 3)
        new.insert(0, x + 3)
    return [1, 1] + old * n + [-1] + new + [1]


SPEC = """
Implement a thread-safe Dispatcher with put(id, priority, std::function<int()>),
erase(id), and fire() returning vector<int>. Each call to fire must take one
consistent snapshot then execute every callback once in increasing (priority,id)
order, omitting results that throw std::runtime_error and continuing. Callbacks
may edit the same dispatcher. An update replaces the previous entry. Writers and
other readers must progress even with a paused callback. Retired captures live
until the last snapshot returns and expire promptly. The trace verifies lifetime,
all overlapping readers, then a later dispatch. Row fields are base, reader count,
reverse priority flag, exception flag, self-removal flag and replacement flag.
"""
PROBE = """#include "engine.hpp"
#include <latch>
#include <thread>
#include <memory>
#include <stdexcept>
Row solve(const Row& r){
    const int x=r[0],n=r[1];
    Dispatcher d;
    std::latch entered(n),release(1);
    auto obj=std::make_shared<int>(x+2);
    std::weak_ptr<int> weak=obj;
    d.put(0,-10,[&]{entered.count_down();release.wait();return -10;});
    d.put(1,0,[&]{d.put(4,4,[x]{return x+4;});return x+1;});
    d.put(2,r[2]?-1:0,[obj]{return *obj;});
    obj.reset();
    d.put(3,r[2]?-2:(r[4]?2:0),[&]{
        if(r[4])d.erase(3);
        if(r[3])throw std::runtime_error("skip");
        return x+3;
    });
    std::vector<std::vector<int>> result(n);
    std::vector<std::jthread> readers;
    for(int i=0;i<n;++i)readers.emplace_back([&,i]{ result[i]=d.fire(); });
    entered.wait();
    d.erase(0);
    if(r[5])d.put(2,0,[x]{return x+20;});else d.erase(2);
    Row out{double(!weak.expired())};
    release.count_down();
    readers.clear();
    out.push_back(weak.expired());
    for(auto& values:result){
        if(values.empty()||values.front()!=-10)return {-2};
        out.insert(out.end(),values.begin()+1,values.end());
    }
    out.push_back(-1);
    for(auto v:d.fire())out.push_back(v);
    out.push_back(weak.expired());
    return out;
}
"""
HEAD = """#pragma once
#include <functional>
#include <map>
#include <mutex>
#include <algorithm>
#include <stdexcept>
#include <vector>
class Dispatcher {
    using Fn=std::function<int()>;
    std::mutex guard;
"""
REF = HEAD + """
    std::map<int,std::pair<int,Fn>> live;
public:
    void put(int id,int priority,Fn fn){
        std::lock_guard lock(guard);
        live.insert_or_assign(id,std::make_pair(priority,std::move(fn)));
    }
    void erase(int id){
        std::lock_guard lock(guard);
        live.erase(id);
    }
    std::vector<int> fire(){
        std::map<std::pair<int,int>,Fn> snapshot;
        {std::lock_guard lock(guard);
         for(auto& [id,entry]:live)snapshot[{entry.first,id}]=entry.second;}
        std::vector<int> values;
        for(auto& [key,fn]:snapshot){
            try{values.push_back(fn());}
            catch(const std::runtime_error&){}
        }
        return values;
    }
};
"""
ALT = HEAD + """
    struct Entry {int priority,id;Fn run;};
    std::vector<Entry> list;
public:
    void put(int id,int p,Fn f){
        std::lock_guard lock(guard);
        std::erase_if(list,[id](auto& x){return id==x.id;});
        list.push_back({p,id,std::move(f)});
    }
    void erase(int id){
        std::lock_guard lock(guard);
        std::erase_if(list,[id](auto& x){return id==x.id;});
    }
    std::vector<int> fire(){
        std::unique_lock lock(guard);
        auto work=list;
        lock.unlock();
        std::ranges::sort(work,{},[](auto& e){return std::pair{e.priority,e.id};});
        std::vector<int> out;
        for(auto& e:work)try{out.push_back(e.run());}catch(const std::runtime_error&){}
        return out;
    }
};
"""
START = HEAD + """
    std::map<int,Fn> live;
public:
    void put(int id,int,Fn fn){
        std::lock_guard lock(guard);
        live.emplace(id,std::move(fn));
    }
    void erase(int id){
        std::lock_guard lock(guard);
        live.erase(id);
    }
    std::vector<int> fire(){
        std::unique_lock lock(guard);
        auto copy=live;
        lock.unlock();
        std::vector<int> result;
        for(auto& [id,fn]:copy)try{result.push_back(fn());}catch(...){}
        return result;
    }
};
"""


def build():
    return problem(
        "CP-057",
        "Thread-safe callback dispatcher",
        SPEC,
        cases(),
        oracle,
        PROBE,
        REF,
        ALT,
        START,
        {
            "priority": ("entry.first,id", "0,id"),
            "exception": ("std::runtime_error&){}", "std::runtime_error&){values.push_back(0);}"),
            "retire": (
                "live.erase(id);",
                "if(live.contains(id) && live.at(id).first<=0) live.erase(id);",
            ),
        },
    )
