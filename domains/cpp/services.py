"""Concurrent subsystems. Each probe checks the public object past a lifetime boundary."""

from controller.systems import Workload

SDK = r"""
#pragma once
#include <algorithm>
#include <array>
#include <atomic>
#include <bit>
#include <condition_variable>
#include <cstddef>
#include <cstdint>
#include <exception>
#include <deque>
#include <functional>
#include <future>
#include <map>
#include <memory>
#include <mutex>
#include <numeric>
#include <queue>
#include <set>
#include <stdexcept>
#include <stop_token>
#include <thread>
#include <tuple>
#include <utility>
#include <vector>
using Vec = std::vector<int>;
using Wide = long long;
using Trace = std::vector<Wide>;
struct Record {
    int id, value;
};
inline int payload(int i, int seed) {
    unsigned v = unsigned(i + 1) * 2654435761u + unsigned(seed);
    return 1 + int(((v ^ (v >> 13)) * 2246822519u >> 16) % 1023);
}
"""

DRIVER = r"""
#include "types.hpp"
#include "sdk.hpp"
#include "service.hpp"
#include "index.hpp"
#include "exercise.hpp"
Row solve(const Row &input) {
    int seed = input[0], n = input[1], flags = input[2];
    if (!n)
        return {0};
    auto values = exercise(seed, n, flags & 1);
    if (int(values.size()) != n)
        return {-1};
    auto audit = analyze(values, flags);
    if (int(audit.size()) != n)
        return {-2};
    Row result;
    auto record = [&](const auto &data) {
        Wide digest = 0;
        for (int i = 0; i < n; ++i) {
            digest = (digest * 65537 + data[i]) % 1000000007;
            if (i % 257 == 0 || i == n - 1) {
                result.push_back(data[i]);
                result.push_back(digest);
            }
        }
    };
    record(values);
    record(audit);
    return result;
}
"""

