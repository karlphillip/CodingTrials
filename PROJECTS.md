# Project catalogue and evaluation design

The projects are synthetic snapshots. A candidate sees the failing issue, locked consumer and current implementation in a fresh conversation. The endpoint must return a complete replacement for each editable file. The runner assembles the proposed changes on the clean tree. It retains a unified diff for later review. The model cannot browse the directory, select tests, call tools or modify the build system through the benchmark.

| ID | Project issue | Evidence that distinguishes a fix |
|---|---|---|
| py11 | Telemetry replay | Strict watermark, same-time arrivals, duplicates, late packets, repeated drain |
| py12 | Build dependencies | Atomic graph edits, transient cycles, rollback, invalidations that propagate through dependents |
| py13 | Async tile loading | Coalesced loads, cancelled waiters, failures, retries, counts of I/O and pending tasks |
| py14 | Sharded index | Duplicate keys, half-open intervals and a measured logarithmic budget for index reads |
| cp11 | Recycled camera buffer | Padded rows, snapshot lifetime, vector relocation and delayed reads from another thread |
| cp12 | Sensor mailbox | Simultaneous producers, stale retransmissions, stable order and per-stream history across drains |
| cp13 | Staging allocator | Alignment, fragmentation, failed allocation rollback, ID reuse and adjacent holes |
| cp14 | Streaming resampler | Cross-chunk phase, empty chunks, early availability and exact signed midpoint rounding |
| cv11 | BGRA beacon masks, Python | NumPy and OpenCV, padding, valid pixels, morphology at borders and connected components |
| cv12 | Detector letterboxing, C++ | Asymmetric padding, independent X/Y scales, clipping and deterministic order |
| cv13 | Track association, Python | Motion prediction, class gating, globally optimal matches, minimum cost and tie ordering |
| cv14 | Depth registration, C++ | Pitched depth buffers, reprojection, behind-camera samples, collisions and exact pixel IDs |
| cg11 | Scene graph bounds, Python | Unordered parents, negative scale, shear and tight world bounds after edits |
| cg12 | Large-world camera, C++ | Tile rebasing around 1e12, small offsets, view rotation and near-plane equality |
| cg13 | Gaussian splats, Python | Full covariance, off-axis Jacobian, regularization, inverse conic and opacity |
| cg14 | Frustum clipping, C++ | All six homogeneous planes, traversal order, perspective divide and varying interpolation |

## Per-project case layout

The first four cases are development checks. Case 0 demonstrates previously working behavior. Case 1 reproduces the issue. The prompt shows both required results. Cases 2 and 3 allow the development worker to diagnose another failure. The first failing development case may be shown on a repair request.

The other 20 cases include four fixed boundaries, four targeted compatibility checks and twelve generated cases. The controls classify them by testing the original project first. A valid project has at least one failing and five passing withheld cases. The controls also require all four compatibility checks to pass on the broken version. A repaired project earns credit only when it passes the entire 24-case suite. The numbers of newly solved and preserved cases are shown independently. A large number of easy cases cannot compensate for a failed issue.

## How to inspect and extend

1. Run `python3 codingtrials.py prompt cp11` to see the exact model-facing text. Each folder in `projects/` contains an issue, a base tree and a reference overlay. `projects/shared/` holds locked input/output routines and the CMake target definitions.
2. Keep the public inputs separate from `engineering/data.py`, which generates cases and expected outputs. An independent host algorithm checks each project. For example, the graphics bounds evaluator transforms all eight corners, while the reference propagates matrices and center/extents. Depth registration and frustum clipping use rational arithmetic on the host. The OpenCV case uses a pure Python neighborhood calculation for its targets.
3. For an extension, define a new project ID, register its language, output tolerance and case generator, and provide passing and failing anchors. The reference overlay defines the exact editable paths. Update the balance and anchor tests. A new task family or scoring change requires new matched runs.
4. Re-run all controls before scoring any candidate. Use a held-back family of projects if model prompts or settings were tuned on this release. Changing random inputs can test robustness but cannot recover blindness to known problem statements.

## Limits

The C++ consumer checks observable behavior at defined synchronization points. Two real producers meet at a barrier. This is a limited schedule test. It cannot certify race freedom, latency under load, or the absence of all lifetime errors. Checked mode uses ASan and UBSan with libstdc++ assertions and leak detection disabled. The benchmark does not run ThreadSanitizer. Tests enforce observable correctness and some resource contracts. Complexity claims, internal storage policy and adherence to library restrictions still need source review.

One project measures a deterministic count of index reads. Build and process times include worker startup or driver overhead. They should never be interpreted as image-processing throughput. No performance-based bonus is mixed into functional correctness.
