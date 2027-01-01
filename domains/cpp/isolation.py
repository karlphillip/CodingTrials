"""Concurrent transactions and lifetime tests, followed by ordered audit queries."""

from controller.systems import Workload

from .services import DRIVER, SDK

LEDGER = """
Ledger starts with eight accounts of 1000 each. apply(batch, hook) treats a vector
of (account,signed delta) as ONE transaction. Aggregate repeated accounts, including
net-zero touches. All ids are valid, amounts are small and batches nonempty. Reserve
the full touched set atomically. Return -1 immediately on conflict even if the
batch is invalid, 0 for nonzero total or any negative final balance. Neither calls
hook. For a valid batch call hook() once while reserved. True commits and returns 1.
False returns 0. Propagate exceptions. Always release reservations and never expose
partial changes. snapshot() returns a shared_ptr<const Vec> of committed balances
from one instant which stays valid across commits and destruction. A paused hook
must not block snapshots, conflicting rejections or disjoint transfers. Hook order
defines no ordering of disjoint commits. Under bit 1 only, reject balances above
1500 as invalid. Methods must be thread safe. No polling, sleeps or time estimates.
The locked probe uses a watchdog only to release a wedged rendezvous.

For each nonempty prefix of the resulting x, partition it into contiguous blocks
of length 1..17 (1..37 under bit 2). Block price is 9 + max - min of its values.
Optionally apply ONE voucher in the entire partition to a block of length >=3,
replacing its price with 13 (5 under bit 4). Different cuts or voucher positions
are distinct, including unused. Minimize total price. Emit cost * 1000003 plus
the number of minimizing plans modulo 1000003. Use 64-bit arithmetic.
"""

LEDGER_STUB = r"""
class Ledger {
  public:
    explicit Ledger(bool capped) {}
    int apply(const Batch &, std::function<bool()>) { return 0; }
    std::shared_ptr<const Vec> snapshot() { return std::make_shared<Vec>(8, 1000); }
};
"""

