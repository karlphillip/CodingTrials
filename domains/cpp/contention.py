"""Concurrent histories with state, ownership and progress oracles."""

from .coordination import SDK
from domains.scenarios import scenario

DRIVER = r"""
#include "types.hpp"
#include <barrier>
#include "sdk.hpp"
#include "service.hpp"

template <class F> static Vec race(F op) {
    std::barrier gate(3);
    Vec result(3);
    auto call = [&](int i) {
        gate.arrive_and_wait();
        result[i] = op(i);
    };
    std::thread a(call, 0), b(call, 1);
    call(2);
    a.join();
    b.join();
    return result;
}

Row solve(const Row &row) {
    unsigned seed = row[0];
    int n = row[1], flags = row[2];
    if (!n)
        return {0};
    auto pick = [&](int m) {
        seed = 1664525u * seed + 1013904223u;
        return int((seed >> 8) % m);
    };
    Vec x;
    { /*scenario*/ }
    long long a = 0, b = 0;
    for (int v : x) {
        a = (a * 65537 + v + 1000000007) % 1000000007;
        b = (b * 193 + v + 1000000009) % 1000000009;
    }
    return {double(x.size()), double(a), double(b)};
}
"""
LEASE = """
Index stores 8 keys initially absent. read(k) returns a shared immutable
handle to that version or null. A successful put(k,value) installs a NEW
object even on equal values, returning true. Negative values fail under
mask 3. erase(k) returns whether an entry existed. The index must release
retired versions immediately. Clients keep snapshots alive independently.
change(k,fn) snapshots k, returns false if absent, else calls fn once
with the value outside any lock and installs its result under put rules
only if no successful write to k occurred since the snapshot. Mask 5
also invalidates on writes to the paired key k^1. Mask 6 instead watches
all keys. Erasing an absent key isn't a write. Exceptions propagate with
no outer commit. Callbacks may reenter, including on the same key.
"""
LEASE_STUB = r"""
struct Index {
    explicit Index(int) {}
    Handle read(int) { return {}; }
    bool erase(int) { return false; }
    bool put(int, int) { return false; }
    bool change(int, std::function<int(int)>) { return false; }
};
"""
LEASE_TEST = r"""
    Index s(flags);
    s.put(0, 7);
    auto v =
        race([&](int i) { return int(s.change(0, [&](int old) { return old + i + 1; })); });
    int final = 0;
    for (int i = 0; i < 3; i++)
        final += v[i] * (i + 1);
    auto read = [&](int k) {
        auto p = s.read(k);
        return p ? *p : -99;
    };
    x.push_back(final > 0 && read(0) == 7 + final);
    for (int i = 0; i < n; ++i) {
        int k = pick(8), r = i % 6;
        s.put(k, 3 + pick(10));
        auto p = s.read(k);
        std::weak_ptr<const int> w = p;
        try {
            x.push_back(s.change(k, [&](int u) {
                if (r == 0)
                    s.put(k ^ 1, 17);
                if (r == 1)
                    s.put(k ^ 2, 10);
                if (r == 2) {
                    s.erase(k);
                    s.put(k, u);
                }
                if (r == 3)
                    throw 8;
                return r == 4 ? -3 : u + 1;
            }));
        } catch (int e) {
            x.push_back(e);
        }
        x.push_back(p ? *p : -99);
        x.push_back(read(k));
        x.push_back(s.read(k) == p);
        p.reset();
        x.push_back(w.expired());
        if (i % 3 == 0)
            x.push_back(s.erase(k));
    }
"""
LEASE_A = r"""
class Index {
    std::mutex m;
    Handle data[8];
    int rev[8]{}, flags;
    int epoch(int k) {
        if ((flags & 6) == 6)
            return std::accumulate(rev, rev + 8, 0);
        return rev[k] + (((flags & 5) == 5) ? rev[k ^ 1] : 0);
    }
    bool write(int k, int val) {
        if ((flags & 3) == 3 && val < 0)
            return false;
        data[k] = std::make_shared<const int>(val);
        ++rev[k];
        return true;
    }

  public:
    explicit Index(int f) : flags(f) {}
    Handle read(int k) {
        std::lock_guard g(m);
        return data[k];
    }
    bool put(int k, int v) {
        std::lock_guard g(m);
        return write(k, v);
    }
    bool erase(int k) {
        std::lock_guard g(m);
        if (!data[k])
            return false;
        data[k].reset();
        ++rev[k];
        return true;
    }
    bool change(int k, std::function<int(int)> fn) {
        std::unique_lock g(m);
        if (!data[k])
            return false;
        int before = epoch(k), v = *data[k];
        g.unlock();
        int u = fn(v);
        g.lock();
        return before == epoch(k) && write(k, u);
    }
};
"""
LEASE_B = r"""
class Index {
    std::mutex mutex;
    std::map<int, Handle> live;
    int versions[8]{};
    bool global, pair, positive;
    void touch(int k) {
        for (int i = 0; i < 8; i++)
            if (i == k || global || (pair && i / 2 == k / 2))
                ++versions[i];
    }
    bool replace(int k, int v) {
        if (positive && v < 0)
            return false;
        live[k] = Handle(new int(v));
        touch(k);
        return true;
    }

  public:
    explicit Index(int f)
        : global((f & 6) == 6), pair((f & 5) == 5), positive((f & 3) == 3) {}
    Handle read(int k) {
        std::lock_guard g(mutex);
        return live.count(k) ? live.at(k) : nullptr;
    }
    bool erase(int k) {
        std::lock_guard g(mutex);
        if (!live.erase(k))
            return false;
        touch(k);
        return true;
    }
    bool put(int k, int v) {
        std::lock_guard g(mutex);
        return replace(k, v);
    }
    bool change(int k, std::function<int(int)> f) {
        int v, token;
        {
            std::lock_guard g(mutex);
            if (!live.count(k))
                return false;
            token = versions[k];
            v = *live[k];
        }
        int value = f(v);
        std::lock_guard g(mutex);
        return token == versions[k] && replace(k, value);
    }
};
"""

