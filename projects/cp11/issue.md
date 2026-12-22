# Frame ownership across a recycled buffer

A producer sends a frame to a delayed consumer and immediately recycles its
padded row buffer. A queued Frame must preserve the visible pixels at construction,
even after moves or when the input storage changes. Preserve the two public
signatures in api.hpp. Store compact owned bytes with no padding. checksum is
the sum of each visible byte times its 1-based position in the packed image.
The probe queues frames from a single buffer, then reads them in a consumer
thread after production ends. Input is [width, height, pitch, count, ...bytes]
with pitch >= width, dimensions 1..16 and pitch <= 20. Return all checksums in
capture order. Edit both the header and the implementation.
