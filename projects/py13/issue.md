# Coalesced asynchronous tile reads

Concurrent readers of the same tile should share exactly one in-flight loader
task. Cancelling one waiter must never cancel shared work. Unobserved loaders
still finish. Evict successful and failed tasks when done, with no exception
left unobserved, so every later wave retries with fresh data. drain waits for all
in-flight work, consumes failures, and clears the registry. Never swallow a
waiter's cancellation. Keep Loader.get, drain and pending. The consumer starts
a wave of requests, cancels selected waiter INDICES after all enter get, then
releases I/O. It emits ordered values (-1 cancelled, -2 failed), then [-3,
number of actual loads, number of cancelled loads, pending count]. No sleeps or
polling in the implementation. Use the existing event loop.