ARENA = """
Arena owns 64 cells, initially free. reserve(length,alignment) takes a
contiguous span starting at a multiple of alignment, or returns -1.
Choose the lowest feasible start. Under mask 3 choose the shortest
maximal free run that fits after alignment, then lowest start. Mask 5
reverses the address tie/order (choose highest aligned start instead).
Return token 64*generation+start, with generation per start increasing
from 1 on each successful reservation there. release(token) releases
exactly that live generation and returns true, or returns false for a
stale or invalid token. resize(token,length) atomically resizes in place
without moving or changing the token. Reject invalid tokens, collisions,
out of bounds, and under mask 6 any growth over twice the old length.
Failure leaves the span intact. Lengths 1..64, alignments 1,2,4,8.
"""
ARENA_STUB = r"""
struct Arena {
    explicit Arena(int) {}
    int reserve(int, int) { return -1; }
    bool release(int) { return false; }
    bool resize(int, int) { return false; }
};
"""
ARENA_TEST = r"""
    Arena a(flags);
    auto slots = race([&](int) { return a.reserve(16, 8); });
    std::sort(slots.begin(), slots.end());
    for (int t : slots) {
        x.push_back(t);
        x.push_back(a.release(t));
    }
    int t = a.reserve(2, 2);
    x.push_back(a.resize(t, 7));
    a.release(t);
    Vec old;
    for (int i = 0; i < n; ++i) {
        int size = 1 + pick(13), align = 1 << pick(4);
        int h = a.reserve(size, align);
        x.push_back(h);
        old.push_back(h);
        x.push_back(a.release(t));
        if (i % 2 == 0)
            x.push_back(a.resize(old[pick(old.size())], size + 3));
        if (i % 3 != 0)
            x.push_back(a.release(old[pick(old.size())]));
    }
"""
ARENA_A = r"""
class Arena {
    std::mutex m;
    int flags, gen[64]{}, len[64]{};
    bool used[64]{};
    bool valid(int h) { return h >= 0 && len[h % 64] && gen[h % 64] == h / 64; }

  public:
    explicit Arena(int f) : flags(f) {}
    int reserve(int n, int a) {
        std::lock_guard g(m);
        std::pair<int, int> best{100, 0};
        int win = -1;
        for (int l = 0; l < 64;) {
            if (used[l]) {
                l++;
                continue;
            }
            int r = l;
            while (r < 64 && !used[r])
                ++r;
            for (int p = (l + a - 1) / a * a; p + n <= r; p += a) {
                std::pair<int, int> score{(flags & 3) == 3 ? r - l : 0,
                                          (flags & 5) == 5 ? -p : p};
                if (score < best) {
                    best = score;
                    win = p;
                }
            }
            l = r;
        }
        if (win < 0)
            return -1;
        std::fill_n(used + win, n, true);
        len[win] = n;
        return 64 * ++gen[win] + win;
    }
    bool release(int h) {
        std::lock_guard g(m);
        if (!valid(h))
            return false;
        int p = h % 64;
        std::fill_n(used + p, len[p], false);
        len[p] = 0;
        return true;
    }
    bool resize(int h, int n) {
        std::lock_guard g(m);
        if (!valid(h))
            return false;
        int p = h % 64;
        if (p + n > 64 || ((flags & 6) == 6 && n > 2 * len[p]))
            return false;
        for (int i = p + len[p]; i < p + n; i++)
            if (used[i])
                return false;
        std::fill_n(used + p, len[p], false);
        std::fill_n(used + p, n, true);
        len[p] = n;
        return true;
    }
};
"""
ARENA_B = r"""
class Arena {
    std::mutex mutex;
    int generation[64]{}, f;
    std::map<int, int> live;
    bool valid(int t) { return t >= 0 && live.count(t % 64) && generation[t % 64] == t / 64; }

  public:
    explicit Arena(int flags) : f(flags) {}
    int reserve(int n, int a) {
        std::lock_guard g(mutex);
        int left = 0, score = 65, w = -1;
        auto visit = [&](int end) {
            if (end - left < n)
                return;
            int lo = (left + a - 1) / a * a, hi = (end - n) / a * a;
            int rank = (f & 3) == 3 ? end - left : 0;
            if (lo <= hi && (rank < score || ((f & 5) == 5 && rank == score))) {
                w = (f & 5) == 5 ? hi : lo;
                score = rank;
            }
        };
        for (auto [start, count] : live) {
            visit(start);
            left = start + count;
        }
        visit(64);
        if (w < 0)
            return -1;
        live[w] = n;
        return ++generation[w] * 64 + w;
    }
    bool release(int t) {
        std::lock_guard g(mutex);
        return valid(t) && live.erase(t % 64);
    }
    bool resize(int t, int n) {
        std::lock_guard g(mutex);
        if (!valid(t))
            return false;
        auto it = live.find(t % 64), next = std::next(it);
        if (((f & 6) == 6 && 2 * it->second < n) ||
            it->first + n > (next == live.end() ? 64 : next->first))
            return false;
        it->second = n;
        return true;
    }
};
"""