# Hold one transaction open across a read, a conflicting try and a disjoint commit.
# Either thread can unwind early without leaving the other at a barrier.
TRANSFERS = r"""
inline Vec exercise(int seed, int n, bool policy) {
    using namespace std::chrono_literals;
    const auto yes = [] { return true; };
    std::shared_ptr<const Vec> frozen;
    Vec out;
    {
        Ledger book(policy);
        frozen = book.snapshot();
        if (!frozen || *frozen != Vec(8, 1000)) return {};
        int calls = 0;
        auto count = [&] {
            ++calls;
            return true;
        };
        if (book.apply({{0, -1001}, {1, 1001}}, count) != 0 || book.apply({{0, 1}}, count) != 0 ||
            calls)
            return {};
        if (book.apply({{1, 501}, {0, -501}}, [] { return false; }) != 0) return {};
        if (book.apply({{1, 501}, {0, -501}}, count) != (policy ? 0 : 1) ||
            calls != (policy ? 0 : 1))
            return {};
        if (!policy && book.apply({{0, 501}, {1, -501}}, yes) != 1) return {};
        if (book.apply({{0, -1200}, {0, 1200}}, [] { return false; }) != 0) return {};
        bool threw = false;
        try {
            book.apply({{2, -5}, {3, 5}}, []() -> bool { throw 17; });
        } catch (int e) {
            threw = e == 17;
        }
        if (!threw || *book.snapshot() != *frozen) return {};

        int a = seed % 8, b = (a + 1) % 8, c = (a + 2) % 8, d = (a + 3) % 8, e = (a + 4) % 8;
        std::promise<void> entered, resume;
        auto release = resume.get_future();
        auto started = entered.get_future();
        bool expired = false;
        int status = 0;
        std::jthread pending([&] {
            status = book.apply({{a, -1200}, {b, 8}, {a, 1192}, {e, 1}, {e, -1}}, [&] {
                entered.set_value();
                expired = release.wait_for(2s) != std::future_status::ready;
                return !expired;
            });
        });
        if (started.wait_for(2s) != std::future_status::ready) return {};
        int illegal = 0;
        auto forbidden = [&] {
            ++illegal;
            return false;
        };
        bool ok = book.apply({{e, 1}}, forbidden) == -1 &&
                  book.apply({{b, -4}, {c, 4}}, forbidden) == -1 &&
                  book.apply({{d, 11}, {c, -11}}, yes) == 1;
        auto middle = book.snapshot();
        resume.set_value();
        pending.join();
        Vec want = *frozen;
        want[d] += 11;
        want[c] -= 11;
        if (!ok || illegal || expired || status != 1 || !middle || *middle != want) return {};
        want[a] -= 8;
        want[b] += 8;
        if (*book.snapshot() != want) return {};

        // Disjoint writers run concurrently with consistent readers.
        std::atomic<bool> bad{false};
        auto work = [&](int id) {
            for (int k = 0; k < n; ++k) {
                int delta = k % 2 ? -1 : 1;
                if (book.apply({{id, delta}, {id + 1, -delta}}, yes) != 1) bad = true;
            }
        };
        std::jthread left(work, 0), right(work, 6);
        for (int k = 0; k < n; ++k) {
            auto view = book.snapshot();
            if (!view || view->size() != 8 || (*view)[0] + (*view)[1] != want[0] + want[1] ||
                (*view)[6] + (*view)[7] != want[6] + want[7])
                bad = true;
        }
        left.join();
        right.join();
        if (bad) return {};
        for (int id : {0, 6}) {
            want[id] += n % 2;
            want[id + 1] -= n % 2;
        }
        if (*book.snapshot() != want) return {};
        for (int i = 0; i < n; ++i) {
            int v = payload(i, seed), x = v % 8, y = (x + 1 + v % 7) % 8, z = 1 + v % 59;
            int result = book.apply({{x, -z}, {y, z}}, [=] { return v % 11 != 0; });
            auto snap = book.snapshot();
            out.push_back(1 + (snap->at(y) + 37 * result) % 97);
        }
    }
    return *frozen == Vec(8, 1000) ? out : Vec{};
}
"""

TRANSACTION = r"""
class Ledger {
    std::mutex guard;
    Vec money = Vec(8, 1000);
    unsigned busy = 0;
    bool limited;

  public:
    explicit Ledger(bool capped) : limited(capped) {}
    std::shared_ptr<const Vec> snapshot() {
        std::lock_guard lock(guard);
        return std::make_shared<const Vec>(money);
    }
    int apply(const Batch &batch, std::function<bool()> hook) {
        Vec change(8);
        unsigned mask = 0;
        for (auto [i, v] : batch) {
            mask |= 1u << i;
            change[i] += v;
        }
        std::unique_lock lock(guard);
        if (busy & mask) return -1;
        if (std::accumulate(change.begin(), change.end(), 0)) return 0;
        for (int i = 0; i < 8; ++i) {
            int value = money[i] + change[i];
            if (value < 0 || (limited && value > 1500)) return 0;
        }
        busy |= mask;
        lock.unlock();
        bool commit;
        try {
            commit = hook();
        } catch (...) {
            lock.lock();
            busy &= ~mask;
            throw;
        }
        lock.lock();
        busy &= ~mask;
        if (commit)
            for (int i = 0; i < 8; ++i)
                money[i] += change[i];
        return commit;
    }
};
"""

