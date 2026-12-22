# Aligned arena recycling

The ring of staging buffers fragments and drops allocations. Implement an arena
over offsets [0,capacity), not real pointers. Allocate the LOWEST free aligned
start for each positive size. A request using an already active ID must fail
without changing state. Release frees its entire block. Free space can be reused
and neighboring holes combine. Input [capacity, op,id,size,alignment,...].
op 1 requests a block and emits the start offset or -1. op 0 releases it and
emits its former offset or -1 if missing. Alignment is a power of two 1..64.
IDs, size and capacity are positive, capacity <= 1000000000. Up to 512 operations.
Use storage proportional to live blocks, independent of capacity. Preserve the API.
