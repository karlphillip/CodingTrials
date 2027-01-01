"""Cross-key concurrency, callbacks and deterministic trace optimization."""

from domains.scale import Burst, faults

from .coordination import SDK

DRIVER = r"""
#include "types.hpp"
#include "service.hpp"
#include "route.hpp"

static Vec exercise(unsigned seed, int n, int flags) {
    auto pick = [&](int limit) {
        seed = 1664525u * seed + 1013904223u;
        return int(seed >> 8) % limit;
    };
    std::promise<void> entered, resume;
    auto ready = entered.get_future(), release = resume.get_future();
    auto pause = [&] {
        entered.set_value();
        release.wait();
    };
    Vec x;
    /*exercise*/
    return x;
}
Row solve(const Row &input) {
    int n = input.at(1), flags = input.at(2);
    if (!n)
        return {0};
    auto x = exercise(input.at(0), n, flags);
    if (x.empty())
        return {-1};
    auto y = route(x, flags);
    Row row;
    for (auto seq : {&x, &y}) {
        long long a = 0, b = 0;
        for (int v : *seq) {
            a = (a * 65537 + v) % 1000000007;
            b = (b * 193 + v) % 1000000009;
        }
        row.insert(row.end(), {double(seq->size()), double(a), double(b)});
    }
    return row;
}
"""

TRANSFER = """
Ledger has 8 accounts initially 10. adjust(k,d) atomically adds d to k
and returns its new balance. read(k) returns a snapshot by value.
move(a,b,f) for distinct accounts captures both balances atomically,
calls f(A,B) exactly once and then attempts an atomic transfer from a to b
of the returned amount. Reject negative amounts, overdraws or ANY intervening
write to a. With mask 3 also reject any intervening write to b. Otherwise
credit b's live balance. Even zero writes and restoration invalidate a
snapshot. Exceptions propagate. The callback may reenter the ledger.
"""
TRANSFER_STUB = r"""
struct Ledger {
    explicit Ledger(int) {}
    int read(int) { return 0; }
    int adjust(int, int) { return 0; }
    bool move(int, int, std::function<int(int, int)>) { return false; }
};
"""
TRANSFER_TEST = r"""
    Ledger book(flags);
    auto f = std::async(std::launch::async, [&] {
        return book.move(0, 1, [&](int a, int b) {
            pause();
            return (a + b) / 4;
        });
    });
    while (ready.wait_for(std::chrono::milliseconds(1)) != std::future_status::ready)
        if (f.wait_for(std::chrono::seconds(0)) == std::future_status::ready)
            return {};
    x.push_back(book.adjust(7, 3));
    book.adjust(1, 1);
    book.adjust(1, -1);
    resume.set_value();
    x.push_back(f.get());
    for (int i = 0; i < n; ++i) {
        int a = pick(8), b = (a + 1 + pick(7)) % 8, r = pick(6);
        x.push_back(book.adjust(a, 1 + pick(4)));
        try {
            bool ok = book.move(a, b, [&](int u, int v) {
                if (r == 0) {
                    book.adjust(a, 1);
                    book.adjust(a, -1);
                }
                if (r == 1)
                    book.adjust(b, 2);
                if (r == 2)
                    throw 7;
                return r == 3 ? u + 1 : (u + v) % 8;
            });
            x.push_back(ok);
        } catch (int e) {
            x.push_back(e);
        }
        x.push_back(book.read(a));
        x.push_back(book.read(b));
    }
"""
TRANSFER_A = r"""
class Ledger {
    struct Cell {
        int value = 10, version = 0;
    };
    Cell cells[8];
    std::mutex lock;
    bool strict;

  public:
    explicit Ledger(int flags) : strict((flags & 3) == 3) {}
    int read(int k) {
        std::lock_guard g(lock);
        return cells[k].value;
    }
    int adjust(int k, int d) {
        std::lock_guard g(lock);
        ++cells[k].version;
        return cells[k].value += d;
    }
    bool move(int a, int b, std::function<int(int, int)> fn) {
        std::unique_lock g(lock);
        auto u = cells[a], v = cells[b];
        g.unlock();
        int d = fn(u.value, v.value);
        g.lock();
        if (d < 0 || d > u.value || cells[a].version != u.version ||
            (strict && cells[b].version != v.version))
            return false;
        cells[a].value -= d;
        cells[b].value += d;
        ++cells[a].version;
        ++cells[b].version;
        return true;
    }
};
"""
TRANSFER_B = r"""
class Ledger {
    using P = std::shared_ptr<const int>;
    P v[8];
    std::mutex mu[8];
    bool both;

  public:
    explicit Ledger(int flags) : both((flags & 3) == 3) {
        for (auto &p : v)
            p = std::make_shared<int>(10);
    }
    int read(int i) {
        std::lock_guard l(mu[i]);
        return *v[i];
    }
    int adjust(int i, int d) {
        std::lock_guard l(mu[i]);
        v[i] = std::make_shared<int>(*v[i] + d);
        return *v[i];
    }
    bool move(int a, int b, std::function<int(int, int)> fn) {
        P first, second;
        {
            std::scoped_lock l(mu[a], mu[b]);
            first = v[a];
            second = v[b];
        }
        int d = fn(*first, *second);
        std::scoped_lock l(mu[a], mu[b]);
        if (first != v[a] || (both && second != v[b]) || d < 0 || d > *first)
            return false;
        auto left = std::make_shared<int>(*first - d),
             right = std::make_shared<int>(*v[b] + d);
        v[a] = left;
        v[b] = right;
        return true;
    }
};
"""