COPY_ON_WRITE = r"""
class Ledger {
    std::mutex m;
    std::set<int> held;
    std::shared_ptr<const Vec> state = std::make_shared<Vec>(8, 1000);
    int ceiling;

  public:
    explicit Ledger(bool capped) : ceiling(capped ? 1500 : 8000) {}
    auto snapshot() {
        std::lock_guard g(m);
        return state;
    }
    int apply(const Batch &batch, std::function<bool()> hook) {
        std::map<int, int> target;
        {
            std::lock_guard g(m);
            for (auto [id, d] : batch) {
                if (held.contains(id)) return -1;
                target[id] += d;
            }
            int net = 0;
            for (auto &[id, v] : target) {
                net += v;
                v += state->at(id);
                if (v < 0 || v > ceiling) return 0;
            }
            if (net) return 0;
            for (auto [id, v] : target)
                held.insert(id);
        }
        auto finish = [&](bool commit) {
            std::lock_guard g(m);
            for (auto [id, v] : target)
                held.erase(id);
            if (commit) {
                auto copy = std::make_shared<Vec>(*state);
                for (auto [id, v] : target)
                    copy->at(id) = v;
                state = copy;
            }
            return int(commit);
        };
        bool ok;
        try {
            ok = hook();
        } catch (...) {
            finish(false);
            throw;
        }
        return finish(ok);
    }
};
"""

PARTITION = r"""

    using Best = std::pair<Wide, Wide>;
    int span = flags & 2 ? 37 : 17;
    int price = flags & 4 ? 5 : 13;
    std::vector<std::array<Best, 2>> dp(n + 1, {Best{1LL << 50, 0}, Best{1LL << 50, 0}});
    dp[0][0] = {0, 1};
    auto put = [](Best &b, Best a, Wide w) {
        if (a.first + w < b.first)
            b = {a.first + w, a.second};
        else if (a.first + w == b.first)
            b.second = (b.second + a.second) % 1000003;
    };
    for (int i = 1; i <= n; ++i) {
        int lo = x[i - 1], hi = lo;
        for (int j = i - 1; j >= 0 && i - j <= span; --j) {
            lo = std::min(lo, x[j]);
            hi = std::max(hi, x[j]);
            for (int s : {0, 1})
                put(dp[i][s], dp[j][s], 9 + hi - lo);
            if (i - j >= 3) put(dp[i][1], dp[j][0], price);
        }
        auto b = dp[i][0];
        put(b, dp[i][1], 0);
        out[i - 1] = b.first * 1000003 + b.second;
    }
"""

FORWARD = r"""

    std::vector<Wide> cost(2 * n + 2, 1LL << 55), count(2 * n + 2);
    cost[0] = 0;
    count[0] = 1;
    auto edge = [&](int a, int b, int w) {
        Wide v = cost[a] + w;
        if (v < cost[b]) {
            cost[b] = v;
            count[b] = 0;
        }
        if (v == cost[b]) count[b] = (count[b] + count[a]) % 1000003;
    };
    for (int i = 0; i < n; ++i) {
        int limit = std::min(n, i + ((flags & 2) ? 37 : 17));
        for (int j = i + 1; j <= limit; ++j) {
            auto bounds = std::minmax_element(x.begin() + i, x.begin() + j);
            int w = 9 + *bounds.second - *bounds.first;
            edge(2 * i, 2 * j, w);
            edge(2 * i + 1, 2 * j + 1, w);
            if (j - i > 2) edge(2 * i, 2 * j + 1, (flags & 4) ? 5 : 13);
        }
        int a = 2 * i + 2, b = a + 1;
        Wide v = std::min(cost[a], cost[b]);
        out[i] =
            v * 1000003 + ((cost[a] == v ? count[a] : 0) + (cost[b] == v ? count[b] : 0)) % 1000003;
    }
"""


FLIGHTS = """
Implement a thread-safe loader shared by many clients. acquire(key) returns a
Ticket. For a cold key start an epoch (per key, beginning at 1, increment only on
a new flight). Exactly one caller is leader. Other callers share its epoch and
result, a shared_future of shared_ptr<const Record>. finish(key,epoch,p) only
accepts the current unfinished flight. On success consume the non-null unique_ptr
p, resolve every waiter with the SAME object, and return true. A stale or duplicate
finish returns false leaving p untouched. invalidate(key) forgets any cached value
and resolves an unfinished flight with nullptr (with an exception of type Retired
under bit 1). Destroying the loader must settle pending tickets the same way.
A delivered object is cached WEAKLY. While externally alive, acquire returns a
nonleader with the current epoch and ready future. Once expired the next acquire
starts a fresh flight. Old futures remain usable across invalidation or destruction.
All operations linearize, including concurrent invalidation vs finish. No background
threads. Never wait for a client to consume a result.

For each i of x, compute the maximum score of a nonempty subsequence ending at i.
Successive selected indices differ by at most 43 (127 under bit 2). Values must
strictly increase (nondecrease under bit 4). Each selected value v contributes
v%11 - 4. Output score*1000003 plus the count of optimal index sequences modulo
1000003. Count every tie including a singleton. Negative scores are legal.
"""

