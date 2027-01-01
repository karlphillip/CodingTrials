"""Ownership, lifetime and progress contracts for the second half of the C++ suite."""

SCHEDULER = """
Graph holds jobs numbered from 0 in submission order. submit(priority,deps)
adds a job depending on the listed earlier ids (duplicates allowed). take()
atomically starts one waiting job whose dependencies all succeeded. Return
its id or -1 if none. Prefer higher priority then smaller id (under bit 1
prefer larger id on a tie). finish(id,ok) succeeds once only for a running
job. Failure cancels all transitive dependents, including future submissions.
status(id) returns 0 waiting, 1 running, 2 successful or 3 failed/cancelled.
Queries and finishes only name existing jobs. Never wait for dependencies.
"""

SCHEDULER_TEST = r"""
    Graph g(flags);
    for (int i = 0; i < 8; ++i)
        g.submit(2, {});
    int a = -1, b = -1;
    std::thread t([&] { a = g.take(); });
    b = g.take();
    t.join();
    if (a < 0 || b < 0 || a == b)
        return {};
    if (a > b)
        std::swap(a, b);
    x.push_back(a);
    x.push_back(b);
    if (!g.finish(a, false) || !g.finish(b, true) || g.finish(b, false))
        return {};
    g.submit(4, {a, b, a});
    g.submit(4, {8});
    for (int i = 0; i < n; ++i) {
        Vec deps;
        if (i % 3)
            deps = {pick(i + 10), pick(i + 10)};
        g.submit(pick(4), deps);
        int id = g.take();
        if (id >= 0) {
            if (id >= i + 11 || g.status(id) != 1 || !g.finish(id, i % 5 != 1))
                return {};
        }
        x.push_back(id + 1);
        x.push_back(g.status(i + 10));
    }
    for (int j = 0; j < n + 10; ++j)
        x.push_back(g.status(j));
"""
SCHEDULER_STUB = r"""
class Graph {
  public:
    explicit Graph(int) {}
    void submit(int, Vec) {}
    int take() { return -1; }
    bool finish(int, bool) { return false; }
    int status(int) { return 0; }
};
"""
SCHEDULER_A = r"""
class Graph {
    struct Job {
        int priority, state;
        Vec deps;
    };
    std::vector<Job> jobs;
    std::mutex gate;
    int flags;
    void cascade() {
        for (auto &j : jobs)
            if (!j.state)
                for (int p : j.deps)
                    if (jobs[p].state == 3)
                        j.state = 3;
    }

  public:
    explicit Graph(int f) : flags(f) {}
    void submit(int pr, Vec deps) {
        std::lock_guard l(gate);
        jobs.push_back({pr, 0, std::move(deps)});
        cascade();
    }
    int take() {
        std::lock_guard l(gate);
        int best = -1;
        for (int i = 0; i < int(jobs.size()); ++i) {
            auto &j = jobs[i];
            if (j.state || !std::all_of(j.deps.begin(), j.deps.end(),
                                        [&](int p) { return jobs[p].state == 2; }))
                continue;
            if (best < 0 || j.priority > jobs[best].priority ||
                ((flags & 1) && j.priority == jobs[best].priority))
                best = i;
        }
        if (best >= 0)
            jobs[best].state = 1;
        return best;
    }
    bool finish(int id, bool ok) {
        std::lock_guard l(gate);
        if (jobs[id].state != 1)
            return false;
        jobs[id].state = ok ? 2 : 3;
        cascade();
        return true;
    }
    int status(int i) {
        std::lock_guard l(gate);
        return jobs[i].state;
    }
};
"""
SCHEDULER_B = r"""
class Graph {
    std::mutex m;
    Vec rank, state, pending;
    std::vector<Vec> children;
    std::set<std::pair<int, int>> ready;
    int sign;
    void resolve(int k, bool success) {
        if (state[k] == 3)
            return;
        state[k] = success ? 2 : 3;
        for (int child : children[k]) {
            if (!success)
                resolve(child, false);
            else if (!--pending[child] && !state[child])
                ready.emplace(rank[child], sign * child);
        }
    }

  public:
    explicit Graph(int f) : sign(f % 2 ? 1 : -1) {}
    void submit(int p, Vec deps) {
        std::lock_guard lock(m);
        int i = state.size();
        state.push_back(0);
        rank.push_back(p);
        children.emplace_back();
        pending.push_back(0);
        for (int d : deps) {
            if (state[d] == 3)
                state[i] = 3;
            if (state[d] < 2) {
                ++pending[i];
                children[d].push_back(i);
            }
        }
        if (!state[i] && !pending[i])
            ready.emplace(p, sign * i);
    }
    int take() {
        std::lock_guard lock(m);
        if (ready.empty())
            return -1;
        int k = sign * ready.rbegin()->second;
        ready.erase(std::prev(ready.end()));
        state[k] = 1;
        return k;
    }
    bool finish(int k, bool ok) {
        std::lock_guard lock(m);
        if (state[k] != 1)
            return false;
        resolve(k, ok);
        return true;
    }
    int status(int k) {
        std::lock_guard lock(m);
        return state[k];
    }
};
"""