JOBS = """
Scheduler owns 12 jobs. Initially all pending. Jobs 0..3 have no parents.
Every other job i depends on i-4 and, under mask 3, also 4*(i/4-1)+(i+1)%4
(integer division). claim() starts a pending job whose parents have all
succeeded. Select the least number of prior failed attempts, then lowest
ID (highest ID with mask 5). Return 16*attempt+ID, attempts per job start
at 1. Return -1 if none. finish(token,success) accepts only a current
running attempt. On failure return the job to pending unless this is
attempt 2 (3 under mask 6), in which case cancel it. A success is final.
cancel(id) cancels any pending or running job. Cancellation immediately
cancels ALL transitive dependents including running ones and invalidates
tokens. Both methods return true iff accepted. state(id) returns 0 pending,
1 running, 2 succeeded, 3 canceled. Operations are linearizable.
"""
JOBS_STUB = r"""
struct Scheduler {
    explicit Scheduler(int) {}
    int claim() { return -1; }
    bool finish(int, bool) { return false; }
    bool cancel(int) { return false; }
    int state(int) { return -1; }
};
"""
JOBS_TEST = r"""
    Scheduler s(flags);
    auto r = race([&](int) { return s.claim(); });
    std::sort(r.begin(), r.end());
    x = r;
    for (int t : r)
        x.push_back(s.finish(t, true));
    for (int i = 0; i < 8; i++) {
        int id = s.claim();
        x.push_back(id);
        if (id >= 0)
            x.push_back(s.finish(id, i % 3 != 0));
    }
    for (int i = 0; i < 12; i++)
        x.push_back(s.state(i));
    Scheduler q(flags);
    for (int i = 0; i < 3; i++) {
        int t = q.claim();
        x.push_back(t);
        x.push_back(q.finish(t, false));
    }
    for (int i = 0; i < 8; i++) {
        int t = q.claim();
        x.push_back(t);
        x.push_back(q.finish(t, false));
    }
    for (int j = 0; j < n; j++) {
        Scheduler z(flags);
        Vec pending;
        for (int i = 0; i < 26; i++) {
            int t = z.claim();
            x.push_back(t);
            if (t >= 0)
                pending.push_back(t);
            if (!pending.empty()) {
                int j0 = pick(pending.size()), id = pending[j0];
                if (pick(7) == 1)
                    x.push_back(z.cancel(pick(12)));
                if (pick(3)) {
                    x.push_back(z.finish(id, pick(3) != 0));
                    pending.erase(pending.begin() + j0);
                }
                if (i % 5 == 1)
                    x.push_back(z.finish(id, false));
            }
        }
        for (int i = 0; i < 12; i++)
            x.push_back(z.state(i));
    }
"""
JOBS_A = r"""
class Scheduler {
    std::mutex m;
    int flags, st[12]{}, tries[12]{}, deps[12]{};
    void stop(int i) {
        st[i] = 3;
        for (int j = i + 1; j < 12; ++j)
            if ((deps[j] >> i) & 1)
                stop(j);
    }

  public:
    explicit Scheduler(int f) : flags(f) {
        for (int i = 4; i < 12; i++) {
            deps[i] = 1 << (i - 4);
            if ((flags & 3) == 3)
                deps[i] |= 1 << (4 * (i / 4 - 1) + (i + 1) % 4);
        }
    }
    int state(int i) {
        std::lock_guard g(m);
        return st[i];
    }
    int claim() {
        std::lock_guard g(m);
        int ok = 0, b = -1;
        for (int i = 0; i < 12; i++) {
            if (st[i] == 2)
                ok |= 1 << i;
            if (st[i] || (deps[i] & ~ok))
                continue;
            if (b < 0 || tries[i] < tries[b] || (tries[i] == tries[b] && (flags & 5) == 5))
                b = i;
        }
        if (b < 0)
            return -1;
        st[b] = 1;
        return 16 * ++tries[b] + b;
    }
    bool cancel(int i) {
        std::lock_guard g(m);
        if (st[i] > 1)
            return false;
        stop(i);
        return true;
    }
    bool finish(int t, bool ok) {
        std::lock_guard g(m);
        int i = t & 15;
        if (i >= 12 || st[i] != 1 || t / 16 != tries[i])
            return false;
        st[i] = ok ? 2 : 0;
        if (!ok && tries[i] >= ((flags & 6) == 6 ? 3 : 2))
            stop(i);
        return true;
    }
};
"""
JOBS_B = r"""
class Scheduler {
    std::mutex mutex;
    int mode, count[12]{}, status[12]{};
    bool depends(int i, int p) {
        return i >= 4 &&
               (i - 4 == p || ((mode & 3) == 3 && p == 4 * (i / 4 - 1) + (i + 1) % 4));
    }
    void drop(int id) {
        status[id] = 3;
        for (int i = 4; i < 12; i++)
            for (int j = 0; j < i; j++)
                if (depends(i, j) && status[j] == 3)
                    status[i] = 3;
    }

  public:
    explicit Scheduler(int f) : mode(f) {}
    int state(int id) {
        std::lock_guard g(mutex);
        return status[id];
    }
    int claim() {
        std::lock_guard g(mutex);
        std::map<int, int> ready;
        for (int i = 0; i < 12; i++) {
            bool can = status[i] == 0;
            for (int p = 0; p < i; p++)
                if (depends(i, p) && status[p] != 2)
                    can = false;
            if (can)
                ready[16 * count[i] + ((mode & 5) == 5 ? 11 - i : i)] = i;
        }
        if (ready.empty())
            return -1;
        int j = ready.begin()->second;
        status[j] = 1;
        return 16 * ++count[j] + j;
    }
    bool cancel(int j) {
        std::lock_guard g(mutex);
        if (status[j] > 1)
            return false;
        drop(j);
        return true;
    }
    bool finish(int t, bool success) {
        std::lock_guard g(mutex);
        for (int i = 0; i < 12; i++)
            if (status[i] == 1 && t == 16 * count[i] + i) {
                if (success)
                    status[i] = 2;
                else if (count[i] == 2 + int((mode & 6) == 6))
                    drop(i);
                else
                    status[i] = 0;
                return true;
            }
        return false;
    }
};
"""

