"""Concurrent C++ services coupled to exact optimization of their committed traces."""

from controller.systems import Workload

SDK = r"""
#pragma once
#include <algorithm>
#include <array>
#include <chrono>
#include <exception>
#include <iterator>
#include <atomic>
#include <cstdint>
#include <deque>
#include <functional>
#include <future>
#include <map>
#include <memory>
#include <mutex>
#include <numeric>
#include <optional>
#include <set>
#include <stdexcept>
#include <thread>
#include <utility>
#include <vector>
using Vec = std::vector<int>;
using Handle = std::shared_ptr<const int>;
constexpr int MOD = 1000003;
"""

DRIVER = r"""
#include "types.hpp"
#include "sdk.hpp"
#include "service.hpp"
#include "analysis.hpp"
static Vec exercise(unsigned seed, int n, int flags) {
    auto pick = [&](int bound) {
        seed = 1664525u * seed + 1013904223u;
        return int(seed >> 8) % bound;
    };
    Vec x;
SERVICE_TEST
    return x;
}
Row solve(const Row &input) {
    int n = input[1], flags = input[2];
    if (!n)
        return {0};
    const auto x = exercise(input[0], n, flags);
    if (x.empty())
        return {-1};
    auto y = analyze(x, flags);
    Row row{double(x.size()), double(y.size())};
    for (auto *seq : {&x, static_cast<const Vec *>(&y)}) {
        long long a = 0, b = 0;
        for (int v : *seq) {
            if (!flags)
                row.push_back(v);
            a = (a * 65537 + v) % 1000000007;
            b = (b * 193 + v) % 1000000009;
        }
        if (flags) {
            row.push_back(a);
            row.push_back(b);
        }
    }
    return row;
}
"""

# A writer must detect even a change followed by restoration of the original value.
EDIT = """
Store has four cells, initially 0. get(k) returns a shared immutable snapshot.
put(k,value) always publishes a fresh revision, even on equal values.
edit(a,b,fn) takes one atomic snapshot of both cells, invokes fn(A,B) once
outside all locks, then tries to publish its int result to a. Discard and
return false if a was written since the snapshot. Under bit 1 a change to b
also invalidates it. Otherwise publish a fresh revision and return true.
Callbacks may reenter, throw (propagate unchanged) or overlap other edits.
A failed edit changes nothing. Old snapshots survive replacement and destruction.
"""
EDIT_TEST = r"""
    Store s(flags);
    for (int i = 0; i < n; ++i) {
        int a = pick(4), b = (a + 1 + pick(3)) % 4, value = 1 + pick(47);
        Handle old = s.get(a);
        if (!old)
            return {};
        int previous = *old;
        int mode = i % 5;
        bool ok = false;
        try {
            ok = s.edit(a, b, [&](int u, int v) {
                if (mode == 0 || mode == 1) {
                    int k = mode ? a : b;
                    int saved = *s.get(k);
                    std::thread other([&] {
                        s.put(k, value);
                        s.put(k, saved);
                    });
                    other.join();
                } else if (mode == 2) {
                    s.edit(b, a, [&](int r, int t) { return (r + t + value) % 71; });
                } else if (mode == 3)
                    throw 17;
                return (u + 3 * v + value) % 71;
            });
            if (mode == 3)
                return {};
        } catch (int e) {
            if (e != 17 || mode != 3)
                return {};
        }
        if (previous != *old)
            return {};
        x.push_back(*s.get(a) + 73 * ok);
        x.push_back(*s.get(b));
    }
    std::thread t([&] {
        for (int j = 0; j < 90; ++j)
            s.edit(0, 0, [](int a, int) { return a + 1; });
    });
    for (int j = 0; j < 90; ++j)
        s.edit(1, 1, [](int a, int) { return a + 1; });
    t.join();
    x.push_back(*s.get(0));
    x.push_back(*s.get(1));
"""
EDIT_A = r"""
class Store {
    int flags;
    std::mutex m;
    std::array<Handle, 4> cells;

  public:
    explicit Store(int f) : flags(f) {
        for (auto &h : cells)
            h = std::make_shared<int>(0);
    }
    Handle get(int k) {
        std::lock_guard lock(m);
        return cells[k];
    }
    void put(int k, int v) {
        std::lock_guard lock(m);
        cells[k] = std::make_shared<int>(v);
    }
    bool edit(int a, int b, std::function<int(int, int)> fn) {
        std::unique_lock lock(m);
        auto u = cells[a], v = cells[b];
        lock.unlock();
        auto result = std::make_shared<int>(fn(*u, *v));
        lock.lock();
        if (u != cells[a] || ((flags & 1) && v != cells[b]))
            return false;
        cells[a] = result;
        return true;
    }
};
"""
EDIT_B = r"""
class Store {
    struct Cell {
        int v = 0, seq = 0;
    };
    Cell data[4];
    std::mutex mutex;
    bool strict;

  public:
    explicit Store(int f) : strict(f % 2) {}
    Handle get(int k) {
        std::lock_guard guard(mutex);
        return std::make_shared<int>(data[k].v);
    }
    void put(int k, int v) {
        std::lock_guard guard(mutex);
        data[k] = {v, data[k].seq + 1};
    }
    bool edit(int a, int b, std::function<int(int, int)> fn) {
        Cell first, second;
        {
            std::lock_guard guard(mutex);
            first = data[a];
            second = data[b];
        }
        int val = fn(first.v, second.v);
        std::lock_guard guard(mutex);
        if (data[a].seq != first.seq || (strict && data[b].seq != second.seq))
            return false;
        data[a] = {val, first.seq + 1};
        return true;
    }
};
"""
EDIT_STUB = r"""
class Store {
  public:
    explicit Store(int) {}
    Handle get(int) { return {}; }
    void put(int, int) {}
    bool edit(int, int, std::function<int(int, int)>) { return false; }
};
"""

