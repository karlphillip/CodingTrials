# Telemetry replay at a watermark

Packets with equal stamps vanish or arrive in the wrong batch. Keep the Replay API.
Each offer(stamp, uid) sees a nonnegative millisecond stamp and nonnegative identifier.
A packet is late only if stamp < previous highest accepted stamp minus lag.
Ignore late packets and subsequent copies of any previously accepted uid. Ignored
packets must not advance the watermark or reserve an unseen uid. After accepting,
emit pending uids with stamps strictly below (highest accepted stamp minus lag),
ordered by stamp then original arrival. Keep boundary ties pending. finish drains
all remaining entries once. Use a heap or equivalent, not a rescan of the entire
queue on each offer. The consumer inserts -1 after each returned batch.