FLIGHT_TYPES = r"""
using Asset = std::shared_ptr<const Record>;
using Pending = std::shared_future<Asset>;
struct Retired {};
struct Ticket {
    int epoch;
    bool leader;
    Pending result;
};
"""

LOADER_STUB = r"""
class Loader {
  public:
    explicit Loader(bool exceptional) {}
    Ticket acquire(int) { return {}; }
    bool finish(int, int, std::unique_ptr<Record> &) { return false; }
    void invalidate(int) {}
};
"""

CLIENTS = r"""
inline Vec exercise(int seed, int n, bool policy) {
    using namespace std::chrono_literals;
    auto ready = [](const Ticket &t) {
        return t.result.valid() && t.result.wait_for(0s) == std::future_status::ready;
    };
    auto retired = [&](const Ticket &t) {
        if (!ready(t)) return false;
        try {
            return !t.result.get() && !policy;
        } catch (const Retired &) {
            return policy;
        } catch (...) {
            return false;
        }
    };
    Vec out;
    Ticket abandoned, kept;
    {
        Loader pool(policy);
        int key = seed % 19;
        std::array<Ticket, 6> clients;
        std::barrier start(6);
        std::vector<std::jthread> workers;
        for (auto &ticket : clients)
            workers.emplace_back([&] {
                start.arrive_and_wait();
                ticket = pool.acquire(key);
            });
        workers.clear();
        int leaders = 0;
        for (auto &t : clients) {
            if (t.epoch != 1 || !t.result.valid() || ready(t)) return {};
            leaders += t.leader;
        }
        if (leaders != 1) return {};
        pool.invalidate(key);
        for (auto &t : clients)
            if (!retired(t)) return {};
        auto fresh = pool.acquire(key);
        auto p = std::make_unique<Record>(Record{key, seed});
        auto raw = p.get();
        if (!fresh.leader || fresh.epoch != 2 || pool.finish(key, 1, p) || p.get() != raw ||
            !pool.finish(key, 2, p) || p || !ready(fresh) || fresh.result.get().get() != raw)
            return {};
        auto live = pool.acquire(key);
        if (!ready(live) || live.leader || live.epoch != 2 || live.result.get().get() != raw)
            return {};
        std::weak_ptr<const Record> old = live.result.get();
        fresh = {};
        live = {};
        if (!old.expired()) return {};
        auto race = pool.acquire(key);
        if (!race.leader || race.epoch != 3) return {};
        auto item = std::make_unique<Record>(Record{key, 31});
        bool won = false;
        std::barrier gate(2);
        std::jthread complete([&] {
            gate.arrive_and_wait();
            won = pool.finish(key, 3, item);
        });
        gate.arrive_and_wait();
        pool.invalidate(key);
        complete.join();
        if (won) {
            if (item || !ready(race) || !race.result.get() || race.result.get()->value != 31)
                return {};
        } else if (!item || !retired(race))
            return {};
        abandoned = pool.acquire(key);
        if (!abandoned.leader || abandoned.epoch != 4) return {};

        std::map<int, Ticket> pins;
        for (int i = 0; i < n; ++i) {
            int v = payload(i, seed), k = 100 + v % 17;
            if (v % 5 == 0) pool.invalidate(k);
            if (v % 3 == 0) pins.erase(k);
            auto t = pool.acquire(k);
            auto ptr = std::make_unique<Record>(Record{i, v});
            if (t.leader && (!pool.finish(k, t.epoch, ptr) || ptr)) return {};
            auto extra = std::make_unique<Record>(Record{0, 0});
            if (pool.finish(k, t.epoch, extra) || !extra) return {};
            auto other = pool.acquire(k);
            if (!ready(t) || !ready(other) || other.leader || !t.result.get() ||
                other.result.get() != t.result.get() || other.epoch != t.epoch)
                return {};
            out.push_back(1 + (t.result.get()->value + 7 * t.epoch) % 59);
            if (v % 2) pins[k] = t;
            if (i == n - 1) kept = t;
        }
    }
    return retired(abandoned) && ready(kept) && kept.result.get() ? out : Vec{};
}
"""