FLIGHT = """
Cache has 8 independent keys. load(k,fn) returns shared_future<int>. On a
miss it registers a future, then runs fn synchronously once and resolves
that future with its result or the original exception. On a hit, even during
loading, return the existing future immediately without calling fn.
Keep successful results. Discard failed entries before returning unless
mask 3 is active. clear(k) atomically detaches the current entry (if any)
without affecting its issued futures. A stale completion must never affect
a newer entry. fn can reenter for any key, including the same one.
"""
FLIGHT_STUB = r"""
class Cache {
  public:
    explicit Cache(int) {}
    void clear(int) {}
    std::shared_future<int> load(int, std::function<int()>) { return {}; }
};
"""
FLIGHT_TEST = r"""
    Cache c(flags);
    auto fetch = [&](std::shared_future<int> h) {
        if (!h.valid())
            return -1;
        try {
            return h.get();
        } catch (int e) {
            return e + 200;
        }
    };
    auto task = std::async(std::launch::async, [&] {
        return c.load(0, [&]() -> int {
            pause();
            throw 4;
        });
    });
    while (ready.wait_for(std::chrono::milliseconds(1)) != std::future_status::ready)
        if (task.wait_for(std::chrono::seconds(0)) == std::future_status::ready)
            return {};
    auto old = c.load(0, [] { return 9; });
    x.push_back(fetch(c.load(1, [] { return 17; })));
    c.clear(0);
    auto now = c.load(0, [] { return 77; });
    resume.set_value();
    x.push_back(fetch(task.get()));
    x.push_back(fetch(old));
    x.push_back(fetch(now));
    x.push_back(fetch(c.load(0, [] { return 33; })));
    for (int i = 0; i < n; ++i) {
        int key = pick(8), v = pick(90) + 1;
        c.clear(key);
        auto h = c.load(key, [&] {
            if (i % 4 == 1) {
                c.clear(key);
                c.load(key, [&] { return v + 1; });
            }
            if (i % 3 == 0)
                throw v;
            return v;
        });
        x.push_back(fetch(h));
        x.push_back(fetch(c.load(key, [&] { return v + 3; })));
    }
"""
FLIGHT_A = r"""
class Cache {
    struct Node {
        std::promise<int> p;
        std::shared_future<int> future = p.get_future().share();
    };
    std::shared_ptr<Node> entries[8];
    std::mutex m;
    bool sticky;

  public:
    explicit Cache(int flags) : sticky((flags & 3) == 3) {}
    void clear(int k) {
        std::lock_guard l(m);
        entries[k].reset();
    }
    std::shared_future<int> load(int k, std::function<int()> fn) {
        std::unique_lock l(m);
        if (entries[k])
            return entries[k]->future;
        auto e = entries[k] = std::make_shared<Node>();
        l.unlock();
        try {
            e->p.set_value(fn());
        } catch (...) {
            e->p.set_exception(std::current_exception());
            l.lock();
            if (!sticky && entries[k] == e)
                entries[k].reset();
        }
        return e->future;
    }
};
"""
FLIGHT_B = r"""
class Cache {
    struct Key {
        std::mutex m;
        int version = 0;
        std::shared_future<int> h;
    } slots[8];
    bool remember;

  public:
    explicit Cache(int flags) : remember((flags & 3) == 3) {}
    void clear(int k) {
        auto &s = slots[k];
        std::lock_guard l(s.m);
        ++s.version;
        s.h = {};
    }
    std::shared_future<int> load(int k, std::function<int()> fn) {
        auto &s = slots[k];
        std::promise<int> p;
        auto h = p.get_future().share();
        int version;
        {
            std::lock_guard g(s.m);
            if (s.h.valid())
                return s.h;
            version = ++s.version;
            s.h = h;
        }
        try {
            p.set_value(fn());
        } catch (...) {
            std::lock_guard g(s.m);
            if (!remember && s.version == version)
                s.h = {};
            p.set_exception(std::current_exception());
        }
        return h;
    }
};
"""