# Four libraries are used by two different clients each.
CHANNEL = (
    "bounded cancellation",
    """Implement a thread-safe FIFO of unique_ptr<Record> with a hard capacity. push(p)
waits for space and consumes p exactly on success. pop(token) waits for data, close or stop.
If stopped at admission it must return null without consuming, even with buffered data.
close() is idempotent, wakes waiters, rejects pushes (leave p intact) and permits draining.
After the final pop a closed queue returns null immediately. Block without spinning.
The driver combines concurrent producers and a consumer. Under bit 1 the client also
audits stop-before-pop and inverts accepted values when a cancelled pop consumes nothing.""",
    r"""
inline Vec exercise(int seed, int n, bool policy) {
    // A concurrent trace alone cannot distinguish a stack from a FIFO.
    Channel full(3);
    for (int i = 0; i < 3; ++i) {
        auto ptr = std::make_unique<Record>(Record{i, seed});
        if (!full.push(ptr) || ptr)
            return {};
    }
    full.close();
    for (int i = 0; i < 3; ++i) {
        auto ptr = full.pop({});
        if (!ptr || ptr->id != i || ptr->value != seed)
            return {};
    }
    if (full.pop({}))
        return {};
    Channel q(5);
    std::stop_source cancelled;
    cancelled.request_stop();
    auto first = std::make_unique<Record>(Record{0, payload(0, seed)});
    if (!q.push(first) || first)
        return {};
    if (policy && q.pop(cancelled.get_token()))
        return {};
    Vec out(n);
    std::atomic<bool> bad = false;
    {
        std::jthread consumer([&] {
            while (auto p = q.pop({})) {
                if (p->id < 0 || p->id >= n || out[p->id]) {
                    bad = true;
                    continue;
                }
                out[p->id] = policy ? 1024 - p->value : p->value;
            }
        });
        auto write = [&](int lane) {
            for (int i = lane; i < n; i += 3) {
                auto p = std::make_unique<Record>(Record{i, payload(i, seed)});
                if (!q.push(p) || p)
                    bad = true;
            }
        };
        {
            std::jthread a(write, 1), b(write, 2), c(write, 3);
        }
        q.close();
        q.close();
    }
    auto late = std::make_unique<Record>();
    if (q.push(late) || !late || bad)
        return {};
    Channel empty(1);
    std::stop_source stop;
    {
        std::jthread waiter([&] {
            if (empty.pop(stop.get_token()))
                bad = true;
        });
        stop.request_stop();
    }
    if (bad || std::count(out.begin(), out.end(), 0))
        return {};
    return out;
}
""",
    r"""
class Channel {
    using Ptr = std::unique_ptr<Record>;
    std::mutex m;
    std::condition_variable_any cv;
    std::deque<Ptr> data;
    std::size_t cap;
    bool closed = false;

  public:
    explicit Channel(int capacity) : cap(capacity) {}
    bool push(Ptr &p) {
        std::unique_lock lock(m);
        cv.wait(lock, [&] { return closed || data.size() < cap; });
        if (closed)
            return false;
        data.push_back(std::move(p));
        cv.notify_all();
        return true;
    }
    Ptr pop(std::stop_token t) {
        std::unique_lock lock(m);
        cv.wait(lock, t, [&] { return closed || !data.empty(); });
        if (t.stop_requested() || data.empty())
            return {};
        auto p = std::move(data.front());
        data.pop_front();
        cv.notify_all();
        return p;
    }
    void close() {
        std::lock_guard lock(m);
        closed = true;
        cv.notify_all();
    }
};
""",
    r"""
class Channel {
    using Ptr = std::unique_ptr<Record>;
    std::vector<Ptr> slots;
    std::size_t pos = 0, used = 0;
    std::mutex m;
    std::condition_variable_any read, write;
    bool done = false;

  public:
    explicit Channel(int capacity) : slots(capacity) {}
    bool push(Ptr &p) {
        std::unique_lock g(m);
        write.wait(g, [&] { return done || used < slots.size(); });
        if (done)
            return false;
        slots[(pos + used++) % slots.size()] = std::move(p);
        read.notify_one();
        return true;
    }
    Ptr pop(std::stop_token t) {
        std::unique_lock g(m);
        read.wait(g, t, [&] { return done || used; });
        if (t.stop_requested() || used == 0)
            return {};
        auto item = std::move(slots[pos]);
        pos = (pos + 1) % slots.size();
        --used;
        write.notify_one();
        return item;
    }
    void close() {
        std::lock_guard g(m);
        done = true;
        read.notify_all();
        write.notify_all();
    }
};
""",
    "if (t.stop_requested() ||",
    "if(false||",
)

