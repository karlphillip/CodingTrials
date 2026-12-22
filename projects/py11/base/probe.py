from engine import Replay


def solve(lag, packets):
    stream = Replay(lag)
    out = []
    for stamp, uid in packets:
        out.extend(stream.offer(stamp, uid))
        out.append(-1)
    return out + stream.finish() + [-1] + stream.finish()