DRAIN = """
Mailbox has 4 FIFO lanes of capacity 3, or 6 with mask 3. push(k,p)
appends *p, taking ownership only on success. Reject null or full.
drain(k,fn) reserves the oldest item, invokes fn(value), then consumes
the item on true or restores it to the front on false or exception.
Propagate exceptions after restoration. Return true only if consumed.
A reservation occupies capacity. A concurrent or recursive drain of a
reserved lane returns false immediately, as does draining an empty lane.
The callback can push or drain any lane.
"""
DRAIN_STUB = r"""
struct Mailbox {
    explicit Mailbox(int) {}
    bool push(int, std::unique_ptr<int> &) { return false; }
    bool drain(int, std::function<bool(int)>) { return false; }
};
"""
DRAIN_TEST = r"""
    Mailbox box(flags);
    auto add = [&](int k, int v) {
        auto p = std::make_unique<int>(v);
        bool ok = box.push(k, p);
        return int(ok) + 2 * int(bool(p));
    };
    auto take = [&](int k) {
        int seen = 0;
        bool ok = box.drain(k, [&](int v) {
            seen = v;
            return true;
        });
        return 2 * seen + int(ok);
    };
    x.push_back(add(0, 5));
    auto started = std::async(std::launch::async, [&] {
        return box.drain(0, [&](int) {
            pause();
            return false;
        });
    });
    while (ready.wait_for(std::chrono::milliseconds(1)) != std::future_status::ready)
        if (started.wait_for(std::chrono::seconds(0)) == std::future_status::ready)
            return {};
    x.push_back(add(2, 7));
    x.push_back(take(2));
    x.push_back(take(0));
    for (int i = 1; i <= 6; ++i)
        x.push_back(add(0, 10 + i));
    resume.set_value();
    x.push_back(started.get());
    for (int i = 0; i < n; ++i) {
        int k = pick(4), v = 1 + pick(90);
        x.push_back(add(k, v));
        try {
            bool ok = box.drain(k, [&](int u) {
                x.push_back(u);
                x.push_back(add(k, v + 1));
                if (i % 5 == 1)
                    throw 7;
                return i % 3 != 0;
            });
            x.push_back(ok);
        } catch (int e) {
            x.push_back(e);
        }
        x.push_back(take((k + 1) % 4));
    }
    for (int i = 0; i < 24; ++i)
        x.push_back(take(i % 4));
"""
DRAIN_A = r"""
class Mailbox {
    std::mutex m;
    bool busy[4]{};
    std::deque<std::unique_ptr<int>> q[4];
    size_t cap;

  public:
    explicit Mailbox(int flags) : cap((flags & 3) == 3 ? 6 : 3) {}
    bool push(int k, std::unique_ptr<int> &p) {
        std::lock_guard g(m);
        if (!p || q[k].size() == cap)
            return false;
        q[k].push_back(std::move(p));
        return true;
    }
    bool drain(int k, std::function<bool(int)> fn) {
        std::unique_lock g(m);
        if (busy[k] || q[k].empty())
            return false;
        busy[k] = true;
        int value = *q[k].front();
        g.unlock();
        bool ok;
        try {
            ok = fn(value);
        } catch (...) {
            g.lock();
            busy[k] = false;
            throw;
        }
        g.lock();
        busy[k] = false;
        if (ok)
            q[k].pop_front();
        return ok;
    }
};
"""
DRAIN_B = r"""
class Mailbox {
    struct Lane {
        std::mutex m;
        std::deque<int> work;
        bool active = false;
    } lanes[4];
    size_t capacity;

  public:
    explicit Mailbox(int flags) : capacity((flags & 3) == 3 ? 6 : 3) {}
    bool push(int k, std::unique_ptr<int> &p) {
        Lane &a = lanes[k];
        std::lock_guard g(a.m);
        if (!p || a.work.size() + a.active >= capacity)
            return false;
        a.work.push_back(*p);
        p.reset();
        return true;
    }
    bool drain(int k, std::function<bool(int)> fn) {
        Lane &a = lanes[k];
        int v;
        {
            std::lock_guard l(a.m);
            if (a.work.empty() || a.active)
                return false;
            a.active = true;
            v = a.work.front();
            a.work.pop_front();
        }
        bool done = false;
        std::exception_ptr err;
        try {
            done = fn(v);
        } catch (...) {
            err = std::current_exception();
        }
        {
            std::lock_guard l(a.m);
            if (!done)
                a.work.push_front(v);
            a.active = false;
        }
        if (err)
            std::rethrow_exception(err);
        return done;
    }
};
"""

