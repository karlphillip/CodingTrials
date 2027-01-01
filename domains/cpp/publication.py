"""Locked concurrent consumer and two independent trusted implementations."""

SPEC = """inbox.hpp — concurrent revision intake
Before decode, ingest a grid via Inbox(H,W). Concurrent put(row,col,version,value)
keeps the highest version per cell. Replays of the same version have equal value.
snapshot() returns a shared_ptr<const Grid> representing a consistent snapshot
(zero for missing cells). Concurrent calls must be safe. Each snapshot must
remain unchanged and valid after further writes and destruction of the Inbox.
The driver prepends two flattened snapshots, taken after initial data and
after all corrections respectively. The second grid is passed to decode.
Do not start extra threads, poll or sleep."""

PROBE = """
    std::shared_ptr<const Grid> before, after;
    {
        Inbox inbox(h, w);
        auto send = [&](int lane, bool corrections) {
            for (int j = 0; j < h * w; ++j) {
                int i = (lane % 2 ? j : h * w - 1 - j);
                int y = i / w, z = i % w, v = x[y][z];
                if (!corrections) {
                    if (i % 3 == lane)
                        inbox.put(y, z, 0, (v + 1) % 16);
                } else {
                    int rev = 1 + (lane + i) % 3;
                    inbox.put(y, z, rev, rev == 3 ? v : (v + rev + 2) % 16);
                    if (i % 7 == 0)
                        inbox.put(y, z, 0, (v + 1) % 16);
                }
            }
        };
        auto wave = [&](bool updates) {
            std::jthread a(send, 0, updates), b(send, 1, updates), c(send, 2, updates);
        };
        auto empty = inbox.snapshot();
        wave(false);
        before = inbox.snapshot();
        std::shared_ptr<const Grid> during;
        {
            std::jthread reader([&] { during = inbox.snapshot(); });
            wave(true);
        }
        // Every last write below is stale, regardless of thread interleaving.
        for (int i = 0; i < h * w; i++)
            inbox.put(i / w, i % w, 0, (x[i / w][i % w] + 1) % 16);
        after = inbox.snapshot();
        if (!empty || *empty != Grid(h, Vec(w)) || !during || int(during->size()) != h)
            return Row{-1};
        for (int i = 0; i < h; i++) {
            if (int((*during)[i].size()) != w)
                return Row{-1};
            for (int j = 0; j < w; j++) {
                int delta = ((*during)[i][j] - x[i][j] + 16) % 16;
                if (delta != 0 && delta != 1 && delta != 3 && delta != 4)
                    return Row{-1};
            }
        }
    }
    if (!before || !after || !append(*before) || !append(*after))
        return Row{-1};
    x = *after;
"""

HEADER = """\
#pragma once
#include "pipeline.hpp"
#include <memory>
#include <mutex>
#include <thread>
"""
START = HEADER + """
class Inbox {
    Grid cells;

  public:
    Inbox(int h, int w) : cells(h, Vec(w)) {}
    void put(int row, int col, int version, int value) {}
    std::shared_ptr<const Grid> snapshot() { return std::make_shared<Grid>(cells); }
};
"""
PRIMARY = HEADER + """
class Inbox {
    std::mutex guard;
    Grid data, rev;

  public:
    Inbox(int h, int w) : data(h, Vec(w)), rev(h, Vec(w, -1)) {}
    void put(int i, int j, int version, int value) {
        std::lock_guard lock(guard);
        if (version > rev[i][j]) {
            data[i][j] = value;
            rev[i][j] = version;
        }
    }
    std::shared_ptr<const Grid> snapshot() {
        std::lock_guard lock(guard);
        return std::make_shared<Grid>(data);
    }
};
"""
ALTERNATE = HEADER + """
class Inbox {
    std::mutex mutex;
    std::map<std::pair<int, int>, std::pair<int, int>> live;
    int rows, cols;

  public:
    Inbox(int h, int w) : rows(h), cols(w) {}
    void put(int i, int j, int v, int x) {
        std::lock_guard lock(mutex);
        auto &slot = live[{i, j}];
        slot = std::max(slot, std::pair{v, x});
    }
    std::shared_ptr<const Grid> snapshot() {
        auto out = std::make_shared<Grid>(rows, Vec(cols));
        std::lock_guard lock(mutex);
        for (auto [at, e] : live)
            (*out)[at.first][at.second] = e.second;
        return out;
    }
};
"""