ORDER = """
Queue::open() appends a numbered slot (0 upwards) and returns its shared_future<int>.
finish(id,unique_ptr<int>& p) accepts exactly once for an open slot and nonnull p.
Values are nonnegative. Only success consumes p. cancel(id) wins exactly once against finish and produces
-1 (under bit 1 deliver std::runtime_error instead). Unknown ids fail.
Futures become ready in ticket order only, flushing the whole resolved prefix
before the call returns. Destroying the queue cancels every unresolved slot
and delivers all results, including buffered successes. Future copies survive.
finish and cancel may race on the same slot. Never block waiting for a gap.
"""
ORDER_TEST = r"""
    using namespace std::chrono_literals;
    std::vector<std::shared_future<int>> futures;
    {
        Queue q(flags);
        for (int i = 0; i < n + 3; ++i)
            futures.push_back(q.open());
        auto p = std::make_unique<int>(pick(41));
        if (q.finish(-1, p) || !p || q.cancel(n + 3))
            return {};
        for (int i = n + 2; i > 0; --i) {
            auto v = std::make_unique<int>(pick(61));
            bool cancel = i % 4 == 1;
            if (i == 2)
                continue;
            if (cancel ? !q.cancel(i) : !q.finish(i, v))
                return {};
            if (bool(v) != cancel || q.cancel(i) || q.finish(i, p) || !p)
                return {};
            if (!futures[i].valid() || futures[i].wait_for(0s) != std::future_status::timeout)
                return {};
        }
        std::unique_ptr<int> empty;
        if (q.finish(0, empty))
            return {};
        int saved = *p;
        bool won = false;
        std::thread worker([&] { won = q.finish(0, p); });
        bool lost = q.cancel(0);
        worker.join();
        if (won == lost || bool(p) != lost)
            return {};
        for (int j = 0; j < n + 3; ++j)
            if (!futures[j].valid() ||
                (futures[j].wait_for(0s) == std::future_status::ready) != (j < 2))
                return {};
        try {
            if (futures[0].get() != (won ? saved : -1) || (lost && (flags & 1)))
                return {};
        } catch (const std::runtime_error &) {
            if (won || !(flags & 1))
                return {};
        }
    }
    for (int i = 1; i < n + 3; ++i) {
        if (futures[i].wait_for(0s) != std::future_status::ready)
            return {};
        try {
            x.push_back(2 + futures[i].get());
        } catch (const std::runtime_error &) {
            x.push_back(0);
        }
    }
"""
ORDER_A = r"""
class Queue {
    struct Slot {
        std::promise<int> signal;
        std::optional<int> value;
    };
    std::deque<Slot> slots;
    int base = 0, flags;
    std::mutex m;
    void flush() {
        while (!slots.empty() && slots.front().value) {
            auto &s = slots.front();
            if (*s.value == -1 && (flags & 1))
                s.signal.set_exception(
                    std::make_exception_ptr(std::runtime_error("cancelled")));
            else
                s.signal.set_value(*s.value);
            slots.pop_front();
            ++base;
        }
    }

  public:
    explicit Queue(int f) : flags(f) {}
    auto open() {
        std::lock_guard lock(m);
        return slots.emplace_back().signal.get_future().share();
    }
    bool finish(int id, std::unique_ptr<int> &p) {
        std::lock_guard lock(m);
        if (!p || id < base || id - base >= int(slots.size()) || slots[id - base].value)
            return false;
        slots[id - base].value = *p;
        p.reset();
        flush();
        return true;
    }
    bool cancel(int id) {
        auto p = std::make_unique<int>(-1);
        return finish(id, p);
    }
    ~Queue() {
        for (auto &slot : slots)
            if (!slot.value)
                slot.value = -1;
        flush();
    }
};
"""
ORDER_B = r"""
class Queue {
    std::map<int, std::promise<int>> pending;
    std::map<int, int> done;
    std::mutex m;
    bool exceptional;
    int next = 0;
    bool resolve(int i, int v) {
        if (!pending.count(i) || !done.emplace(i, v).second)
            return false;
        while (!pending.empty()) {
            int k = pending.begin()->first;
            if (!done.count(k))
                break;
            if (done[k] < 0 && exceptional)
                pending[k].set_exception(
                    std::make_exception_ptr(std::runtime_error("retired")));
            else
                pending[k].set_value(done[k]);
            pending.erase(k);
            done.erase(k);
        }
        return true;
    }

  public:
    explicit Queue(int f) : exceptional(f % 2) {}
    auto open() {
        std::lock_guard l(m);
        return pending[next++].get_future().share();
    }
    bool finish(int i, std::unique_ptr<int> &v) {
        std::lock_guard l(m);
        if (!v || !resolve(i, *v))
            return false;
        v.reset();
        return true;
    }
    bool cancel(int i) {
        std::lock_guard l(m);
        return resolve(i, -1);
    }
    ~Queue() {
        while (!pending.empty())
            cancel(pending.begin()->first);
    }
};
"""
ORDER_STUB = r"""
class Queue {
  public:
    explicit Queue(int) {}
    std::shared_future<int> open() { return {}; }
    bool finish(int, std::unique_ptr<int> &) { return false; }
    bool cancel(int) { return false; }
};
"""