RANGES = """
Registry::hold(a,b,write) returns a shared_ptr<const int> ticket for an
inclusive cyclic interval of slots 0..7, advancing from a to b (a=b means one).
On conflict return empty. Overlapping ranges conflict if either writes, or
always under bit 1. Successful tickets contain consecutive positive serials
starting at 1. Copies share a single reservation until the last copy dies.
revoke(id) erases a live reservation exactly once, without invalidating the
ticket value. Destruction of a stale ticket must not release a newer reservation.
Tickets can outlive the registry. Never wait for a reservation to expire.
"""
RANGES_TEST = r"""
    Handle survivor;
    {
        Registry r(flags);
        std::array<Handle, 8> held{};
        auto h = r.hold(7, 1, false);
        if (!h)
            return {};
        auto copy = h;
        h.reset();
        if (r.hold(0, 0, true))
            return {};
        auto reader = r.hold(0, 0, false);
        x.push_back(reader ? *reader : 0);
        if (!r.revoke(*copy) || r.revoke(*copy))
            return {};
        reader.reset();
        auto w = r.hold(0, 1, true);
        copy.reset();
        if (!w || r.hold(0, 0, true))
            return {};
        w.reset();
        for (int j = 0; j < n; ++j) {
            int k = pick(8), a = pick(8), b = (a + pick(4)) % 8;
            if (j % 4 == 0 && held[k])
                x.push_back(90 + r.revoke(*held[k]));
            if (j % 5 == 1)
                held[k] = held[(k + 3) % 8];
            else
                held[k] = r.hold(a, b, j % 3 == 0);
            x.push_back(held[k] ? *held[k] : 0);
        }
        held = {};
        Handle first;
        std::thread t([&] { first = r.hold(6, 1, true); });
        auto second = r.hold(0, 7, true);
        t.join();
        if (bool(first) == bool(second))
            return {};
        survivor = first ? first : second;
    }
    x.push_back(*survivor);
"""
RANGES_STUB = r"""
class Registry {
  public:
    explicit Registry(int) {}
    Handle hold(int, int, bool) { return {}; }
    bool revoke(int) { return false; }
};
"""
RANGES_A = r"""
class Registry {
    struct State {
        std::mutex m;
        std::map<int, std::pair<int, bool>> held;
        int next = 0;
        bool erase(int i) {
            std::lock_guard l(m);
            return held.erase(i);
        }
    };
    std::shared_ptr<State> state = std::make_shared<State>();
    int flags;

  public:
    explicit Registry(int f) : flags(f) {}
    Handle hold(int a, int b, bool write) {
        int mask = 0;
        for (int i = a;; i = (i + 1) % 8) {
            mask |= 1 << i;
            if (i == b)
                break;
        }
        std::lock_guard l(state->m);
        for (auto &[key, v] : state->held)
            if ((v.first & mask) && (write || v.second || (flags & 1)))
                return {};
        int id = ++state->next;
        state->held[id] = {mask, write};
        return Handle(new int(id), [s = state](const int *p) {
            s->erase(*p);
            delete p;
        });
    }
    bool revoke(int id) { return state->erase(id); }
};
"""
RANGES_B = r"""
class Registry {
    std::mutex m;
    struct Record {
        std::weak_ptr<const int> alive;
        bool writer;
        std::set<int> keys;
    };
    std::map<int, Record> live;
    int serial = 0;
    bool exclusive;

  public:
    explicit Registry(int f) : exclusive(f % 2) {}
    Handle hold(int a, int b, bool write) {
        std::lock_guard guard(m);
        std::erase_if(live, [](auto &kv) { return kv.second.alive.expired(); });
        Record next{{}, write, {}};
        for (int i = 0; i < 8; ++i)
            if ((i - a + 8) % 8 <= (b - a + 8) % 8) {
                for (auto &kv : live)
                    if ((exclusive || write || kv.second.writer) &&
                        kv.second.keys.contains(i))
                        return {};
                next.keys.insert(i);
            }
        auto h = std::make_shared<int>(++serial);
        next.alive = h;
        live.emplace(serial, std::move(next));
        return h;
    }
    bool revoke(int id) {
        std::lock_guard guard(m);
        auto node = live.extract(id);
        return !node.empty() && !node.mapped().alive.expired();
    }
};
"""

