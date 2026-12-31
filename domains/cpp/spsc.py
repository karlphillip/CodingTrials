from controller.collection_tasks import problem


def cases():
    for k in range(28):
        cap = (3, 7, 15, 7)[k] if k < 4 else [1, 3, 7, 8, 11, 16][k % 6]
        marker = 10 if k < 4 else [0, -1, -2147483648, 40][k % 4]
        yield [cap, marker, 500 + k * 119, k + 4, k % 2]


SPEC = """
Implement a bounded lock-free single-producer/single-consumer FIFO of ints.
Ring(n) allocates exactly n usable entries (n=1..64). try_push(v) returns
false when full without overwriting. try_pop() returns std::optional<int>,
empty only when empty. Every signed int is data. No sentinel values.
Operations must be bounded, allocation-free and non-blocking after construction.
Use only lock-free atomics for synchronization. Publish writes before reads and
finish reads before reusing storage. Handle non-power-of-two sizes, wrapping
and concurrent transfers. The consumer checks empty/full boundaries, every
transferred value and a repeatable stress sequence. The row contains capacity,
marker, transfer length, seed and whether to run both directions of the pattern.
"""

PROBE = """#include "engine.hpp"
#include <thread>
#include <barrier>
#include <atomic>
#include <optional>
#include <type_traits>
static_assert(std::is_same_v<decltype(std::declval<Ring&>().try_pop()),std::optional<int>>);
Row solve(const Row& r){
    const int n=r[0],mark=r[1],count=r[2],seed=r[3];
    Ring ring(n);
    bool exact=!ring.try_pop();
    for(int i=0;i<n;++i) exact &= ring.try_push(i?i:mark);
    exact &= !ring.try_push(123);
    for(int i=0;i<n;++i) exact &= ring.try_pop()==(i?i:mark);
    exact &= !ring.try_pop();
    if(!exact) return {0};
    for(int sign: {1,-1}){
        if(sign<0&&!r[4])break;
        std::barrier gate(2);
        auto value=[&](int i){return sign*(1+((i*7919+seed)%100003));};
        std::jthread producer([&]{
            gate.arrive_and_wait();
            for(int i=0;i<count;++i){
                while(!ring.try_push(value(i))) std::this_thread::yield();
                if((i+seed)%47==0)std::this_thread::yield();
            }
        });
        gate.arrive_and_wait();
        for(int i=0;i<count;++i){
            std::optional<int> x;
            while(!(x=ring.try_pop())) std::this_thread::yield();
            exact &= *x==value(i);
            if((i+seed)%79==0)std::this_thread::yield();
        }
        producer.join();
        exact &= !ring.try_pop();
    }
    return {double(exact),double(count*(1+int(r[4])))};
}
"""
HEAD = """#pragma once
#include <atomic>
#include <optional>
#include <vector>
#include <climits>
static_assert(std::atomic<unsigned>::is_always_lock_free);
class Ring {
"""
REF = HEAD + """
    std::vector<int> data;
    alignas(64) std::atomic<unsigned> write{0};
    alignas(64) std::atomic<unsigned> read{0};
    unsigned next(unsigned i) const {return i+1==data.size()?0:i+1;}
public:
    explicit Ring(unsigned n):data(n+1){}
    bool try_push(int v){
        unsigned i=write.load(std::memory_order_relaxed);
        if(next(i)==read.load(std::memory_order_acquire)) return false;
        data[i]=v;
        write.store(next(i),std::memory_order_release);
        return true;
    }
    std::optional<int> try_pop(){
        unsigned i=read.load(std::memory_order_relaxed);
        if(i==write.load(std::memory_order_acquire))return {};
        int v=data[i];
        read.store(next(i),std::memory_order_release);
        return v;
    }
};
"""
ALT = HEAD + """
    struct Cell { std::atomic<unsigned> ready{0}; int payload=0; };
    std::vector<Cell> cells;
    unsigned first=0,last=0;
public:
    explicit Ring(int n):cells(n){}
    bool try_push(int value){
        auto& c=cells[last];
        if(c.ready.load())return false;
        c.payload=value;
        c.ready.store(1);
        last=(last+1)%cells.size();
        return true;
    }
    std::optional<int> try_pop(){
        auto& c=cells[first];
        if(!c.ready.load())return std::nullopt;
        int result=c.payload;
        c.ready.store(0);
        first=(first+1)%cells.size();
        return result;
    }
};
"""
START = HEAD + """
    std::atomic<int> slot{0};
public:
    explicit Ring(int){}
    bool try_push(int v){int old=0; return slot.compare_exchange_strong(old,v);}
    std::optional<int> try_pop(){
        int v=slot.exchange(0);
        return v?std::optional<int>(v):std::nullopt;
    }
};
"""


def build():
    return problem(
        "CP-056",
        "Lock-free SPSC circular buffer",
        SPEC,
        cases(),
        lambda r: [1, r[2] * (1 + r[4])],
        PROBE,
        REF,
        ALT,
        START,
        {
            "sentinel": ("data[i]=v;", "if(!v)return false; data[i]=v;"),
            "mask": ("i+1==data.size()?0:i+1", "(i+1)&(data.size()-1)"),
            "minimum_capacity": ("data(n+1)", "data(n<2?3:n+1)"),
        },
    )