EVENT = """
Bus holds weak references to callbacks. add(h) returns a fresh increasing id
starting at 1. remove(id) removes that registration. send(v) atomically snapshots
current registration ids in ascending order, reversed under bit 1. Process each
id once. Immediately before each call, skip removed or expired registrations
and otherwise pin just that callback through the call. Discard thrown ints and
continue. Return the number of callbacks actually entered, including throws.
Concurrent or recursive sends are independent. Never hold a lock across user code.
"""
EVENT_SDK = "using Fn=std::function<void(int)>; using Listener=std::shared_ptr<Fn>;"
EVENT_TEST = r"""
    Bus bus(flags);
    for (int i = 0; i < n; ++i) {
        Vec log;
        int mode = i % 3, victim = 0, added = 0;
        Listener b, late;
        auto first = std::make_shared<Fn>([&](int v) {
            log.push_back(v);
            if (v < 20) {
                if (mode == 0)
                    bus.remove(victim);
                if (mode == 1)
                    b.reset();
                late = std::make_shared<Fn>([&](int w) { log.push_back(w + 90); });
                added = bus.add(late);
                log.push_back(140 + bus.send(v + 20));
            }
        });
        b = std::make_shared<Fn>([&](int v) {
            log.push_back(v + 45);
            throw v;
        });
        int id = bus.add(first);
        victim = bus.add(b);
        int seen = bus.send(pick(19));
        bus.remove(id);
        bus.remove(victim);
        bus.remove(added);
        first.reset();
        b.reset();
        late.reset();
        if (bus.send(0) != 0 || seen == 0)
            return {};
        x.insert(x.end(), log.begin(), log.end());
        x.push_back(seen);
    }
    std::atomic<int> total{0};
    auto sink = std::make_shared<Fn>([&](int v) { total += v; });
    bus.add(sink);
    auto emit = [&] {
        for (int j = 0; j < 20; ++j)
            bus.send(1);
    };
    std::thread t(emit);
    emit();
    t.join();
    x.push_back(total.load());
    sink.reset();
    if (bus.send(1) != 0)
        return {};
"""
EVENT_A = r"""
class Bus {
    std::mutex m;
    int next = 0, flags;
    std::map<int, std::weak_ptr<Fn>> slots;

  public:
    explicit Bus(int f) : flags(f) {}
    int add(Listener h) {
        std::lock_guard l(m);
        slots[++next] = h;
        return next;
    }
    void remove(int i) {
        std::lock_guard l(m);
        slots.erase(i);
    }
    int send(int v) {
        Vec ids;
        {
            std::lock_guard l(m);
            for (auto &slot : slots)
                ids.push_back(slot.first);
        }
        if (flags & 1)
            std::reverse(ids.begin(), ids.end());
        int count = 0;
        for (int i : ids) {
            Listener h;
            {
                std::lock_guard l(m);
                if (slots.count(i))
                    h = slots[i].lock();
            }
            if (h) {
                ++count;
                try {
                    (*h)(v);
                } catch (int) {
                }
            }
        }
        return count;
    }
};
"""
EVENT_B = r"""
class Bus {
    std::vector<std::weak_ptr<Fn>> table;
    std::mutex gate;
    bool backward;

  public:
    explicit Bus(int f) : backward(f % 2) {}
    int add(Listener h) {
        std::lock_guard l(gate);
        table.push_back(h);
        return int(table.size());
    }
    void remove(int i) {
        std::lock_guard l(gate);
        if (i > 0 && i <= int(table.size()))
            table[i - 1].reset();
    }
    int send(int v) {
        int n, entered = 0;
        {
            std::lock_guard l(gate);
            n = table.size();
        }
        for (int j = 0; j < n; ++j) {
            Listener f;
            {
                std::lock_guard l(gate);
                f = table[backward ? n - j - 1 : j].lock();
            }
            if (!f)
                continue;
            ++entered;
            try {
                f->operator()(v);
            } catch (int) {
            }
        }
        return entered;
    }
};
"""
EVENT_STUB = r"""
class Bus {
  public:
    explicit Bus(int) {}
    int add(Listener) { return 0; }
    void remove(int) {}
    int send(int) { return 0; }
};
"""