SLOTS = """
Exchange owns four lanes. Each accepts 3 outstanding reservations (5
with mask 3). run(k,fn) reserves a FIFO position or returns false without
calling fn if full. Execute fn() exactly once for accepted calls, including
nested calls. Publish its int only when all preceding reservations in that
lane have resolved. An exception skips that position and is rethrown to its
caller. Publish every available prefix before returning true or rethrowing.
Completed but unpublished positions count against capacity. take(k) removes
and returns the oldest published value, or -1. Published values do not count
against capacity. Do not wait for a predecessor to finish.
"""
SLOTS_STUB = r"""
struct Exchange {
    explicit Exchange(int) {}
    bool run(int, std::function<int()>) { return false; }
    int take(int) { return -1; }
};
"""
SLOTS_TEST = r"""
    Exchange ex(flags);
    auto blocked = std::async(std::launch::async, [&] {
        return ex.run(0, [&] {
            pause();
            return 5;
        });
    });
    while (ready.wait_for(std::chrono::milliseconds(1)) != std::future_status::ready)
        if (blocked.wait_for(std::chrono::seconds(0)) == std::future_status::ready)
            return {};
    x.push_back(ex.run(1, [] { return 11; }));
    x.push_back(1 + ex.take(1));
    for (int i = 0; i < 6; ++i)
        x.push_back(ex.run(0, [i] { return i + 10; }));
    x.push_back(1 + ex.take(0));
    resume.set_value();
    x.push_back(blocked.get());
    for (int i = 0; i < n; ++i) {
        int k = pick(4), v = pick(90);
        try {
            x.push_back(ex.run(k, [&] {
                ex.run(k, [&] { return v + 1; });
                if (i % 3 == 0)
                    throw 12;
                return v;
            }));
        } catch (int e) {
            x.push_back(e);
        }
        x.push_back(1 + ex.take(k));
        x.push_back(1 + ex.take(k));
    }
    for (int i = 0; i < 20; ++i)
        x.push_back(1 + ex.take(i % 4));
"""
SLOTS_A = r"""
class Exchange {
    struct Slot {
        bool done = false;
        std::optional<int> value;
    };
    std::mutex m;
    std::deque<std::shared_ptr<Slot>> pending[4];
    std::deque<int> output[4];
    size_t cap;

  public:
    explicit Exchange(int flags) : cap((flags & 3) == 3 ? 5 : 3) {}
    int take(int k) {
        std::lock_guard l(m);
        auto &q = output[k];
        if (q.empty())
            return -1;
        int v = q.front();
        q.pop_front();
        return v;
    }
    bool run(int k, std::function<int()> f) {
        auto p = std::make_shared<Slot>();
        auto &q = pending[k];
        {
            std::lock_guard l(m);
            if (q.size() >= cap)
                return false;
            q.push_back(p);
        }
        std::exception_ptr err;
        std::optional<int> value;
        try {
            value = f();
        } catch (...) {
            err = std::current_exception();
        }
        std::lock_guard l(m);
        p->value = value;
        p->done = true;
        while (!q.empty() && q.front()->done) {
            if (q.front()->value)
                output[k].push_back(*q.front()->value);
            q.pop_front();
        }
        if (err)
            std::rethrow_exception(err);
        return true;
    }
};
"""
SLOTS_B = r"""
class Exchange {
    struct Lane {
        std::mutex m;
        int in = 0, out = 0;
        std::map<int, std::optional<int>> arrivals;
        std::deque<int> delivered;
    } lanes[4];
    int cap;

  public:
    explicit Exchange(int flags) : cap((flags & 3) == 3 ? 5 : 3) {}
    int take(int k) {
        auto &a = lanes[k];
        std::lock_guard g(a.m);
        if (a.delivered.empty())
            return -1;
        int n = a.delivered.front();
        a.delivered.pop_front();
        return n;
    }
    bool run(int k, std::function<int()> f) {
        auto &a = lanes[k];
        std::unique_lock l(a.m);
        if (a.in - a.out == cap)
            return false;
        int ticket = a.in++;
        l.unlock();
        std::optional<int> value;
        std::exception_ptr err;
        try {
            value = f();
        } catch (...) {
            err = std::current_exception();
        }
        l.lock();
        a.arrivals[ticket] = value;
        while (a.arrivals.count(a.out)) {
            auto v = a.arrivals.at(a.out);
            if (v)
                a.delivered.push_back(*v);
            a.arrivals.erase(a.out++);
        }
        if (err)
            std::rethrow_exception(err);
        return true;
    }
};
"""

