# Concurrent sensor mailbox and replay suppression

One Inbox receives two producers concurrently. Each stream has its own increasing
sequence, but delivery can be out of order. Under the existing mutex, keep the
greatest sequence per stream since last drain. Ignore sequences <= the highest
one already emitted for that stream, even across empty rounds. Equal (stream,
sequence) always has the same value. drain atomically emits pending triples sorted
by stream then clears pending entries, retaining the per-stream high water marks.
The first number is round count. Each round is [count, stream,sequence,value,...].
All fields are nonnegative integers. The probe joins both producers before each
drain and inserts -1 after each drain. Keep both public method signatures.