CACHE = """
Pool is an LRU cache of 3 distinct keys (5 under bit 1). get(k) returns a
shared immutable handle to the exact stored int, or empty on miss. A hit
moves it to MRU. offer(k,p) accepts a nonnull unique_ptr only when k is absent
and a slot can be obtained. At capacity evict the least recent UNPINNED entry
(no external handles). If all are pinned fail. Success transfers the actual
object into the MRU slot. Failure preserves p and all ordering. drop(k) erases
even a pinned entry without revoking old handles or charging it to capacity.
Resolve simultaneous offers for a missing key exactly once.
"""
CACHE_TEST = r"""
    Pool pool(flags);
    std::array<Handle, 5> pins{};
    for (int i = 0; i < n + 10; ++i) {
        int k = pick(8), j = pick(5);
        int mode = i < 6 ? 0 : pick(5);
        if (!mode) {
            auto p = std::make_unique<int>(pick(70) + 1);
            auto address = p.get();
            bool ok = pool.offer(k, p);
            if (ok ? (p || pool.get(k).get() != address) : p.get() != address)
                return {};
            x.push_back(80 + ok);
        } else if (mode == 1)
            pins[j] = pool.get(k);
        else if (mode == 2)
            pins[j].reset();
        else if (mode == 3)
            pool.drop(k);
        else {
            auto h = pool.get(k);
            x.push_back(h ? *h : 0);
        }
        x.push_back(pins[j] ? *pins[j] : 0);
        auto h = pool.get((k + 1) % 8);
        x.push_back(h ? *h : 0);
    }
    for (int k = 0; k < 8; ++k)
        pool.drop(k);
    auto a = std::make_unique<int>(5), b = std::make_unique<int>(9);
    bool r = false;
    std::thread t([&] { r = pool.offer(0, a); });
    bool s = pool.offer(0, b);
    t.join();
    auto h = pool.get(0);
    if (r == s || bool(a) == r || bool(b) == s || !h || *h != (r ? 5 : 9))
        return {};
    return x;
"""
CACHE_A = r"""
class Pool {
    std::mutex mutex;
    std::map<int, Handle> live;
    Vec order;
    int capacity;
    void erase(int k) {
        std::erase(order, k);
        live.erase(k);
    }

  public:
    explicit Pool(int flags) : capacity((flags & 1) ? 5 : 3) {}
    Handle get(int k) {
        std::lock_guard guard(mutex);
        if (!live.count(k))
            return {};
        std::erase(order, k);
        order.push_back(k);
        return live[k];
    }
    void drop(int k) {
        std::lock_guard guard(mutex);
        erase(k);
    }
    bool offer(int k, std::unique_ptr<int> &p) {
        std::lock_guard guard(mutex);
        if (!p || live.count(k))
            return false;
        if (int(order.size()) == capacity) {
            auto it = std::find_if(order.begin(), order.end(),
                                   [&](int i) { return live[i].use_count() == 1; });
            if (it == order.end())
                return false;
            erase(*it);
        }
        live[k] = std::move(p);
        order.push_back(k);
        return true;
    }
};
"""
CACHE_B = r"""
class Pool {
    struct Entry {
        Handle h;
        int age;
    };
    std::map<int, Entry> data;
    std::mutex m;
    int tick = 0;
    size_t limit;

  public:
    explicit Pool(int f) : limit(3 + 2 * (f % 2)) {}
    void drop(int k) {
        std::lock_guard l(m);
        data.erase(k);
    }
    Handle get(int k) {
        std::lock_guard l(m);
        if (!data.contains(k))
            return {};
        data[k].age = ++tick;
        return data[k].h;
    }
    bool offer(int k, std::unique_ptr<int> &v) {
        std::lock_guard l(m);
        if (!v || data.contains(k))
            return false;
        if (data.size() == limit) {
            auto old = data.end();
            for (auto it = data.begin(); it != data.end(); ++it)
                if (it->second.h.use_count() == 1 &&
                    (old == data.end() || old->second.age > it->second.age))
                    old = it;
            if (old == data.end())
                return false;
            data.erase(old);
        }
        data.emplace(k, Entry{Handle(std::move(v)), ++tick});
        return true;
    }
};
"""
CACHE_STUB = r"""
class Pool {
  public:
    explicit Pool(int) {}
    Handle get(int) { return {}; }
    bool offer(int, std::unique_ptr<int> &) { return false; }
    void drop(int) {}
};
"""