LEDGER = (
    "transactional transfers",
    """Implement Ledger(n) with n zero balances. move(a,b,v,check) atomically debits a,
credits b and calls the supplied validator on the proposed pair before committing.
On exception propagate it and leave both balances untouched. Transfers always involve
distinct accounts and may run in opposite directions concurrently. snapshot() returns
shared_ptr<const Vec> valid after later commits and object destruction. Validation
does not reenter. Under bit 1 rejected transactions must roll back. The driver
then applies an extra compensating transfer for each rejection.""",
    r"""
inline Vec exercise(int seed, int n, bool policy) {
    std::shared_ptr<const Vec> a, b;
    int m = std::min(n + 1, 61);
    std::atomic<bool> bad = false;
    {
        Ledger book(m);
        a = book.snapshot();
        auto ok = [](int, int) {};
        // Require exactly one validation of the proposed pair before publication.
        int checked = 0;
        book.move(0, 1, 37, [&](int left, int right) {
            if (left != -37 || right != 37)
                bad = true;
            ++checked;
        });
        if (checked != 1)
            return {};
        book.move(1, 0, 37, ok);
        auto send = [&](int lane) {
            for (int i = lane; i < n; i += 4) {
                int u = i % m, v = (u + 1) % m, x = payload(i, seed);
                if (i & 1)
                    std::swap(u, v);
                book.move(u, v, x, ok);
                if (policy && i % 3 == 0) {
                    try {
                        book.move(v, u, x,
                                  [](int, int) { throw std::runtime_error("reject"); });
                        bad = true;
                    } catch (const std::runtime_error &) {
                        book.move(v, u, 3, ok);
                    }
                }
                if (i % 29 == 0) {
                    auto view = book.snapshot();
                    if (!view || std::accumulate(view->begin(), view->end(), 0LL) != 0)
                        bad = true;
                }
            }
        };
        {
            std::jthread w(send, 0), x(send, 1), y(send, 2), z(send, 3);
        }
        b = book.snapshot();
    }
    if (!a || !b || *a != Vec(m) || int(b->size()) != m || bad)
        return {};
    Vec out;
    for (int i = 0; i < n; ++i)
        out.push_back(1 + (((*b)[i % m] + payload(i, seed)) & 1023));
    return out;
}
""",
    r"""
class Ledger {
    std::mutex m;
    Vec data;

  public:
    explicit Ledger(int n) : data(n) {}
    void move(int a, int b, int x, std::function<void(int, int)> check) {
        std::lock_guard g(m);
        int l = data[a] - x, r = data[b] + x;
        check(l, r);
        data[a] = l;
        data[b] = r;
    }
    std::shared_ptr<const Vec> snapshot() {
        std::lock_guard g(m);
        return std::make_shared<Vec>(data);
    }
};
""",
    r"""
class Ledger {
    std::vector<std::mutex> guards;
    Vec sums;

  public:
    explicit Ledger(int n) : guards(n), sums(n) {}
    void move(int a, int b, int x, std::function<void(int, int)> check) {
        std::scoped_lock lock(guards[a], guards[b]);
        sums[a] -= x;
        sums[b] += x;
        try {
            check(sums[a], sums[b]);
        } catch (...) {
            sums[a] += x;
            sums[b] -= x;
            throw;
        }
    }
    std::shared_ptr<const Vec> snapshot() {
        std::vector<std::unique_lock<std::mutex>> locks;
        for (auto &g : guards)
            locks.emplace_back(g);
        return std::make_shared<const Vec>(sums);
    }
};
""",
    "check(l, r);",
    "try{check(l,r);}catch(...){data[a]=l;throw;}",
)

CACHE = (
    "single flight ownership",
    """Implement a concurrent weak interning pool. get(key,factory) shares a single
live shared_ptr<const Record> for that key. Do not retain ownership after the
last caller releases it. Run the factory only once for overlapping calls while
a value survives. A factory may acquire a different key recursively. A throwing
factory leaves a retryable slot and propagates its exception. Under bit 1 a failed
lookup precedes a retry and the returned records are checked after pool destruction.
No polling, sleeping or detached threads.""",
    r"""
inline Vec exercise(int seed, int n, bool policy) {
    using Ptr = std::shared_ptr<const Record>;
    std::vector<Ptr> refs(n);
    std::atomic<int> calls = 0;
    std::atomic<bool> bad = false;
    int span = std::min(n, 31);
    {
        Pool pool;
        if (policy) {
            try {
                pool.get(0, []() -> Ptr { throw std::runtime_error("retry"); });
                return {};
            } catch (const std::runtime_error &) {
            }
        }
        auto writer = [&](int lane) {
            for (int i = lane; i < n; i += 4) {
                int key = i % span;
                refs[i] = pool.get(key, [&]() -> Ptr {
                    ++calls;
                    auto inner =
                        pool.get(-1, [] { return std::make_shared<Record>(Record{-1, 7}); });
                    if (!inner || inner->value != 7)
                        bad = true;
                    return std::make_shared<Record>(Record{key, payload(key, seed)});
                });
            }
        };
        {
            std::jthread a(writer, 0), b(writer, 1), c(writer, 2), d(writer, 3);
        }
        if (bad || calls != span)
            return {};
        std::weak_ptr<const Record> w =
            pool.get(-2, [] { return std::make_shared<Record>(); });
        if (!w.expired())
            return {};
    }
    Vec out;
    for (int i = 0; i < n; ++i) {
        if (!refs[i] || refs[i] != refs[i % span])
            return {};
        out.push_back(1 + ((refs[i]->value + i) & 1023));
    }
    return out;
}
""",
    r"""
class Pool {
    using Ptr = std::shared_ptr<const Record>;
    struct Slot {
        std::weak_ptr<const Record> value;
        std::mutex guard;
    };
    std::mutex m;
    std::map<int, Slot> slots;

  public:
    Ptr get(int key, std::function<Ptr()> factory) {
        Slot *slot;
        {
            std::lock_guard g(m);
            slot = &slots[key];
        }
        std::lock_guard g(slot->guard);
        if (auto v = slot->value.lock())
            return v;
        auto created = factory();
        slot->value = created;
        return created;
    }
};
""",
    r"""
class Pool {
    using Ptr = std::shared_ptr<const Record>;
    std::mutex m;
    std::condition_variable cv;
    std::set<int> busy;
    std::map<int, std::weak_ptr<const Record>> cache;

  public:
    Ptr get(int key, std::function<Ptr()> factory) {
        std::unique_lock lock(m);
        cv.wait(lock, [&] { return !busy.count(key); });
        if (auto p = cache[key].lock())
            return p;
        busy.insert(key);
        lock.unlock();
        Ptr p;
        try {
            p = factory();
        } catch (...) {
            lock.lock();
            busy.erase(key);
            cv.notify_all();
            throw;
        }
        lock.lock();
        cache[key] = p;
        busy.erase(key);
        cv.notify_all();
        return p;
    }
};
""",
    "auto created = factory();",
    "Ptr created;try{created=factory();}catch(...){return {};}",
)