PROMISES = r"""
class Loader {
    struct Slot {
        int epoch = 0;
        std::weak_ptr<const Record> cached;
        std::optional<std::promise<Asset>> writer;
        Pending reader;
    };
    std::map<int, Slot> slots;
    bool fail;
    std::mutex guard;
    void retire(Slot &s) {
        if (s.writer) {
            if (fail)
                s.writer->set_exception(std::make_exception_ptr(Retired{}));
            else
                s.writer->set_value(nullptr);
            s.writer.reset();
            s.reader = {};
        }
        s.cached.reset();
    }

  public:
    explicit Loader(bool exceptional) : fail(exceptional) {}
    ~Loader() {
        for (auto &[key, s] : slots)
            retire(s);
    }
    Ticket acquire(int key) {
        std::lock_guard lock(guard);
        auto &s = slots[key];
        if (auto asset = s.cached.lock()) {
            std::promise<Asset> p;
            p.set_value(asset);
            return {s.epoch, false, p.get_future().share()};
        }
        bool first = !s.writer;
        if (first) {
            ++s.epoch;
            s.reader = s.writer.emplace().get_future().share();
        }
        return {s.epoch, first, s.reader};
    }
    bool finish(int k, int epoch, std::unique_ptr<Record> &p) {
        std::lock_guard lock(guard);
        auto &s = slots[k];
        if (!s.writer || epoch != s.epoch) return false;
        Asset a(std::move(p));
        s.cached = a;
        s.writer->set_value(a);
        s.writer.reset();
        s.reader = {};
        return true;
    }
    void invalidate(int k) {
        std::lock_guard lock(guard);
        retire(slots[k]);
    }
};
"""

SPLIT_MAPS = r"""
class Loader {
    using Flight = std::pair<std::promise<Asset>, Pending>;
    std::map<int, int> epoch;
    std::map<int, Flight> active;
    std::map<int, std::weak_ptr<const Record>> delivered;
    std::mutex mu;
    bool strict;

  public:
    explicit Loader(bool exceptional) : strict(exceptional) {}
    ~Loader() {
        while (!active.empty())
            invalidate(active.begin()->first);
    }
    Ticket acquire(int k) {
        std::lock_guard lock(mu);
        if (active.contains(k)) return {epoch[k], false, active.at(k).second};
        std::promise<Asset> promise;
        Pending f = promise.get_future();
        auto hit = delivered[k].lock();
        if (hit)
            promise.set_value(hit);
        else {
            ++epoch[k];
            active.emplace(k, Flight{std::move(promise), f});
        }
        return {epoch[k], !hit, f};
    }
    bool finish(int k, int gen, std::unique_ptr<Record> &p) {
        std::lock_guard lock(mu);
        if (epoch[k] != gen || !active.contains(k)) return false;
        auto work = active.extract(k);
        Asset value = std::move(p);
        delivered[k] = value;
        work.mapped().first.set_value(value);
        return true;
    }
    void invalidate(int k) {
        std::lock_guard lock(mu);
        delivered.erase(k);
        auto node = active.extract(k);
        if (node.empty()) return;
        auto &dst = node.mapped().first;
        if (strict)
            dst.set_exception(std::make_exception_ptr(Retired{}));
        else
            dst.set_value({});
    }
};
"""