ROUTE = """
The driver also checks an optimal partition of the emitted trace x.
In edges.hpp implement weight(x,i,j,flags) on the nonempty half-open
segment [i,j). In route.hpp partition x into nonempty contiguous segments
of length at most 11 (17 with mask 1). The segment color is weight modulo
3 (modulo 4 with mask 2). Adjacent colors must differ. With mask 6 the
last and first colors must also differ, including for a single segment.
Minimize total weight plus 5 per segment with mask 4. Count all optimal
cut sets modulo 1000003. Return {minimum,count}, or {-1,0} if impossible.
All service calls are thread safe. While a callback is paused, independent
work must complete before it is released. Destruction follows all calls.
"""
FORWARD = r"""
inline Vec route(const Vec &x, int flags) {
    int n = int(x.size()), w = (flags & 1) ? 17 : 11, c = (flags & 2) ? 4 : 3;
    int fee = (flags & 4) ? 5 : 0;
    bool wrap = (flags & 6) == 6;
    using Pair = std::pair<int, int>;
    Pair best = {1000000000, 0};
    auto update = [](Pair &p, int v, int ways) {
        if (p.first > v)
            p = {v, ways};
        else if (p.first == v)
            p.second = (p.second + ways) % MOD;
    };
    for (int first = 0; first < c; first++) {
        std::vector<std::vector<Pair>> dp(n + 1, std::vector<Pair>(c, {1000000000, 0}));
        for (int i = 0; i < n; i++)
            for (int j = i + 1; j <= std::min(n, i + w); j++) {
                int v = weight(x, i, j, flags), b = v % c;
                if (!i && first == b)
                    update(dp[j][b], v + fee, 1);
                for (int a = 0; a < c; a++)
                    if (a != b && dp[i][a].first < 1000000000)
                        update(dp[j][b], dp[i][a].first + v + fee, dp[i][a].second);
            }
        for (int a = 0; a < c; a++)
            if (!wrap || a != first)
                update(best, dp[n][a].first, dp[n][a].second);
    }
    return {best.first == 1000000000 ? -1 : best.first, best.second};
}
"""
BACKWARD = r"""
inline Vec route(const Vec &x, int flags) {
    int n = int(x.size()), limit = (flags & 1) ? 17 : 11, colors = 3 + !!(flags & 2);
    int fee = flags & 4 ? 5 : 0, inf = 1000000000;
    bool cycle = (flags & 6) == 6;
    int answer = inf, ways = 0;
    for (int first = 0; first < colors; ++first) {
        std::vector<Vec> val(n + 1, Vec(colors + 1, inf)), cnt(n + 1, Vec(colors + 1));
        for (int last = 0; last < colors; ++last)
            if (!cycle || last != first) {
                val[n][last] = 0;
                cnt[n][last] = 1;
            }
        for (int i = n - 1; i >= 0; --i) {
            for (int j = i + 1; j <= n && j - i <= limit; ++j) {
                int price = weight(x, i, j, flags), color = price % colors;
                if ((!i && color != first) || val[j][color] == inf)
                    continue;
                int total = price + fee + val[j][color];
                for (int p = 0; p <= colors; ++p)
                    if (p != color) {
                        if (val[i][p] > total) {
                            val[i][p] = total;
                            cnt[i][p] = 0;
                        }
                        if (val[i][p] == total)
                            cnt[i][p] = (cnt[i][p] + cnt[j][color]) % MOD;
                    }
            }
        }
        if (val[0][colors] < answer) {
            answer = val[0][colors];
            ways = 0;
        }
        if (val[0][colors] == answer)
            ways = (ways + cnt[0][colors]) % MOD;
    }
    return {answer == inf ? -1 : answer, ways};
}
"""
EDGE_RULES = (
    (
        "sum of absolute deviations from a lower median",
        "Vec v(x.begin()+i,x.begin()+j);std::sort(v.begin(),v.end());for(int z:v)a+=std::abs(z-v[(v.size()-1)/2]);",
        "a=1000000000;for(int u=i;u<j;++u){int b=0;for(int p=i;p<j;++p)b+=std::abs(x[p]-x[u]);a=std::min(a,b);}",
    ),
    (
        "number of strictly inverted index pairs",
        "for(int u=i;u<j;u++)for(int v=u+1;v<j;v++)a+=x[u]>x[v];",
        "std::multiset<int> s;for(int p=j;p-->i;){a+=std::distance(s.begin(),s.lower_bound(x[p]));s.insert(x[p]);}",
    ),
    (
        "sum of squared frequencies of distinct values",
        "std::map<int,int> h;for(int u=i;u<j;++u)a+=2*(h[x[u]]++)+1;",
        "for(int u=i;u<j;++u)a+=std::count(x.begin()+i,x.begin()+j,x[u]);",
    ),
    (
        "maximum sum over nonempty contiguous subsequences of x[t]%11 - 5, plus 5",
        "int b=0;a=-5;for(int t=i;t<j;++t){b=std::max(0,b)+x[t]%11-5;a=std::max(a,b);}a+=5;",
        "for(int u=i;u<j;u++){int v=5;for(int t=u;t<j;++t){v+=x[t]%11-5;a=std::max(a,v);}}",
    ),
)


