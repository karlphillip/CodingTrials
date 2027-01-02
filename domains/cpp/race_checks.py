"""Supplementary contention probes for the frozen pilot, outside scoring."""

import re

# There is no ordering between calls after the gate. Each check accepts every
# legal serialization. These use separate service instances, leaving the frozen
# observations and their expected rows untouched.
PROBES = {
    "CP-091": """
        Ledger test(flags);
        auto got = together([&](int) {return test.adjust(0, 1);});
        if (got != Vec{11,12,13} || test.read(0) != 13) return {};
    """,
    "CP-092": """
        Cache test(flags);
        std::atomic<int> calls{0};
        auto got = together([&](int i) {
            return test.load(0, [&] {++calls; return i+1;}).get();
        });
        if (calls != 1 || got.front() != got.back() || got.front()<1 || got.front()>3)
            return {};
    """,
    "CP-093": """
        Mailbox test(flags);
        auto got = together([&](int i) {
            auto p = std::make_unique<int>(i);
            return int(test.push(0,p) && !p);
        });
        Vec seen;
        for(int i=0;i<3;i++)
            test.drain(0,[&](int v){seen.push_back(v);return true;});
        std::sort(seen.begin(),seen.end());
        if (got != Vec{1,1,1} || seen != Vec{0,1,2}) return {};
    """,
    "CP-094": """
        Exchange test(flags);
        auto got = together([&](int i){return int(test.run(0,[=]{return i;}));});
        Vec seen{test.take(0),test.take(0),test.take(0)};
        std::sort(seen.begin(),seen.end());
        if (got != Vec{1,1,1} || seen != Vec{0,1,2} || test.take(0)!=-1) return {};
    """,
}

GATE = """
    auto together = [](auto op) {
        std::barrier gate(3);
        Vec results(3);
        auto call = [&](int i) { gate.arrive_and_wait(); results[i]=op(i); };
        std::thread a(call,0),b(call,1);
        call(2);
        a.join(); b.join();
        std::sort(results.begin(),results.end());
        return results;
    };
"""


def instrument(key, main):
    if key not in PROBES:
        return main
    site = "    Vec x;"
    if main.count(site) != 1:
        raise ValueError("Missing pilot exercise in " + key)
    return "#include <barrier>\n" + main.replace(site, GATE + PROBES[key] + site)


def unlocked(task):
    """Only mutate the bundled primary implementation, never replay data."""
    files = task.correct.copy()
    lines = files["service.hpp"].splitlines()
    drop = re.compile(r"(std::(mutex|lock_guard|unique_lock)\s.*|[gl]\.(un)?lock\(\);)")
    kept = [line for line in lines if not drop.fullmatch(line.strip())]
    if len(kept) == len(lines) or any(
        "lock_guard" in line or "unique_lock" in line for line in kept
    ):
        raise ValueError("Could not remove synchronization for " + task.id)
    files["service.hpp"] = "\n".join(kept) + "\n"
    return files