BUS = (
    "reentrant subscriptions",
    """Implement a thread-safe event bus. add stores a weak reference to a handler
and returns a unique integer token. remove is idempotent. post promotes live handlers
in registration order into a strong snapshot before any callbacks. Release locks
before dispatch. Subscription changes affect only later snapshots. Concurrent posts
can overlap. If a callback throws, finish delivery then rethrow the first exception.
Under bit 1 the driver checks nested post, self-removal and exception delivery.""",
    r"""
inline Vec exercise(int seed, int n, bool policy) {
    using Fn = std::function<void(int)>;
    {
        Bus order;
        Vec delivered;
        auto second = std::make_shared<Fn>([&](int) { delivered.push_back(2); });
        auto first = std::make_shared<Fn>([&](int) {
            delivered.push_back(1);
            second.reset();
        });
        order.add(first);
        order.add(second);
        order.post(9);
        order.post(9);
        if (delivered != Vec{1, 2, 1})
            return {};
    }
    Bus bus;
    std::vector<std::atomic<int>> score(n);
    auto stale = std::make_shared<Fn>([&](int) { score[0] += 111; });
    bus.add(stale);
    stale.reset();
    int self = -1;
    auto nested = std::make_shared<Fn>([&](int i) {
        bus.remove(self);
        bus.post(i);
        throw std::runtime_error("listener");
    });
    if (policy)
        self = bus.add(nested);
    auto good = std::make_shared<Fn>([&](int i) { score[i] += 3; });
    int id = bus.add(good);
    if (policy) {
        try {
            bus.post(0);
            return {};
        } catch (const std::runtime_error &) {
        }
        if (score[0] != 6)
            return {};
    }
    auto more = std::make_shared<Fn>([&](int i) { score[i] += payload(i, seed); });
    bus.add(more);
    auto send = [&] {
        for (int i = 0; i < n; ++i)
            bus.post(i);
    };
    {
        std::jthread a(send), b(send), c(send);
    }
    bus.remove(id);
    bus.remove(id);
    bus.post(0);
    Vec out;
    for (auto &v : score)
        out.push_back(1 + (v.load() & 1023));
    return out;
}
""",
    r"""
class Bus {
    using Fn = std::function<void(int)>;
    std::mutex m;
    std::map<int, std::weak_ptr<Fn>> slots;
    int next = 0;

  public:
    int add(std::shared_ptr<Fn> p) {
        std::lock_guard g(m);
        slots[++next] = p;
        return next;
    }
    void remove(int token) {
        std::lock_guard g(m);
        slots.erase(token);
    }
    void post(int i) {
        std::vector<std::shared_ptr<Fn>> active;
        {
            std::lock_guard g(m);
            for (auto &[key, w] : slots)
                if (auto p = w.lock())
                    active.push_back(p);
        }
        std::exception_ptr first;
        for (auto &p : active)
            try {
                (*p)(i);
            } catch (...) {
                if (!first)
                    first = std::current_exception();
            }
        if (first)
            std::rethrow_exception(first);
    }
};
""",
    r"""
class Bus {
    using Callback = std::function<void(int)>;
    std::mutex guard;
    std::vector<std::weak_ptr<Callback>> slots;

  public:
    int add(std::shared_ptr<Callback> cb) {
        std::lock_guard l(guard);
        slots.push_back(cb);
        return int(slots.size() - 1);
    }
    void remove(int id) {
        std::lock_guard l(guard);
        if (id >= 0 && id < int(slots.size()))
            slots[id].reset();
    }
    void post(int value) {
        std::deque<std::shared_ptr<Callback>> calls;
        {
            std::lock_guard l(guard);
            for (auto &v : slots)
                if (auto f = v.lock())
                    calls.emplace_back(f);
        }
        std::exception_ptr error;
        while (!calls.empty()) {
            auto p = calls.front();
            calls.pop_front();
            try {
                (*p)(value);
            } catch (...) {
                if (!error)
                    error = std::current_exception();
            }
        }
        if (error)
            std::rethrow_exception(error);
    }
};
""",
    "first = std::current_exception();",
    "throw;",
)