# Analysis is independent of the thread schedule. Each entry supplies two
# implementations and two independent policy mutations.
SEGMENT = """
Partition each nonempty prefix into blocks of 1..12 (bit 2: 23) elements.
Every block costs 5 plus the sum of absolute deviations from its lower median.
Consecutive block medians must have different parity (bit 4: different residues
mod 3). Return flat (minimum cost,number of optimal partitions modulo MOD)
for each prefix, (-1,0) if impossible.
"""
SEG_A = r"""
    int m = (flags & 4) ? 3 : 2, limit = (flags & 2) ? 23 : 12;
    using Key = std::pair<int, int>;
    std::vector<std::map<int, Key>> dp(n + 1);
    dp[0][-1] = {0, 1};
    for (int i = 1; i <= n; ++i) {
        Vec sorted;
        for (int j = i - 1; j >= 0 && i - j <= limit; --j) {
            sorted.insert(std::lower_bound(sorted.begin(), sorted.end(), x[j]), x[j]);
            int mid = sorted[(sorted.size() - 1) / 2], cost = 5;
            for (int v : sorted)
                cost += std::abs(v - mid);
            for (auto [k, p] : dp[j])
                if (k != mid % m) {
                    auto &r = dp[i][mid % m];
                    int a = p.first + cost;
                    if (!r.first || a < r.first)
                        r = {a, 0};
                    if (a == r.first)
                        r.second = (r.second + p.second) % MOD;
                }
        }
        int best = -1, ways = 0;
        for (auto [k, p] : dp[i]) {
            if (best < 0 || p.first < best) {
                best = p.first;
                ways = 0;
            }
            if (best == p.first)
                ways = (ways + p.second) % MOD;
        }
        out.insert(out.end(), {best, ways});
    }
"""
SEG_B = r"""
    int m = 2 + ((flags >> 2) % 2), span = 12 + 11 * ((flags >> 1) % 2);
    std::vector<Vec> cost(n + 1, Vec(m + 1, 100000000)), count(n + 1, Vec(m + 1));
    cost[0][m] = 0;
    count[0][m] = 1;
    for (int j = 0; j < n; ++j)
        for (int i = j + 1; i <= n && i <= j + span; ++i) {
            Vec values(x.begin() + j, x.begin() + i);
            std::sort(values.begin(), values.end());
            int med = values[(i - j - 1) / 2], k = med % m;
            int charge = 5;
            for (int l = 0; l < (i - j) / 2; ++l)
                charge += values[i - j - 1 - l] - values[l];
            for (int u = 0; u <= m; ++u)
                if (k != u) {
                    int v = cost[j][u] + charge;
                    if (v < cost[i][k]) {
                        cost[i][k] = v;
                        count[i][k] = 0;
                    }
                    if (v == cost[i][k])
                        count[i][k] = (count[i][k] + count[j][u]) % MOD;
                }
        }
    for (int i = 1; i <= n; ++i) {
        int a = *std::min_element(cost[i].begin(), cost[i].end()), ways = 0;
        for (int k = 0; k < m; ++k)
            if (cost[i][k] == a)
                ways += count[i][k];
        out.push_back(a == 100000000 ? -1 : a);
        out.push_back(ways % MOD);
    }
"""

PAIR = """
For each consecutive disjoint chunk of 16 values (last may be shorter),
select noncrossing pairs of indices. Each index can occur once. Nesting allowed.
Pair (i,j), i<j, is legal when x[i]+x[j] is divisible by 3 (bit 2: 5).
Its weight is 1+abs(x[i]-x[j]). Under bit 4 subtract j-i. Include the empty
matching. Emit (maximum weight, number of maximizing matchings modulo MOD) per chunk.
"""
PAIR_A = r"""
    for (int start = 0; start < n; start += 16) {
        int w = std::min(16, n - start);
        int val[17][17]{}, ways[17][17]{};
        for (int i = 0; i <= w; ++i)
            ways[i][i] = 1;
        for (int i = w - 1; i >= 0; --i)
            for (int j = i + 1; j <= w; ++j) {
                val[i][j] = val[i + 1][j];
                ways[i][j] = ways[i + 1][j];
                for (int k = i + 1; k < j; ++k) {
                    int a = x[start + i], b = x[start + k];
                    if ((a + b) % ((flags & 2) ? 5 : 3))
                        continue;
                    int value = 1 + std::abs(a - b) - ((flags & 4) ? k - i : 0) +
                                val[i + 1][k] + val[k + 1][j];
                    if (value > val[i][j]) {
                        val[i][j] = value;
                        ways[i][j] = 0;
                    }
                    if (value == val[i][j])
                        ways[i][j] =
                            (ways[i][j] + 1LL * ways[i + 1][k] * ways[k + 1][j]) % MOD;
                }
            }
        out.insert(out.end(), {val[0][w], ways[0][w]});
    }
"""
PAIR_B = r"""
    using R = std::pair<int, int>;
    std::map<R, R> memo;
    std::function<R(int, int)> solveRange = [&](int a, int b) -> R {
        if (a >= b)
            return {0, 1};
        if (memo.count({a, b}))
            return memo.at({a, b});
        auto [best, count] = solveRange(a, b - 1);
        for (int j = a; j < b; ++j)
            if ((x[j] + x[b]) % (3 + (flags & 2)) == 0) {
                auto left = solveRange(a, j - 1), inside = solveRange(j + 1, b - 1);
                int score = left.first + inside.first + std::abs(x[j] - x[b]) + 1 -
                            (flags / 4) * (b - j);
                if (score > best) {
                    best = score;
                    count = 0;
                }
                if (score == best)
                    count = (count + 1LL * left.second * inside.second) % MOD;
            }
        return memo[{a, b}] = {best, count};
    };
    for (int i = 0; i < n; i += 16) {
        auto r = solveRange(i, std::min(i + 15, n - 1));
        out.insert(out.end(), {r.first, r.second});
    }
"""