BATCH = """
Clearing has eight balances initially 50 and a FIFO history of the last
four successful distinct commits (six under mask 6). settle(id,legs,fn)
takes ordered triples (from,to,amount), with distinct endpoints per triple
and positive amounts. Return 2 for an exact retry of a retained id, -1
for different legs on that id, without invoking fn or refreshing history.
For a new id validate all legs locally. Under mask 3 each prefix must
keep balances nonnegative. Otherwise check only the net result. Reject
invalid batches returning 0 without calling fn. For valid batches call
fn() once outside locks. It may reenter. Propagate its exceptions. On
return check retained ids again first. Then reject (0) on any intervening
commit touching any endpoint, including net-zero changes. Under mask 5
any commit conflicts. Otherwise commit atomically, recording the id and
returning 1. No outer effects on exceptions or rejection. read(i) returns
a current balance. All nonnegative ids and balances fit in signed int.
"""
BATCH_STUB = r"""
struct Clearing {
    explicit Clearing(int) {}
    int read(int) { return 0; }
    int settle(int, const Vec &, std::function<void()>) { return 0; }
};
"""
BATCH_TEST = r"""
    Clearing c(flags);
    auto noop = [] {};
    auto same = race([&](int) { return c.settle(55, {0, 1, 7}, noop); });
    std::sort(same.begin(), same.end());
    x = same;
    x.push_back(c.read(0));
    x.push_back(c.settle(56, {2, 3, 80, 3, 2, 80}, noop));
    x.push_back(c.settle(57, {1, 2, 1}, [&] { c.settle(58, {5, 6, 1}, noop); }));
    Clearing log(flags);
    for (int j = 0; j < 6; ++j)
        x.push_back(log.settle(j, {0, 1, 1}, noop));
    x.push_back(log.settle(0, {0, 1, 1}, noop));
    for (int i = 0; i < n; ++i) {
        int k = pick(6), d = pick(50) + 1, id = pick(12);
        Vec legs = {k, k + 1, d, k + 1, k, d};
        try {
            int kind = pick(5);
            int r = c.settle(id, legs, [&] {
                if (kind == 0)
                    throw 9;
                if (kind == 1)
                    c.settle(id, legs, noop);
                if (kind == 2)
                    c.settle(id, {1, 2, 1}, noop);
                if (kind == 3)
                    c.settle(100 + i, {k, 7, 1, 7, k, 1}, noop);
            });
            x.push_back(r);
        } catch (int e) {
            x.push_back(e);
        }
        x.push_back(c.settle(id, legs, noop));
        x.push_back(c.read(k));
    }
"""
BATCH_A = r"""
class Clearing {
    std::mutex m;
    Vec bal = Vec(8, 50), versions = Vec(8);
    int flags;
    std::deque<std::pair<int, Vec>> log;
    int lookup(int id, const Vec &v) {
        for (auto &[key, legs] : log)
            if (key == id)
                return v == legs ? 2 : -1;
        return 0;
    }

  public:
    explicit Clearing(int f) : flags(f) {}
    int read(int i) {
        std::lock_guard g(m);
        return bal[i];
    }
    int settle(int id, const Vec &v, std::function<void()> fn) {
        std::unique_lock g(m);
        if (int r = lookup(id, v))
            return r;
        auto old = versions;
        std::vector<long long> after(bal.begin(), bal.end());
        std::set<int> keys;
        for (size_t i = 0; i < v.size(); i += 3) {
            int a = v[i], b = v[i + 1];
            keys.insert(a);
            keys.insert(b);
            after[a] -= v[i + 2];
            after[b] += v[i + 2];
            if ((flags & 3) == 3 && after[a] < 0)
                return 0;
        }
        if (*std::min_element(after.begin(), after.end()) < 0)
            return 0;
        auto previous = serial;
        g.unlock();
        fn();
        g.lock();
        if (int r = lookup(id, v))
            return r;
        if ((flags & 5) == 5 && serial != previous)
            return 0;
        for (int k : keys)
            if (old[k] != versions[k])
                return 0;
        for (int k : keys) {
            bal[k] = after[k];
            versions[k]++;
        }
        serial++;
        log.emplace_back(id, v);
        if (log.size() > ((flags & 6) == 6 ? 6u : 4u))
            log.pop_front();
        return 1;
    }

  private:
    int serial = 0;
};
"""
BATCH_B = r"""
class Clearing {
    std::mutex mutex;
    std::map<int, Vec> history;
    std::deque<int> order;
    int amount[8] = {50, 50, 50, 50, 50, 50, 50, 50}, last[8]{}, clock = 0, mode;

  public:
    explicit Clearing(int f) : mode(f) {}
    int read(int k) {
        std::lock_guard g(mutex);
        return amount[k];
    }
    int settle(int id, const Vec &v, std::function<void()> f) {
        std::map<int, long long> delta;
        int start;
        {
            std::lock_guard g(mutex);
            if (history.count(id))
                return history.at(id) == v ? 2 : -1;
            start = clock;
            for (size_t i = 0; i < v.size(); i += 3) {
                int k = v[i];
                delta[k] -= v[i + 2];
                delta[v[i + 1]] += v[i + 2];
                if ((mode & 3) == 3 && amount[k] + delta[k] < 0)
                    return 0;
            }
            for (auto [k, d] : delta)
                if (amount[k] + d < 0)
                    return 0;
        }
        f();
        std::lock_guard g(mutex);
        if (history.count(id))
            return history.at(id) == v ? 2 : -1;
        if ((mode & 5) == 5 && clock > start)
            return 0;
        for (auto [k, d] : delta)
            if (last[k] > start)
                return 0;
        ++clock;
        for (auto [k, d] : delta) {
            amount[k] += d;
            last[k] = clock;
        }
        history.emplace(id, v);
        order.push_back(id);
        if (order.size() > size_t((mode & 6) == 6 ? 6 : 4)) {
            history.erase(order.front());
            order.pop_front();
        }
        return 1;
    }
};
"""