def jobs():
    sources = [
        (
            "Atomic transfers under contention",
            "optimistic commit",
            TRANSFER,
            TRANSFER_STUB,
            TRANSFER_TEST,
            TRANSFER_A,
            TRANSFER_B,
        ),
        (
            "Overlapping cache generations",
            "shared futures",
            FLIGHT,
            FLIGHT_STUB,
            FLIGHT_TEST,
            FLIGHT_A,
            FLIGHT_B,
        ),
        (
            "Reserved queue rollbacks",
            "move-only ownership",
            DRAIN,
            DRAIN_STUB,
            DRAIN_TEST,
            DRAIN_A,
            DRAIN_B,
        ),
        (
            "Out-of-order completion fences",
            "ordered publication",
            SLOTS,
            SLOTS_STUB,
            SLOTS_TEST,
            SLOTS_A,
            SLOTS_B,
        ),
    ]
    header = '#pragma once\n#include "sdk.hpp"\n'

    def files(service, edges, route):
        return {
            "service.hpp": header + service,
            "edges.hpp": header
            + "inline int weight(const Vec& x,int i,int j,int flags){int a=0;"
            + edges
            + "return a+1+((flags & 5) == 5?j-i:0);}",
            "route.hpp": '#pragma once\n#include "edges.hpp"\n' + route,
        }

    for (title, skill, contract, stub, test, left, right), (rule, edge, other) in zip(
        sources, EDGE_RULES, strict=True
    ):
        starter = files(stub, "", "inline Vec route(const Vec&,int){return {};}")
        starter["edges.hpp"] = (
            header + "inline int weight(const Vec&,int,int,int){return 0;}"
        )
        yield Burst(
            title,
            "Implement the service and optimize contiguous trace segments.",
            (skill, "concurrent progress", "cyclic segmentation"),
            contract
            + ROUTE
            + "Weight is 1 plus the "
            + rule
            + ". Add the segment length under mask 5.",
            {"sdk.hpp": SDK, "main.cpp": DRIVER.replace("/*exercise*/", test)},
            starter,
            files(left, edge, FORWARD),
            files(right, other, BACKWARD),
            48,
            faults("service.hpp", "edges.hpp", "route.hpp"),
        )