GRAPH = """
Each x[i] toggles the undirected edge between x[i]%9 and (x[i]/9+i)%9,
using integer division and including self loops. Start with no edges.
After each toggle emit (number of connected components including isolates,
number of vertices in components violating the parity constraints).
Each edge requires different binary colors except that under bit 2 an even
sum of endpoint ids requires equal colors. Under bit 4 forget every active
edge at age 11 before processing that step. Reinsertion resets age.
"""
GRAPH_A = r"""
    std::map<std::pair<int, int>, int> edges;
    for (int i = 0; i < n; ++i) {
        if (flags & 4)
            std::erase_if(edges, [&](auto &e) { return i - e.second >= 11; });
        int a = x[i] % 9, b = (x[i] / 9 + i) % 9;
        if (a > b)
            std::swap(a, b);
        if (!edges.erase({a, b}))
            edges[{a, b}] = i;
        int color[9]{}, groups = 0, broken = 0;
        for (int root = 0; root < 9; ++root)
            if (!color[root]) {
                ++groups;
                bool bad = false;
                Vec q{root};
                color[root] = 1;
                for (size_t h = 0; h < q.size(); ++h) {
                    int u = q[h];
                    for (int v = 0; v < 9; ++v)
                        if (edges.count(std::minmax(u, v))) {
                            int sign = (flags & 2) && ((u + v) % 2 == 0) ? 1 : -1;
                            if (!color[v]) {
                                color[v] = color[u] * sign;
                                q.push_back(v);
                            }
                            if (color[v] != color[u] * sign)
                                bad = true;
                        }
                }
                if (bad)
                    broken += q.size();
            }
        out.insert(out.end(), {groups, broken});
    }
"""
GRAPH_B = r"""
    int last[9][9]{};
    for (int i = 0; i < n; ++i) {
        int u = x[i] % 9, v = (x[i] / 9 + i) % 9;
        if (u > v)
            std::swap(u, v);
        int expiry = flags >= 4 ? 11 : n + 1;
        auto active = [&](int a, int b) { return last[a][b] && i + 1 - last[a][b] < expiry; };
        last[u][v] = active(u, v) ? 0 : i + 1;
        int root[18];
        std::iota(root, root + 18, 0);
        auto merge = [&](int a, int b) {
            int old = root[a], target = root[b];
            for (int &r : root)
                if (r == old)
                    r = target;
        };
        for (int a = 0; a < 9; ++a)
            for (int b = a; b < 9; ++b)
                if (active(a, b)) {
                    bool flip = !(flags & 2) || ((a + b) % 2);
                    merge(a, b + 9 * flip);
                    merge(a + 9, b + 9 * (!flip));
                }
        std::set<int> ids;
        int bad = 0;
        for (int a = 0; a < 9; ++a) {
            ids.insert(std::min(root[a], root[a + 9]));
            bad += root[a] == root[a + 9];
        }
        out.push_back(ids.size());
        out.push_back(bad);
    }
"""

ORDER_STAT = """
After every sample consider the last 13 values (bit 2: 27), including this one.
Enumerate each nonempty contiguous subarray once. Its score is its sum minus
its largest value. Under bit 4 subtract its smallest value too (even for
singletons). Emit the lower median of all scores and its multiplicity.
"""
STAT_A = r"""
    for (int i = 0; i < n; ++i) {
        Vec scores;
        for (int j = i; j >= 0 && i - j < ((flags & 2) ? 27 : 13); --j) {
            int lo = x[j], hi = lo, s = 0;
            for (int k = j; k <= i; ++k) {
                s += x[k];
                lo = std::min(lo, x[k]);
                hi = std::max(hi, x[k]);
                scores.push_back(s - hi - ((flags & 4) ? lo : 0));
            }
        }
        auto m = scores.begin() + (scores.size() - 1) / 2;
        std::nth_element(scores.begin(), m, scores.end());
        out.push_back(*m);
        out.push_back(std::count(scores.begin(), scores.end(), *m));
    }
"""
STAT_B = r"""
    std::deque<Vec> bands;
    std::map<int, int> histogram;
    int count = 0;
    for (int i = 0; i < n; ++i) {
        int width = 13 + 7 * (flags & 2);
        if (int(bands.size()) == width) {
            for (int v : bands.front()) {
                --histogram[v];
                --count;
            }
            bands.pop_front();
        }
        bands.emplace_back();
        int total = 0, m = 10000, M = 0;
        for (int k = int(bands.size()) - 1, j = i; k >= 0; --k, --j) {
            m = std::min(m, x[j]);
            M = std::max(M, x[j]);
            total += x[j];
            int s = total - M - (flags / 4) * m;
            ++histogram[s];
            bands[k].push_back(s);
            ++count;
        }
        int target = (count + 1) / 2;
        for (auto [v, c] : histogram)
            if ((target -= c) <= 0) {
                out.insert(out.end(), {v, c});
                break;
            }
    }
"""

SLOPE = """
For each i consider all subsequences ending at i (singleton allowed). Adjacent
indices differ by at most 9 (bit 2: 17). Adjacent values must differ. Consecutive
differences alternate in sign. Under bit 4 each absolute difference must also
be strictly smaller than its predecessor. Emit (maximum length, count of longest
subsequences modulo MOD) for each i, distinguishing choices of indices.
"""
SLOPE_A = r"""
    std::vector<std::map<int, std::pair<int, int>>> dp(n);
    auto take = [](auto &v, int len, int count) {
        if (len > v.first)
            v = {len, 0};
        if (len == v.first)
            v.second = (v.second + count) % MOD;
    };
    for (int i = 0; i < n; ++i) {
        dp[i][0] = {1, 1};
        for (int j = std::max(0, i - ((flags & 2) ? 17 : 9)); j < i; ++j) {
            int d = x[i] - x[j];
            if (d)
                for (auto [prev, p] : dp[j]) {
                    if (prev &&
                        (prev * d >= 0 || ((flags & 4) && std::abs(prev) <= std::abs(d))))
                        continue;
                    take(dp[i][d], p.first + 1, p.second);
                }
        }
        std::pair<int, int> best{};
        for (auto [d, p] : dp[i])
            take(best, p.first, p.second);
        out.insert(out.end(), {best.first, best.second});
    }
"""
SLOPE_B = r"""
    int span = 9 + 4 * (flags & 2);
    std::vector<Vec> len(n, Vec(span + 1, 1)), cnt = len;
    for (int j = 0; j < n; ++j) {
        for (int i = j + 1; i < std::min(n, j + span + 1); ++i) {
            if (x[i] == x[j])
                continue;
            int &v = len[i][i - j], &c = cnt[i][i - j];
            v = 2;
            for (int k = std::max(0, j - span); k < j; ++k) {
                if (len[j][j - k] < 2 || (x[k] - x[j]) * (x[i] - x[j]) <= 0)
                    continue;
                if (flags >= 4 && std::abs(x[k] - x[j]) <= std::abs(x[i] - x[j]))
                    continue;
                int value = len[j][j - k] + 1;
                if (value > v) {
                    v = value;
                    c = 0;
                }
                if (value == v)
                    c = (c + cnt[j][j - k]) % MOD;
            }
        }
        int best = *std::max_element(len[j].begin(), len[j].end()), ways = 0;
        for (int a = 0; a <= span; ++a)
            if (len[j][a] == best)
                ways += cnt[j][a];
        out.push_back(best);
        out.push_back(best == 1 ? 1 : ways % MOD);
    }
"""