HISTORY = """
History manages immutable versions of six integers, initially zero. set(k,v)
publishes a new version, discarding the redo branch even if v is unchanged.
Retain at most 4 versions including current and redo (7 under bit 1), dropping
oldest. move(d) moves the cursor by signed offset d and returns true, or
leaves it unchanged and returns false if out of range. read() returns a
shared_ptr<const Vec> snapshot independent of later operations and destruction.
change(expected,k,v) behaves as set only if the expected snapshot is from the
exact current version, including after undo/redo. Otherwise return false,
including on an empty handle. Matching by value is insufficient.
"""
HISTORY_TEST = r"""
    using Snap = std::shared_ptr<const Vec>;
    Snap keep;
    {
        History h(flags);
        keep = h.read();
        if (!keep || keep->size() != 6)
            return {};
        h.set(1, 0);
        if (h.change(keep, 1, 1))
            return {};
        if (!h.move(-1) || !h.change(keep, 1, 2) || h.move(1))
            return {};
        for (int j = 0; j < 7; ++j)
            h.set(0, j);
        x.push_back(h.move(-4));
        for (int j = 0; j < n; ++j) {
            auto old = h.read();
            int k = pick(6), v = pick(50);
            auto saved = *old;
            if (j % 3 == 0)
                h.set(k, v);
            else
                x.push_back(60 + h.move(pick(7) - 3));
            x.push_back(70 + h.change(old, (k + 1) % 6, v));
            if (saved != *old)
                return {};
            x.push_back(h.read()->at(k));
        }
        auto before = h.read();
        bool one = false;
        std::thread t([&] { one = h.change(before, 2, 7); });
        bool two = h.change(before, 2, 9);
        t.join();
        if (one == two || h.read()->at(2) != (one ? 7 : 9))
            return {};
    }
    if (*keep != Vec(6))
        return {};
"""
HISTORY_STUB = r"""
class History {
  public:
    explicit History(int) {}
    void set(int, int) {}
    bool move(int) { return false; }
    std::shared_ptr<const Vec> read() { return {}; }
    bool change(std::shared_ptr<const Vec>, int, int) { return false; }
};
"""
HISTORY_A = r"""
class History {
    using Snap = std::shared_ptr<const Vec>;
    std::deque<Snap> log{std::make_shared<Vec>(6)};
    std::mutex m;
    int cursor = 0;
    size_t limit;
    void publish(int k, int v) {
        auto p = std::make_shared<Vec>(*log[cursor]);
        (*p)[k] = v;
        log.resize(cursor + 1);
        log.push_back(p);
        if (log.size() > limit)
            log.pop_front();
        else
            ++cursor;
    }

  public:
    explicit History(int flags) : limit((flags & 1) ? 7 : 4) {}
    Snap read() {
        std::lock_guard l(m);
        return log[cursor];
    }
    void set(int k, int v) {
        std::lock_guard l(m);
        publish(k, v);
    }
    bool change(Snap expected, int k, int v) {
        std::lock_guard l(m);
        if (log[cursor] != expected)
            return false;
        publish(k, v);
        return true;
    }
    bool move(int d) {
        std::lock_guard l(m);
        int j = d + cursor;
        if (j < 0 || j >= int(log.size()))
            return false;
        cursor = j;
        return true;
    }
};
"""
HISTORY_B = r"""
class History {
    using Snap = std::shared_ptr<const Vec>;
    std::vector<Snap> past, future;
    Snap current = std::make_shared<Vec>(6);
    std::mutex gate;
    size_t cap;
    void append(int k, int v) {
        past.push_back(current);
        future.clear();
        if (past.size() == cap)
            past.erase(past.begin());
        Vec x = *current;
        x[k] = v;
        current = std::make_shared<Vec>(x);
    }

  public:
    explicit History(int f) : cap(4 + 3 * (f % 2)) {}
    Snap read() {
        std::lock_guard l(gate);
        return current;
    }
    void set(int k, int v) {
        std::lock_guard l(gate);
        append(k, v);
    }
    bool change(Snap old, int k, int v) {
        std::lock_guard l(gate);
        if (current != old)
            return false;
        append(k, v);
        return true;
    }
    bool move(int d) {
        std::lock_guard l(gate);
        auto &src = d < 0 ? past : future;
        auto &dest = d < 0 ? future : past;
        if (std::abs(d) > int(src.size()))
            return false;
        for (int j = 0; j < std::abs(d); ++j) {
            dest.push_back(current);
            current = src.back();
            src.pop_back();
        }
        return true;
    }
};
"""

