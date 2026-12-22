import heapq


class Replay:
    def __init__(self, lag):
        self.lag = lag
        self.high = 0
        self.seen = set()
        self.pending = []

    def offer(self, stamp, uid):
        if uid in self.seen or stamp < self.high - self.lag:
            return []
        self.seen.add(uid)
        self.high = max(self.high, stamp)
        heapq.heappush(self.pending, (stamp, len(self.seen), uid))
        result = []
        while self.pending and self.pending[0][0] < self.high - self.lag:
            result.append(heapq.heappop(self.pending)[2])
        return result

    def finish(self):
        return [heapq.heappop(self.pending)[2] for _ in range(len(self.pending))]
