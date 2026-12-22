# Shard index under a read budget

select(index, queries) must return the first and one-past-last positions of
records with low <= timestamp < high for every [low, high] query. Both positions
are the lower bound of low for empty or reversed intervals (high <= low).
The read-only index is nondecreasing, can have duplicates or be empty, and exposes
only len and integer lookup. Do not inspect internals, slice, mutate or copy it.
The probe appends 1 if the aggregate read count is <= 2 * len(queries) *
len(index).bit_length(), or 0 on budget violation. The target always ends in 1.
The consumer builds a synthetic index from [value, repeat_count] runs. A full
scan can be functionally correct and still violate the I/O contract.