def jobs():
    for title, skills, contract, test, stub, a, b in (
        (
            "Retiring snapshots",
            ("shared ownership", "optimistic commit", "reentrant writes"),
            LEASE,
            LEASE_TEST,
            LEASE_STUB,
            LEASE_A,
            LEASE_B,
        ),
        (
            "Generation-safe arena",
            ("aligned allocation", "coalescing", "concurrent resize"),
            ARENA,
            ARENA_TEST,
            ARENA_STUB,
            ARENA_A,
            ARENA_B,
        ),
        (
            "Cancelable dependency graph",
            ("DAG scheduling", "retry tokens", "transitive cancellation"),
            JOBS,
            JOBS_TEST,
            JOBS_STUB,
            JOBS_A,
            JOBS_B,
        ),
        (
            "Idempotent clearing",
            ("atomic settlement", "conflict detection", "exception safety"),
            BATCH,
            BATCH_TEST,
            BATCH_STUB,
            BATCH_A,
            BATCH_B,
        ),
    ):
        yield scenario(
            title,
            skills,
            "Implement a concurrent service under overlapping calls.",
            contract
            + "\nAll public methods are thread safe. No service lock may be held across a callback. Destruction follows all calls. The driver checks concurrent histories as well as deterministic traces.",
            DRIVER.replace("/*scenario*/", test),
            stub,
            a,
            b,
            64,
            sdk=SDK,
        )
