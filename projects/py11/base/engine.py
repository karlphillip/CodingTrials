class Replay:
    def __init__(self, lag):
        self.lag = lag
        self.pending = {}
        self.high = 0

    def offer(self, stamp, uid):
        self.high = max(self.high, stamp)
        self.pending[stamp] = uid
        due = sorted(t for t in self.pending if t <= self.high - self.lag)
        return [self.pending.pop(t) for t in due]

    def finish(self):
        out = [self.pending[t] for t in sorted(self.pending)]
        self.pending.clear()
        return out