CHAINS = r"""

    Vec score(n), ways(n);
    const int limit = flags & 2 ? 127 : 43;
    const bool equal = flags & 4;
    for (int i = 0; i < n; ++i) {
        int best = 0, count = 1;
        for (int j = std::max(0, i - limit); j < i; ++j) {
            if (x[j] > x[i] || (!equal && x[j] == x[i])) continue;
            if (score[j] > best) {
                best = score[j];
                count = ways[j];
            } else if (score[j] == best)
                count = (count + ways[j]) % 1000003;
        }
        ways[i] = count;
        score[i] = best + x[i] % 11 - 4;
        out[i] = Wide(score[i]) * 1000003 + count;
    }
"""

BUCKETS = r"""

    // For each value, group active predecessors by their best score.
    using Entry = std::pair<int, int>;
    std::array<std::map<int, Entry>, 60> bins;
    std::vector<Entry> history;
    for (int i = 0; i < n; ++i) {
        int old = i - ((flags & 2) ? 127 : 43) - 1;
        if (old >= 0) {
            auto &m = bins[x[old]];
            auto [s, w] = history[old];
            auto &e = m.at(s);
            e.second = (e.second - w + 1000003) % 1000003;
            if (!(--e.first)) m.erase(s);
        }
        int best = 0, num = 1;
        for (int v = 1; v < x[i] + bool(flags & 4); ++v) {
            if (bins[v].empty()) continue;
            auto [s, e] = *bins[v].rbegin();
            if (s > best) {
                best = s;
                num = 0;
            }
            if (s == best) num = (num + e.second) % 1000003;
        }
        best += x[i] % 11 - 4;
        auto &e = bins[x[i]][best];
        ++e.first;
        e.second = (e.second + num) % 1000003;
        history.emplace_back(best, num);
        out[i] = Wide(best) * 1000003 + num;
    }
"""


def jobs():
    def service(src):
        return '#pragma once\n#include "sdk.hpp"\n' + src

    def audit(body):
        return service(
            """
inline Trace analyze(const Vec& x,int flags) {
    int n=int(x.size());
    Trace out(n);
"""
            + body
            + """
    return out;
}
"""
        )

    for title, skills, spec, types, test, stub, main, alt, solve, oracle, edits in (
        (
            "Reserved settlement windows",
            ("atomic reservation", "snapshot isolation", "partition DP"),
            LEDGER,
            "using Batch = std::vector<std::pair<int,int>>;\n",
            TRANSFERS,
            LEDGER_STUB,
            TRANSACTION,
            COPY_ON_WRITE,
            PARTITION,
            FORWARD,
            (
                ("limited && value", "false && value"),
                ("flags & 2 ? 37", "false ? 37"),
                ("flags & 4 ? 5", "false ? 5"),
            ),
        ),
        (
            "Retiring asset flights",
            ("shared futures", "weak ownership", "weighted subsequences"),
            FLIGHTS,
            FLIGHT_TYPES,
            CLIENTS,
            LOADER_STUB,
            PROMISES,
            SPLIT_MAPS,
            CHAINS,
            BUCKETS,
            (
                ("fail(exceptional)", "fail(false)"),
                ("flags & 2 ? 127", "false ? 127"),
                ("equal = flags & 4", "equal = false"),
            ),
        ),
    ):
        yield Workload(
            title,
            "Implement the concurrent service and its ordered audit.",
            skills,
            spec,
            {
                "sdk.hpp": SDK
                + "#include <chrono>\n#include <barrier>\n#include <optional>\n"
                + types,
                "main.cpp": DRIVER,
                "exercise.hpp": service(test),
            },
            {"service.hpp": service(stub), "index.hpp": audit("")},
            {"service.hpp": service(main), "index.hpp": audit(solve)},
            {"service.hpp": service(alt), "index.hpp": audit(oracle)},
            1400,
            tuple((("index.hpp" if i else "service.hpp"), *edit) for i, edit in enumerate(edits)),
        )
