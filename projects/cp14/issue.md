# Streaming resampler phase continuity

Audio drifts when packet boundaries change. The input is [num,den, chunkLength,
...samples, chunkLength,...]. For each push append its samples to the logical
stream. Emit all newly available sample values at global positions k*num/den
for integers k starting at zero, up to and including the last available sample.
Linearly interpolate neighboring input samples and round to nearest integer,
halfway away from zero. Do not extrapolate or repeat an endpoint. Empty chunks
are valid. Keep O(1) state excluding output and preserve the public API.
The consumer inserts -99999 after each chunk. Samples are integers in
[-30000,30000], num and den in [1,32], at most 5000 input samples per stream.