RING = """
Group x into disjoint chunks of 13 (last may be shorter). Choose a subset of
positions on each circular chunk, no two selected positions at cyclic distance
<=1 (bit 2: <=2). The empty set is allowed. Gain is sum of (x[i]%17 - 4)
over selected positions. Under bit 4 pay 7 once for each distinct x[i]%3
selected. Emit (maximum net gain, number of maximizing subsets) per chunk.
"""
RING_A = r"""
    for (int j = 0; j < n; j += 13) {
        int w = std::min(n - j, 13), best = 0, count = 0;
        for (int mask = 0; mask < (1 << w); ++mask) {
            int score = 0, prior = -1, first = -1, paid = 0, gap = (flags & 2) ? 2 : 1;
            bool legal = true;
            for (int i = 0; i < w; ++i)
                if (mask >> i & 1) {
                    if (prior >= 0 && i - prior <= gap)
                        legal = false;
                    if (first < 0)
                        first = i;
                    prior = i;
                    int v = x[j + i], b = 1 << (v % 3);
                    score += v % 17 - 4;
                    if ((flags & 4) && !(paid & b))
                        score -= 7;
                    paid |= b;
                }
            if (!legal || (first != prior && w + first - prior <= gap))
                continue;
            if (score > best) {
                best = score;
                count = 0;
            }
            if (score == best)
                ++count;
        }
        out.insert(out.end(), {best, count});
    }
"""
RING_B = r"""
    for (int a = 0; a < n; a += 13) {
        int w = std::min(13, n - a), best = 0, count = 0, gap = 1 + ((flags / 2) % 2);
        std::function<void(int, int, int, int)> visit = [&](int pos, int end, int set,
                                                            int score) {
            if (score > best) {
                best = score;
                count = 0;
            }
            count += score == best;
            for (int i = pos; i < end; ++i) {
                int v = x[a + i], b = 1 << (v % 3);
                visit(i + gap + 1, pos ? end : std::min(end, w + i - gap), set | b,
                      score + v % 17 - 4 - ((flags >= 4 && !(set & b)) ? 7 : 0));
            }
        };
        visit(0, w, 0, 0);
        out.insert(out.end(), {best, count});
    }
"""

TEXT = """
After every value map the latest 19 entries (bit 2: 35) to symbols x[i]%5.
Find the longest nonempty substring occurring twice without overlap. Under
bit 4 the later occurrence must instead be the reverse of the earlier one.
Emit (length, number of start-index pairs attaining that length), or (0,0).
"""
TEXT_A = r"""
    for (int end = 0; end < n; ++end) {
        int best = 0, count = 0;
        for (int j = std::max(0, end - ((flags & 2) ? 34 : 18)); j < end; ++j)
            for (int k = j + 1; k <= end; ++k) {
                int l = 0;
                while (k + l <= end && j + l < k && x[j + l] % 5 == x[k + l] % 5)
                    ++l;
                if (flags & 4) {
                    l = 0;
                    while (j + l < k - l && x[j + l] % 5 == x[k - l] % 5)
                        ++l;
                }
                if (l > best) {
                    best = l;
                    count = 0;
                }
                if (l == best && l)
                    ++count;
            }
        out.insert(out.end(), {best, count});
    }
"""
TEXT_B = r"""
    for (int end = 1; end <= n; ++end) {
        int start = std::max(0, end - 19 - 8 * (flags & 2)), len = (end - start) / 2,
            count = 0;
        for (; len > 0; --len) {
            std::map<Vec, int> seen;
            for (int b = start + len; b + len <= end; ++b) {
                Vec left, right;
                for (int j = 0; j < len; ++j) {
                    left.push_back(x[b - len + j] % 5);
                    right.push_back(x[b + j] % 5);
                }
                ++seen[left];
                if (flags >= 4)
                    std::reverse(right.begin(), right.end());
                count += seen[right];
            }
            if (count)
                break;
        }
        out.insert(out.end(), {len, count});
    }
"""