SHARD = """
Implement Vec parallel(int n,int flags,std::function<int(int)> fn) as a
synchronous parallel map. Launch exactly two worker threads, excluding caller.
One invokes even indices, the other odd, in increasing order for each.
Workers must be able to enter callbacks concurrently. Execute every index
once even after exceptions. Join both before returning. On thrown int code,
substitute 100+code. Under bit 1 instead rethrow the original int from
the lowest failing index after joining. Preserve input order. Other
exceptions are outside the contract. Calls may occur concurrently.
"""
SHARD_TEST = r"""
    for (int j = 0; j < 3; ++j) {
        Vec values(n + 16);
        for (int &v : values)
            v = pick(75);
        std::mutex logMutex;
        std::vector<std::thread::id> ids(2);
        Vec last{-2, -1};
        bool valid = true;
        std::promise<void> entered[2];
        auto caller = std::this_thread::get_id();
        auto callback = [&](int i) {
            int k = i % 2;
            {
                std::lock_guard l(logMutex);
                auto id = std::this_thread::get_id();
                if (i != last[k] + 2 || id == caller || (i >= 2 && ids[k] != id))
                    valid = false;
                ids[k] = id;
                last[k] = i;
            }
            if (i < 2) {
                entered[k].set_value();
                if (entered[1 - k].get_future().wait_for(std::chrono::seconds(2)) !=
                    std::future_status::ready) {
                    std::lock_guard l(logMutex);
                    valid = false;
                }
            }
            if (j == 1 && i % 4 < 2)
                throw 1 + i;
            return values.at(i);
        };
        try {
            Vec y = parallel(int(values.size()), flags, callback);
            if (y.size() != values.size())
                return {};
            x.insert(x.end(), y.begin(), y.end());
        } catch (int e) {
            x.push_back(e);
        }
        if (!valid || ids[0] == ids[1] || last[0] + last[1] != int(values.size()) * 2 - 3)
            return {};
    }
"""
SHARD_STUB = r"""
inline Vec parallel(int, int, std::function<int(int)>) {
    return {};
}
"""
SHARD_A = r"""
inline Vec parallel(int n, int flags, std::function<int(int)> fn) {
    Vec y(n);
    std::vector<std::exception_ptr> errors(n);
    auto run = [&](int start) {
        for (int i = start; i < n; i += 2)
            try {
                y[i] = fn(i);
            } catch (int e) {
                errors[i] = std::current_exception();
                y[i] = 100 + e;
            }
    };
    std::jthread a(run, 0), b(run, 1);
    a.join();
    b.join();
    if (flags & 1)
        for (auto &e : errors)
            if (e)
                std::rethrow_exception(e);
    return y;
}
"""
SHARD_B = r"""
inline Vec parallel(int n, int f, std::function<int(int)> task) {
    auto part = [&](int k) {
        std::vector<std::pair<bool, int>> values;
        for (int i = k; i < n; i += 2)
            try {
                values.emplace_back(true, task(i));
            } catch (int e) {
                values.emplace_back(false, e);
            }
        return values;
    };
    auto a = std::async(std::launch::async, part, 0);
    auto b = std::async(std::launch::async, part, 1);
    auto u = a.get(), v = b.get();
    Vec y;
    for (int j = 0; j < n; ++j) {
        auto [ok, x] = (j % 2 ? v : u)[j / 2];
        if (!ok && f % 2)
            throw x;
        y.push_back(ok ? x : x + 100);
    }
    return y;
}
"""
SERVICES = [
    (
        "dependency cancellation",
        SCHEDULER,
        SCHEDULER_STUB,
        SCHEDULER_TEST,
        SCHEDULER_A,
        SCHEDULER_B,
    ),
    ("shared range leases", RANGES, RANGES_STUB, RANGES_TEST, RANGES_A, RANGES_B),
    (
        "immutable undo history",
        HISTORY,
        HISTORY_STUB,
        HISTORY_TEST,
        HISTORY_A,
        HISTORY_B,
    ),
    ("parallel exception reduction", SHARD, SHARD_STUB, SHARD_TEST, SHARD_A, SHARD_B),
]
