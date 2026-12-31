"""Inject an unknown backend. Keep the public API independent of concrete sinks."""
from controller.challenge import Challenge, project, variant


class RecorderTask(Challenge):
    def packet(self, files, indices, mode):
        job = super().packet(files, indices, mode)
        if any(i >= self.dev for i in indices):
            # Exercise the same public interface with unrelated final classes.
            job["files"]["devices.hpp"] = PRIVATE
        # A submission may only depend on the abstractions, even in a public build.
        job["files"]["devices.hpp"] = DEVICE_GUARD + job["files"]["devices.hpp"]
        return job


def cases():
    for k in range(28):
        yield [k+1, 2+k % 3, k % 4, k % 2, k % 3, 10+k, 10+k if k % 5 == 3 else 17+k*2]


def oracle(row):
    tick, n, fails, throws, pos, a, b = row
    pos %= n
    result = []
    calls = [0]*n
    for attempt in range(fails+1):
        for j in range(0 if not attempt else pos, pos+1 if attempt < fails else n):
            calls[j] += 1
        result += [int(attempt == fails), 1, *calls]
    result += [1, 2, *[x+1 for x in calls]]
    for j in range(n):
        result += [2, tick, a, tick+7, b]
    return [*result, n, 1]


SPEC = """
Replace the coupled recorder in engine.hpp. The only available dependencies
for this header are contracts.hpp and C++20 standard headers. It must compile
before any concrete backend is declared. Do not edit the consumer or implement
special cases for devices. Use the existing constructor taking unique owners
of one Clock and a vector of non-null Sink objects in delivery order.
bool record(int value) stamps a new event exactly once via Clock::now, then
calls Sink::write in order. A false result or std::runtime_error means nothing
was written at that sink. Stop and return false. On retry of the same event,
resume with that sink using the original timestamp. Do not repeat successful
writes. After all succeed, return true and forget the pending event. An equal
value after success starts a new event. Callers retry the same value until
success. No other exceptions occur. Release the clock and all sinks exactly
once on destruction. The trace shows success, clock and per-sink call counts,
then accepted (time,value) records and destruction counts.
"""

API = """#pragma once
#include <memory>
#include <vector>
#include <stdexcept>
struct Clock { virtual ~Clock()=default; virtual int now()=0; };
struct Sink { virtual ~Sink()=default; virtual bool write(int,int)=0; };
struct Log {
    int calls=0;
    std::vector<int> accepted;
};
"""

DEVICE_GUARD = """#ifndef RECORDER_CONSUMER
#error Concrete devices are private to the consumer.
#endif
"""

PUBLIC = """#pragma once
struct Timer : Clock {
    int tick;
    int &reads, &dead;
    Timer(int t,int& r,int& d):tick(t),reads(r),dead(d){}
    ~Timer() override { ++dead; }
    int now() override {return tick+7*reads++;}
};
struct Storage : Sink {
    Log& log;
    int left;
    bool raise;
    int& dead;
    Storage(Log& l,int f,bool r,int& d):log(l),left(f),raise(r),dead(d){}
    ~Storage() override { ++dead; }
    bool write(int t,int value) override {
        ++log.calls;
        if(left>0){
            --left;
            if(raise) throw std::runtime_error("retry");
            return false;
        }
        log.accepted.insert(log.accepted.end(),{t,value});
        return true;
    }
};
"""

PRIVATE = """#pragma once
class Meter final: public Clock {
    int next;
    int *counter, *closed;
public:
    Meter(int t,int& r,int& d):next(t),counter(&r),closed(&d){}
    int now() final { ++*counter; next+=7; return next-7; }
    ~Meter() final { ++*closed; }
};
class Transport final: public Sink {
    Log* target;
    int before;
    bool exceptional;
    int* cleanup;
public:
    Transport(Log& l,int f,bool r,int& d):target(&l),before(f),exceptional(r),cleanup(&d){}
    bool write(int t,int v) final {
        if(++target->calls<=before){
            if(exceptional) throw std::runtime_error("temporary");
            return false;
        }
        target->accepted.push_back(t);
        target->accepted.push_back(v);
        return true;
    }
    ~Transport() final { ++*cleanup; }
};
using Timer=Meter;
using Storage=Transport;
"""

CONSUMER = """#include "engine.hpp"
#include "types.hpp"
#define RECORDER_CONSUMER
#include "devices.hpp"
Row solve(const Row& r){
    int n=r[1], failures=r[2], pos=int(r[4])%n, drops=0, reads=0, clocks=0;
    std::vector<Log> logs(n);
    Row out;
    {
        std::vector<std::unique_ptr<Sink>> sinks;
        for(int i=0;i<n;++i)
            sinks.push_back(std::make_unique<Storage>(logs[i],i==pos?failures:0,r[3],drops));
        Recorder writer(std::make_unique<Timer>(r[0],reads,clocks),std::move(sinks));
        for(int j=0;j<failures+2;++j){
            out.push_back(writer.record(r[j<=failures?5:6]));
            out.push_back(reads);
            for(auto& log:logs) out.push_back(log.calls);
        }
        for(auto& log:logs){
            out.push_back(log.accepted.size()/2);
            out.insert(out.end(),log.accepted.begin(),log.accepted.end());
        }
    }
    out.push_back(drops); out.push_back(clocks);
    return out;
}
"""

HEAD = """#pragma once
#include "contracts.hpp"
#include <utility>
struct Recorder {
    std::unique_ptr<Clock> clock;
    std::vector<std::unique_ptr<Sink>> sinks;
    Recorder(std::unique_ptr<Clock> c,std::vector<std::unique_ptr<Sink>> s)
        :clock(std::move(c)),sinks(std::move(s)){}
"""
REFERENCE = HEAD + """    std::size_t next=0;
    int stamp=0;
    bool pending=false;
    bool record(int value){
        if(!pending) stamp=clock->now();
        pending=true;
        for(;next<sinks.size();++next) {
            try {
                if(!sinks[next]->write(stamp,value)) return false;
            } catch(const std::runtime_error&) { return false; }
        }
        next=0;
        pending=false;
        return true;
    }
};
"""

OTHER = HEAD + """    std::vector<Sink*> queue;
    int time=0;
    bool record(int v){
        if(queue.empty()){
            time=clock->now();
            for(auto it=sinks.rbegin();it!=sinks.rend();++it) queue.push_back(it->get());
        }
        try {
            while(!queue.empty()){
                if(!queue.back()->write(time,v)) return false;
                queue.pop_back();
            }
            return true;
        } catch(const std::runtime_error&) { return false; }
    }
};
"""

STARTER = HEAD + """    bool record(int v){
        int t=clock->now();
        try {
            for(auto& s:sinks) if(!s->write(t,v)) return false;
            return true;
        } catch(const std::runtime_error&){ return false; }
    }
};
"""


def build():
    edits = {"stamp": ("if(!pending) stamp", "stamp"),
             "resume": ("pending=true;", "pending=true; next=0;"),
             "throw": ("catch(const std::runtime_error&) { return false;",
                       "catch(const std::runtime_error&) { return true;")}
    return project("CP-052", "Add a sink without editing the dispatcher", SPEC, cases(), oracle,
                   CONSUMER, REFERENCE, OTHER, STARTER,
                   {k: variant(REFERENCE, v) for k, v in edits.items()},
                   files={"contracts.hpp": API, "devices.hpp": PUBLIC}, kind=RecorderTask)