ANALYTICS = [
    (
        "Cancellable telemetry quantiles",
        CHANNEL,
        "rolling trimmed sum",
        """At each prefix, keep the last W events (or fewer if unavailable).
Discard exactly floor(length/D) smallest and as many largest with multiplicity.
Return the sum of the survivors. W=61 or 193 under bit 2. D=5 or 3 under bit 4.""",
        "int W=wide?193:61,D=extra?3:5;",
        """
Vec hist(1025);
for(int i=0;i<n;++i){
    ++hist[x[i]]; if(i>=W)--hist[x[i-W]];
    int total=std::min(i+1,W),skip=total/D,take=total-2*skip;
    Wide acc=0;
    for(int k=1;take&&k<=1024;++k){
        int discard=std::min(skip,hist[k]);skip-=discard;
        int use=std::min(take,hist[k]-discard);
        acc+=use*k;take-=use;
    }
    out[i]=acc;
}
""",
        """
std::multiset<int> s;
for(int i=0;i<n;i++){
    s.insert(x[i]); if(i>=W)s.erase(s.find(x[i-W]));
    int cut=s.size()/D;
    out[i]=std::accumulate(std::next(s.begin(),cut),std::prev(s.end(),cut),0LL);
}
""",
    ),
    (
        "Atomic settlement chains",
        LEDGER,
        "weighted chain counting",
        """For every i find the longest subsequence ending at i
whose successive values increase by at least G (G=1 or 7 under bit 2).
Under bit 4 use strictly decreasing steps of magnitude at least G instead.
Return length*1000003 + number of longest subsequences modulo 1000003
(only reduce the count). Distinct index sequences count separately.""",
        "int gap=wide?7:1;",
        """
using P=std::pair<int,int>;
auto combine=[](P a,P b){
    if(a.first==b.first)return P{a.first,(a.second+b.second)%1000003};
    return std::max(a,b);
};
std::array<P,1025> tree{};
for(int i=0;i<n;i++){
    int v=extra?1025-x[i]:x[i];
    P best{0,1};
    for(int j=v-gap;j>0;j-=j&-j)best=combine(best,tree[j]);
    ++best.first;out[i]=best.first*1000003LL+best.second;
    for(int j=v;j<=1024;j+=j&-j)tree[j]=combine(tree[j],best);
}
""",
        """
Vec len(1025),cnt(1025);
for(int i=0;i<n;++i){
    int v=x[i],l=0,c=1;
    for(int j=1;j<=1024;++j)if((extra?j-v:v-j)>=gap){
        if(len[j]>l){l=len[j];c=cnt[j];}
        else if(len[j]==l)c=(c+cnt[j])%1000003;
    }
    ++l;out[i]=l*1000003LL+c;
    if(len[v]<l){len[v]=l;cnt[v]=0;}
    if(len[v]==l)cnt[v]=(cnt[v]+c)%1000003;
}
""",
    ),
    (
        "Weak pool packet budget",
        CACHE,
        "constrained packet partition",
        """Partition each prefix into packets up to W consecutive events,
W=32 or 91 under bit 2. Each packet costs 19 plus its length times
bit_width(max XOR min), where bit_width(0)=0. Under bit 4 consecutive
packets must have opposite length parity. First packet has free parity.
Return minimum total costs or -1 for unreachable prefixes.""",
        "int W=wide?91:32;const int inf=1000000000;",
        """
std::vector<std::array<int,2>> dp(n+1,{inf,inf});
dp[0]={0,0};
for(int i=1;i<=n;++i){
    int lo=x[i-1],hi=lo;
    for(int l=1;l<=std::min(i,W);l++){
        lo=std::min(lo,x[i-l]);hi=std::max(hi,x[i-l]);
        int p=l%2,cost=19+l*int(std::bit_width(unsigned(lo^hi)));
        int prev=extra?dp[i-l][1-p]:std::min(dp[i-l][0],dp[i-l][1]);
        dp[i][p]=std::min(dp[i][p],prev+cost);
    }
    int ans=std::min(dp[i][0],dp[i][1]);out[i-1]=ans==inf?-1:ans;
}
""",
        """
Vec even(n+1,inf),odd(n+1,inf);even[0]=odd[0]=0;
for(int i=0;i<n;++i){
    int a=1025,b=0;
    for(int j=i;j<n&&j<i+W;++j){
        a=std::min(a,x[j]);b=std::max(b,x[j]);
        int len=j-i+1,num=0;
        for(int v=a^b;v;v/=2)++num;
        int base=extra?(len%2?even[i]:odd[i]):std::min(even[i],odd[i]);
        int& end=len%2?odd[j+1]:even[j+1];
        end=std::min(end,base+19+num*len);
    }
    int z=std::min(even[i+1],odd[i+1]);out[i]=z==inf?-1:z;
}
""",
    ),
    (
        "Reentrant alarm horizons",
        BUS,
        "prefix dominance pairs",
        """At i consider j in [max(0,i-W),i). W=47 or 137 under bit 2.
Count pairs (j,k) with j<k<i in this range and x[j]>x[k]>x[i].
Under bit 4 count x[j]<x[k]<x[i] instead. Equal values never qualify.""",
        "int W=wide?137:47;",
        """
Vec hist(1026),pairs(1026);
for(int i=0;i<n;++i){
    int v=extra?1025-x[i]:x[i];
    if(i>W){
        int u=extra?1025-x[i-W-1]:x[i-W-1];
        --hist[u];
        for(int j=1;j<u;++j)pairs[j]-=hist[j];
    }
    for(int j=v+1;j<=1024;++j){out[i]+=pairs[j];pairs[v]+=hist[j];}
    ++hist[v];
}
""",
        """
for(int i=0;i<n;i++){
    Vec tree(1025);int seen=0;
    for(int k=std::max(0,i-W);k<i;k++){
        int v=extra?1025-x[k]:x[k];
        if(extra?x[k]<x[i]:x[k]>x[i]){
            int c=seen;
            for(int j=v;j;j-=j&-j)c-=tree[j];
            out[i]+=c;
        }
        for(int j=v;j<=1024;j+=j&-j)++tree[j];
        ++seen;
    }
}
""",
    ),
    (
        "Backpressure burst detector",
        CHANNEL,
        "bounded subarray optimum",
        """Subtract B=512 (bit 2 sets B=440) from each event.
For each i report the maximum sum of a nonempty subarray ending exactly at i
with length in [2,53], or [5,199] under bit 4. Ineligible prefixes emit zero.
Break ties by longest length and emit 2048*sum + length. Negative sums are valid.""",
        "int B=wide?440:512,L=extra?5:2,R=extra?199:53;",
        """
Trace sum(n+1);std::deque<int> q;
for(int i=1;i<=n;++i){
    sum[i]=sum[i-1]+x[i-1]-B;
    while(!q.empty()&&q.front()<i-R)q.pop_front();
    if(i<L)continue;
    while(!q.empty()&&sum[q.back()]>sum[i-L])q.pop_back();
    q.push_back(i-L);int j=q.front();out[i-1]=2048*(sum[i]-sum[j])+i-j;
}
""",
        """
for(int i=L-1;i<n;i++){
    Wide total=0,best=-10000000000LL;
    for(int j=i;j>=0&&i-j<R;--j){
        total+=x[j]-B;int k=i-j+1;
        if(k>=L)best=std::max(best,2048*total+k);
    }
    out[i]=best;
}
""",
    ),
    (
        "Rollback balance census",
        LEDGER,
        "modular range counting",
        """At i count subarrays ending at i whose sum modulo M
is in the inclusive band [M/3,M/2] using integer division. M=101 or 251 under
bit 2. Under bit 4 only count odd-length subarrays. Emit the cumulative number
of qualifying subarrays seen through i.""",
        "int M=wide?251:101;",
        """
std::array<Vec,2> freq={Vec(M),Vec(M)};
freq[0][0]=1;int s=0;Wide count=0;
for(int i=0;i<n;i++){
    s=(s+x[i])%M;
    for(int d=M/3;d<=M/2;d++){
        int z=(s+M-d)%M;count+=freq[i%2][z];if(!extra)count+=freq[1-i%2][z];
    }
    ++freq[1-i%2][s];out[i]=count;
}
""",
        """
Vec count(2*M);int s=0;
for(int i=0;i<n;i++){
    ++count[s+M*(i%2)];
    s=(s+x[i])%M;
    for(int v=0;v<2*M;v++){
        int d=(s+2*M-v)%M;
        if(d>=M/3&&d<=M/2&&(!extra||v/M==i%2))out[i]+=count[v];
    }
    if(i)out[i]+=out[i-1];
}
""",
    ),
    (
        "Interned object reuse distance",
        CACHE,
        "stack distance and eviction",
        """Access key x[i]%K, K=79 or 193 under bit 2.
Maintain an initially empty MRU-first list with capacity 64, or 24 under bit 4.
Emit the zero-based previous position or -1 on miss, move the key to front,
then trim to capacity. Additionally on every miss with bit 4, invalidate all
other keys in that key's residue class modulo 7 before insertion.""",
        "int K=wide?193:79,capacity=extra?24:64;",
        """
Vec stack;
for(int i=0;i<n;i++){
    int k=x[i]%K;auto it=std::find(stack.begin(),stack.end(),k);
    if(it!=stack.end()){out[i]=it-stack.begin();stack.erase(it);}
    else{out[i]=-1;if(extra)std::erase_if(stack,[&](int a){return a%7==k%7;});}
    stack.insert(stack.begin(),k);if(int(stack.size())>capacity)stack.pop_back();
}
""",
        """
Vec stamp(K,-1);
for(int i=0;i<n;i++){
    int k=x[i]%K;
    out[i]=stamp[k]==-1?-1:std::count_if(stamp.begin(),stamp.end(),[&](int t){return t>stamp[k];});
    if(extra&&out[i]<0)for(int j=k%7;j<K;j+=7)stamp[j]=-1;
    stamp[k]=i;
    int live=0,old=k;
    for(int j=0;j<K;j++)if(stamp[j]>=0){++live;if(stamp[j]<stamp[old])old=j;}
    if(live>capacity)stamp[old]=-1;
}
""",
    ),
    (
        "Subscriber replay index",
        BUS,
        "online string borders",
        """Treat x[i]%M as a symbol (M=3 or 7 under bit 2).
Report the longest proper prefix equal to a suffix of every nonempty prefix.
Under bit 4 the prefix and suffix must not overlap. Report 0 when none exists.""",
        "int M=wide?7:3;",
        """
Vec pi(n);
for(int i=1;i<n;i++){
    int j=pi[i-1];
    while(j&&x[i]%M!=x[j]%M)j=pi[j-1];
    if(x[i]%M==x[j]%M)++j;
    pi[i]=j;
    while(extra&&2*j>i+1)j=pi[j-1];
    out[i]=j;
}
""",
        """
Vec z(n);
for(int i=1,l=0,r=0;i<n;i++){
    if(i<r)z[i]=std::min(r-i,z[i-l]);
    while(i+z[i]<n&&x[z[i]]%M==x[i+z[i]]%M)++z[i];
    if(i+z[i]>r){l=i;r=i+z[i];}
    int limit=extra?std::min(i,z[i]):z[i];
    for(int k=1;k<=limit;k++)out[i+k-1]=std::max<Wide>(out[i+k-1],k);
}
""",
    ),
]


