from controller.collection_tasks import problem


def cases():
    for k in range(28):
        yield [
            k + 1,
            2 if k < 4 else 2 + k % 3,
            k % 2,
            1 if k < 4 or k % 7 == 0 else 3 + k % 5,
            int(k >= 4 and k % 2),
            int(k >= 4 and k % 3 != 0),
        ]


def oracle(row):
    x, n, free, count, own, mixed = row

    def key(i):
        distance = (0 if own else 1) + (i % 2 if mixed else 0)
        return distance, (-i if not distance else i)

    order = sorted(range(count), key=key)
    return [1, *[x + i for i in order], n, 0, 1]


SPEC = """
Implement Pool(n), start(Job bootstrap), submit(lane,Job), stop() in engine.hpp.
Use n persistent worker threads. start runs bootstrap once per worker on its own
thread before scheduling regular work there. Job receives the executing lane
and a shared stop_token. Accept work even before start. A free worker prefers
its own newest job, otherwise steals the oldest job of the next nonempty lane
in cyclic order. Execute outside all queue locks. Block idle workers without
polling. Stop rejects new work, abandons pending jobs, requests cooperative
cancellation of running jobs, wakes idle workers and joins all before returning.
Stop is idempotent and destruction stops automatically. Calls to start and
stop are externally serialized. submit returns false for invalid lanes or
after stop. The consumer parks all but one worker, verifies affinity, order
and progress, then cancels while more work is queued. No sleeps. The trace uses [base,n,free,count,local,mixed].
In mixed batches alternate between the target lane and its successor.
There are 2..4 workers, 1..7 initial jobs and up to 28 pending jobs.
"""
API = """#pragma once
#include <thread>
#include <functional>
#include <vector>
using Job=std::function<void(int,std::stop_token)>;
"""
PROBE = """#include "engine.hpp"
#include <latch>
#include <set>
#include <atomic>
#include <mutex>
Row solve(const Row& r){
    int x=r[0],n=r[1],free=r[2],cnt=r[3],lane=r[4]?free:(free+1)%n;
    Pool p(n);
    std::latch started(n),done(cnt),busy(n);
    std::atomic<int> cancelled{0},late{0};
    std::atomic<bool> ok{true};
    std::vector<std::thread::id> ids(n);
    std::mutex guard;
    Row order;
    auto park=[&](int,std::stop_token token){
        std::atomic<bool> wake{false};
        std::stop_callback cb(token,[&]{wake=true;wake.notify_all();});
        busy.count_down();
        wake.wait(false);
        if(token.stop_requested()) ++cancelled;
    };
    ok = !p.submit(-1,park) && !p.submit(n,park);
    for(int i=0;i<cnt;++i){
        int target=(lane+(r[5]?i%2:0))%n;
        if(!p.submit(target,[&,i](int who,std::stop_token t){
            std::lock_guard lock(guard);
            if(who!=free||ids[free]!=std::this_thread::get_id()||t.stop_requested())ok=false;
            order.push_back(x+i);
            done.count_down();
        }))return {-1};
    }
    p.start([&](int who,std::stop_token token){
        ids.at(who)=std::this_thread::get_id();
        started.count_down();started.wait();
        if(who!=free)park(who,token);
    });
    done.wait();
    p.submit(lane,park);
    busy.wait();
    for(int i=0;i<x;++i)p.submit(i%n,[&](int,std::stop_token){++late;});
    p.stop();p.stop();
    order.insert(order.begin(),ok.load() && std::set(ids.begin(),ids.end()).size()==ids.size());
    order.push_back(cancelled.load());
    order.push_back(late.load());
    order.push_back(!p.submit(0,park));
    return order;
}
"""
HEAD = """#pragma once
#include "job.hpp"
#include <deque>
#include <mutex>
#include <condition_variable>
class Pool {
    std::stop_source source;
    std::vector<std::jthread> workers;
    std::mutex m;
    std::condition_variable cv;
    bool closed=false;
"""
REF = HEAD + """
    std::vector<std::deque<Job>> q;
    unsigned pending=0;
    void loop(int id,Job boot){
        auto token=source.get_token();
        boot(id,token);
        for(;;){
            std::unique_lock lock(m);
            cv.wait(lock,[&]{return closed||pending;});
            if(closed)return;
            int k=id;
            while(q[k].empty())k=(k+1)%q.size();
            bool own=k==id;
            Job job=std::move(own?q[k].back():q[k].front());
            if(own)q[k].pop_back();else q[k].pop_front();
            --pending;
            lock.unlock();
            job(id,token);
        }
    }
public:
    explicit Pool(int n):q(n){}
    void start(Job boot){
        for(int i=0;i<int(q.size());++i)workers.emplace_back([this,i,boot]{loop(i,boot);});
    }
    bool submit(int i,Job f){
        std::lock_guard lock(m);
        if(closed||unsigned(i)>=q.size())return false;
        q[i].push_back(std::move(f));++pending;
        cv.notify_one();return true;
    }
    void stop(){
        {std::lock_guard lock(m);closed=true;}
        source.request_stop();cv.notify_all();
        workers.clear();
        for(auto& d:q)d.clear();
    }
    ~Pool(){stop();}
};
"""
ALT = HEAD + """
    int n;
    std::deque<std::pair<int,Job>> work;
public:
    explicit Pool(int lanes):n(lanes){}
    void start(Job init){
        for(int id=0;id<n;++id)workers.emplace_back([=,this]{
            auto token=source.get_token();
            init(id,token);
            std::unique_lock lock(m);
            for(;;){
                cv.wait(lock,[this]{return closed||!work.empty();});
                if(closed)return;
                auto best=work.begin();
                auto rank=[&](auto it){return (it->first+n-id)%n;};
                for(auto it=work.begin();it!=work.end();++it)
                    if(!rank(it)||rank(it)<rank(best))best=it;
                Job f=std::move(best->second);
                work.erase(best);lock.unlock();
                f(id,token);f={};lock.lock();
            }
        });
    }
    bool submit(int lane,Job job){
        std::lock_guard lock(m);
        if(lane<0||lane>=n||closed)return false;
        work.emplace_back(lane,std::move(job));cv.notify_all();return true;
    }
    void stop(){
        std::unique_lock lock(m);
        if(closed)return;
        closed=true;lock.unlock();
        cv.notify_all();source.request_stop();
        for(auto& worker:workers)worker.join();
        work.clear();
    }
    ~Pool(){stop();}
};
"""
START = ALT[: ALT.index("                auto best=")] + """
                auto [lane,job]=std::move(work.front());
                work.pop_front();
                lock.unlock();
                job(lane,token);
                lock.lock();
            }
        });
    }
""" + ALT[ALT.index("    bool submit") :]


def build():
    return problem(
        "CP-055",
        "Cancellable work-stealing thread pool",
        SPEC,
        cases(),
        oracle,
        PROBE,
        REF,
        ALT,
        START,
        {
            "local_fifo": ("bool own=k==id;", "bool own=false;"),
            "steal_lifo": ("bool own=k==id;", "bool own=true;"),
            "scan_direction": ("k=(k+1)%q.size()", "k=(k+q.size()-1)%q.size()"),
        },
        files={"job.hpp": API},
    )