FLOW = """
Each disjoint block of 16 entries (pad final block with zeros) is a 4x4
assignment table in row-major order. Cell v costs v%19. Entries divisible
by 7 are forbidden (bit 2: divisible by 5). Give each row one column, with
no reuse. Under bit 4 exactly one column must be used twice and another
unused, instead. Emit (minimum cost,number of minimizing assignments), or (-1,0).
"""
FLOW_A = r"""
    for (int a = 0; a < n; a += 16) {
        std::map<Vec, std::pair<int, int>> dp;
        dp[Vec(4)] = {0, 1};
        for (int r = 0; r < 4; ++r) {
            decltype(dp) next;
            for (auto [counts, p] : dp)
                for (int c = 0; c < 4; ++c) {
                    int i = a + 4 * r + c;
                    if (i >= n || x[i] % ((flags & 2) ? 5 : 7) == 0 || counts[c] >= 2)
                        continue;
                    Vec state = counts;
                    ++state[c];
                    int value = p.first + x[i] % 19;
                    auto [it, inserted] = next.emplace(state, std::pair{value, 0});
                    auto &q = it->second;
                    if (value < q.first)
                        q = {value, 0};
                    if (value == q.first)
                        q.second += p.second;
                }
            dp.swap(next);
        }
        int best = -1, count = 0;
        for (auto [key, p] : dp)
            if (std::count(key.begin(), key.end(), 2) == ((flags & 4) ? 1 : 0)) {
                if (best < 0 || p.first < best) {
                    best = p.first;
                    count = 0;
                }
                if (p.first == best)
                    count += p.second;
            }
        out.insert(out.end(), {best, count});
    }
"""
FLOW_B = r"""
    for (int a = 0; a < n; a += 16) {
        std::map<int, int> counts;
        for (int s = 0; s < 256; ++s) {
            int total = 0;
            std::set<int> used;
            for (int r = 0; r < 4; ++r) {
                int c = (s >> (2 * r)) % 4, i = a + 4 * r + c;
                if (i >= n || x[i] % (7 - (flags & 2)) == 0) {
                    total = -1;
                    break;
                }
                used.insert(c);
                total += x[i] % 19;
            }
            if (total >= 0 && int(used.size()) == 4 - flags / 4)
                ++counts[total];
        }
        if (counts.empty())
            out.insert(out.end(), {-1, 0});
        else {
            out.push_back(counts.begin()->first);
            out.push_back(counts.begin()->second);
        }
    }
"""


def jobs():
    from .lifetimes import SERVICES

    services = [
        ("optimistic edits", EDIT, EDIT_STUB, EDIT_TEST, EDIT_A, EDIT_B),
        ("ordered futures", ORDER, ORDER_STUB, ORDER_TEST, ORDER_A, ORDER_B),
        ("weak callbacks", EVENT, EVENT_STUB, EVENT_TEST, EVENT_A, EVENT_B),
        ("pinned LRU", CACHE, CACHE_STUB, CACHE_TEST, CACHE_A, CACHE_B),
    ]
    analyses = [
        (
            "Revision-aware median partitions",
            "segmented regression",
            SEGMENT,
            SEG_A,
            SEG_B,
        ),
        (
            "Ordered acknowledgments and nested matches",
            "interval DP",
            PAIR,
            PAIR_A,
            PAIR_B,
        ),
        (
            "Recursive events and parity islands",
            "dynamic connectivity",
            GRAPH,
            GRAPH_A,
            GRAPH_B,
        ),
        (
            "Pinned pages and trimmed ranges",
            "order statistics",
            ORDER_STAT,
            STAT_A,
            STAT_B,
        ),
        (
            "Dependency cancellation and damped oscillations",
            "subsequence counting",
            SLOPE,
            SLOPE_A,
            SLOPE_B,
        ),
        (
            "Range leases and circular placement",
            "circular independent sets",
            RING,
            RING_A,
            RING_B,
        ),
        (
            "Branching history and mirrored motifs",
            "nonoverlapping repeats",
            TEXT,
            TEXT_A,
            TEXT_B,
        ),
        (
            "Parallel exceptions and constrained dispatch",
            "capacitated matching",
            FLOW,
            FLOW_A,
            FLOW_B,
        ),
    ]
    header = '#pragma once\n#include "sdk.hpp"\n'

    def files(service, body):
        return {
            "service.hpp": header + service,
            "analysis.hpp": header
            + "inline Vec analyze(const Vec& x, int flags) {\n    int n = int(x.size());\n    Vec out;\n"
            + body
            + "\n    return out;\n}",
        }

    for i, (name, skill, contract, first, second) in enumerate(analyses):
        kind, desc, stub, test, left, right = (services + SERVICES)[i]
        yield Workload(
            name,
            "Implement the concurrent service and analyze its committed trace.",
            (kind, skill, "C++20 concurrency"),
            desc
            + "\nAll public methods are thread safe. Destruction follows all calls. "
            "analyze receives the nonnegative trace x in order. Flatten pairs in order.\n"
            + contract,
            {
                "sdk.hpp": SDK + (EVENT_SDK if i == 2 else ""),
                "main.cpp": DRIVER.replace("SERVICE_TEST", test),
            },
            files(stub, ""),
            files(left, first),
            files(right, second),
            72,
            tuple(
                (path, f"flags & {bit}", "0")
                for path, bit in [
                    ("service.hpp", 1),
                    ("analysis.hpp", 2),
                    ("analysis.hpp", 4),
                ]
            ),
        )