# The second client for each service starts from the original single-user API.
PROTOTYPES = {
    CHANNEL[0]: r"""
class Channel {
  public:
    explicit Channel(int) {}
    bool push(std::unique_ptr<Record> &) { return false; }
    std::unique_ptr<Record> pop(std::stop_token) { return {}; }
    void close() {}
};
""",
    LEDGER[0]: r"""
class Ledger {
    int count;

  public:
    explicit Ledger(int n) : count(n) {}
    void move(int, int, int, std::function<void(int, int)>) {}
    std::shared_ptr<const Vec> snapshot() { return std::make_shared<Vec>(count); }
};
""",
    CACHE[0]: r"""
class Pool {
    using Ptr = std::shared_ptr<const Record>;

  public:
    Ptr get(int, std::function<Ptr()> factory) { return factory(); }
};
""",
    BUS[0]: r"""
class Bus {
  public:
    int add(std::shared_ptr<std::function<void(int)>>) { return 0; }
    void remove(int) {}
    void post(int) {}
};
""",
}


def jobs():
    seen = set()
    for title, lib, skill, contract, params, main, alt in ANALYTICS:
        name, desc, exercise, impl, other, site, loss = lib

        def service(code):
            return '#pragma once\n#include "sdk.hpp"\n' + code

        def index(code):
            return service("""
inline Trace analyze(const Vec& x,int flags){
    int n=int(x.size());
    Trace out(n);
    bool wide=flags&2,extra=flags&4;
""" + code + "\n    return out;\n}\n")

        core = service(impl)
        starter = service(PROTOTYPES[name]) if name in seen else core.replace(site, loss)
        seen.add(name)
        yield Workload(
            title,
            "Repair the service and implement its ordered audit stream.",
            (name, skill, "C++20 lifetime and synchronization"),
            desc
            + "\nindex.hpp receives the ordered exercise result x, with values in 1..1024. Emit one Wide per position.\n"
            + contract,
            {"sdk.hpp": SDK, "main.cpp": DRIVER, "exercise.hpp": exercise},
            {"service.hpp": starter, "index.hpp": index("for(int i=0;i<n;++i)out[i]=x[i];")},
            {"service.hpp": core, "index.hpp": index(params + main)},
            {"service.hpp": service(other), "index.hpp": index(params + alt)},
            4096,
            (
                ("service.hpp", site, loss),
                ("index.hpp", "wide=flags&2", "wide=false"),
                ("index.hpp", "extra=flags&4", "extra=false"),
            ),
        )
