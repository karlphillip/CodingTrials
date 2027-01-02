# Two-round operator guide

Run one model at a time through the user's current local API. Keep other worktrees, historical evidence, receipts, output archives and settings intact. Use Windows PowerShell with `.\controller.cmd` or Linux/macOS with `./controller.sh`. On Windows the controller uses WSL. Keep paths relative to the checkout or use Linux paths inside WSL.

## Default run

```powershell
.\controller.cmd benchmark ModelA --config model.local.json
```

The controller automatically plans before execution, verifies the worker receipt and output paths, and checks the advertised model before generation. The default is a ranked run of all 24 Challenge 4 projects, one trial each, with distinct scheduled seeds and device telemetry. Use a fresh label. The UTC date is automatic.

- `--plan` stops after planning, with zero inference requests. Use it to inspect a configuration or diagnose a mismatch.
- `--smoke` opts into a separate unranked four-project run. Use it when testing a new integration or diagnosing a problem. Skip it on routine runs. Never use smoke scores to decide which scored results to keep.
- `--domain` limits the run to an unranked subset. `--match` requires a full ranked reference for Challenge 4.

### Model settings

Use [the JSON example](../README.md#run-a-benchmark) or the equivalent flags. Explicit flags take priority over the file. For connection fields, the file takes priority over `LEB_MODEL`, `LEB_BASE_URL`, `LEB_CONTEXT` and `LEB_TRANSPORT`. Only these JSON keys are accepted.

| Fields | Purpose |
| --- | --- |
| `model`, `base_url` | Exact served ID and supported loopback Desktop API gateway |
| `context`, `transport` | Context in tokens (default 131072) and `auto` (default), `windows` or `direct` |
| `model_name`, `model_version` | Optional display name (defaults to served ID) and required version including quantization |
| `effort`, `drafting`, `loops`, `pictures` | Reasoning effort, drafting mode and the two switches (`on`, `off` or `unknown`) |
| `strata_version`, `engine_version` | Desktop and running engine versions |

Use hyphens in flags such as `--model-version`. Settings describe the loaded runtime. Confirm unobservable settings in the serving UI for an effort comparison. Use `unknown` for unavailable metadata otherwise. A CPU vision encoder does not establish whether picture input is enabled. Never store credentials here. If required, use an authorized `LEB_API_KEY` in the process environment only.

### Preflight and recovery

On a fresh installation follow the [worker instructions](../README.md#prepare-the-worker-once). Keep the same worker image and Python patch version across comparisons. For troubleshooting use `doctor --profile challenge-4 --require-ready` (24 controls) or `inspect --config model.local.json` (model discovery only). Run submitted code only inside the isolated worker.

Keep one writer and one generation workload. Supervise unstable machines and stop on new GPU, display-driver or hardware errors. Wait for the same job if the shell backgrounds it. On interruption preserve and back up the directory, check `status`, and confirm both writer and server are idle. Only on explicit resume, repeat the original plan with `--resume --plan` and then remove only `--plan`. A saved response is reused even if its grading was interrupted. An in-flight request without a saved answer may need to be sent again. An expired repair window stays expired.

## Verify and share results

`report RUN_FOLDER` verifies completed evidence. Check the completion digest, ZIP and dashboard. Keep private answers, code, tests, machine details and archives local. Review summaries before sharing.

Each session records the Git revision and tracked modification state where available, plus the SHA-256 of the release checksum manifest. Reports show the framework version and the revisions at execution time, including resumed sessions. A historical manifest can supply its version but cannot establish a missing commit. Rendering on a newer checkout leaves that history intact.

`python tools/report.py trials.csv` writes a standalone, unverified preview under `reports/`. Use `--out path.html` for another fresh file outside run folders. The original ten columns are preserved. Exports include `domain` and one `run_json` cell with shared metadata, followed by the request measurements described below. Scores and request counts are computed from the project rows. The older format has no wall time, so the preview labels summed project time separately. Use the complete folder with `dashboard` for a verified export.

### Throughput

**Round 1** covers the same projects in matched runs. **Recovery** covers only first-round misses and can include multiple attempts on each project. Compare those rates separately. The comparison chart shares a scale across both rounds and all models. Expand a domain to see individual projects.

Each rate divides the sum of completion tokens by the sum of model request seconds for the same calls. This includes prompt processing and API overhead. Grading and time between requests are excluded. Tokenizers can differ between models, so consider time per solve and scores alongside tok/s.

- A call needs a reported completion count and positive duration. Zero output tokens is a measurement. Missing counts and zero durations are excluded from both sums. An asterisk marks partial coverage. Timeouts still count toward total run time and remain in **Request details**.
- Draft acceptance divides total accepted by total offered draft tokens across calls reporting both counters. No offers means no acceptance rate. The scatter plot uses only requests with both measures. Pearson correlation requires at least three paired points and variation on both axes.
- The CSV adds `round1_completion_tokens`, `round1_tok_s`, `round1_drafts_offered`, `round1_drafts_accepted` and their `round2_` counterparts. These spreadsheet columns require full coverage for that metric. Skipped rounds and incomplete measurements stay blank. Rates are rounded to six decimal places.
- Each project's `requests_json` is an ordered array of round, result status, model seconds, prompt and completion counts, and draft counters. It excludes prompts, replies, code and provider payloads. Reports calculate rates from the original measurements and check the flat columns for consistency.

The tool reads older ten- and twelve-column files but cannot reconstruct missing request data from totals. To export from a sealed Challenge 4 folder, use a fresh path outside all evidence folders. Verification runs offline before writing. No inference or rescoring is required.

```sh
python tools/report.py --export-csv runs/v5/challenge-4/ModelA-all-projects --out reports/ModelA.csv
python tools/report.py reports/ModelA.csv --out reports/ModelA.html
```

### Compare CSV files

```sh
python tools/report.py --compare glimmer.csv nemochonk.csv qwen4.csv --out comparison.html
```

Supply 2 to 26 distinct files from a single matching two-round profile. Letters A through Z follow input order. Without `--out`, the tool creates `reports/comparison.html`. Existing files and evidence folders are protected.

- Projects match by ID even if the rows were reordered. Different project sets, conflicting recorded protocols, scopes or context sizes stop the export. An older ten-column CSV lacks protocol metadata, so comparisons that include one are descriptive and carry a warning. Keep older challenges in their original dashboards.
- The **Budgeted** view shows first attempts. **Final** includes recoveries. Expand a domain for per-project times and retries. The recovery percentage uses every first-round miss, including any project that ran out of time before a retry.
- **Head to head** shows every pair. A positive gap favors the first letter shown. Matching full ranked exports include the controller’s paired project intervals. CSV previews cannot verify the underlying evidence.
- Cards show active time and active seconds per final solve. Run details also show elapsed time including downtime. Completion tokens and estimated energy per solve include failed attempts. New CSV exports carry the completion total when available. Missing measurements stay blank or show a dash.

## Compare models

Use the first **scored** folder as `--match RUN_FOLDER` for each later scored run. This verifies the completed reference and binds worker, software, task order, context, transport, scoring policy and request seed schedule. It does not configure the engine. A smoke or focused run cannot be a scored reference. Give each label a new name. After all runs, export a fresh comparison outside the evidence folders.

```sh
./controller.sh dashboard runs/v5/challenge-4/A-all-projects runs/v5/challenge-4/B-all-projects runs/v5/challenge-4/C-all-projects --out benchmark-logs/three.html
```

For an effort experiment, first run High and then change only the effort to X-High in the serving UI if supported. Keep the actual model, version, context, drafting, loop setting, picture input, software, machine, display configuration, power and other sampling settings fixed. For X-High use `--match PATH_TO_HIGH --effort-only`. This checks recorded settings, requires known values and rejects unchanged effort. The same models can be included in the wider dashboard. Inspect per-project wins, losses, truncations, timed recoveries, elapsed and model time. A larger final score may reflect both speed and reasoning. Compare budgeted success separately.

## Challenge 9 pilot revision 2.1

Use `challenge-9-pilot-r2.1` for new runs. It clarifies two instructions in the 16 unranked revision 2 projects. CG-097 uses the 5×5 square for the blocker search and the full radius-dependent square for filtering. CV-097 computes left and right costs independently before checking consistency. Both profiles use identical inputs, expected outputs, references, grading, schedules and time limits.

The new profile has its own protocol identifier, control receipt and run directory. Keep the existing run directories intact. Use the same profile for both sides of a matched comparison.

| Suffix | Python | C++20 | Vision with OpenCV | Graphics with C++20 |
| --- | --- | --- | --- | --- |
| 095 | Contradictory link lifetimes | Retiring snapshots | Robust rectification | Bounded translucent traversal |
| 096 | Restricted depot tours | Generation-safe arena | Bidirectional patch motion | Perspective coverage resolve |
| 097 | Versioned rank deviations | Cancelable dependency graph | Directional stereo aggregation | Cascade transition filtering |
| 098 | Prefix fleet assignment | Idempotent clearing | Association through occlusions | Subpixel history and bloom |

Each task has one editable implementation file, four development cases and 24 withheld cases. The locked drivers check exact outputs. In CG-095 a tree has 4,096 leaves and the five rays share a limit of 1,024 node reads. The query API is part of the task contract. The read limit applies to calls through that API.

Round 1 is the primary score and allows 16,384 completion tokens and 360 seconds. Each strict miss gets **300 seconds total for recovery**, including time between attempts and downtime after the window starts. A reply received before expiry can finish grading after the deadline. The controller supplies only development feedback.

Use a fresh label with the same model configuration for the plan and run. Stop if a command fails.

```powershell
.\controller.cmd setup --profile challenge-9-pilot-r2.1 --jobs 2
.\controller.cmd doctor --profile challenge-9-pilot-r2.1 --require-ready
.\controller.cmd benchmark ModelA --profile challenge-9-pilot-r2.1 --config model.local.json --plan
```

The plan makes no model requests. Check for 16 verified controls, 16 projects, one repeat, `ranked: false`, `smoke: false`, `round2.deadline_s: 300`. Load the configured model with the same context length as the JSON file. The controller checks the advertised context at the start of the actual run.

```powershell
.\controller.cmd benchmark ModelA --profile challenge-9-pilot-r2.1 --config model.local.json
```

Once the dashboard and archive are saved, you can unload the model to free memory. Replay uses Docker and the saved answers.

```powershell
.\controller.cmd threadcheck --profile challenge-9-pilot-r2.1 --repeats 3 --replay runs/v5/challenge-9-pilot-r2.1/ModelA-all-projects
```

## Challenge 9 pilot revision 2

Use `challenge-9-pilot-r2` for the original 095–098 prompts. Use `challenge-9-pilot` for 091–094. Each profile retains its own reports and receipts. To resume, replay or match a historical run, specify its exact profile and folder. For example, to replay a completed revision 2 run named ModelA, use the original worker image and run the following commands.

```powershell
.\controller.cmd doctor --profile challenge-9-pilot-r2 --require-ready
.\controller.cmd threadcheck --profile challenge-9-pilot-r2 --repeats 3 --replay runs/v5/challenge-9-pilot-r2/ModelA-all-projects
```

### Recovering from a Windows resource error

If Windows reports `Wsl/Service/CreateInstance/CreateVm/HCS/ERROR_NO_SYSTEM_RESOURCES` before replay starts, the VM could not start. The completed benchmark remains on disk. Unload the model and free host memory. If WSL still cannot start, save work in **all** WSL distributions and stop any running jobs before using `wsl.exe --shutdown`. This stops all WSL distributions and their services. Start Docker again if needed, verify `wsl.exe --exec docker info` in the controller distribution, then retry `doctor` and `threadcheck` with the original profile. No new generation is needed.

### Checking concurrency in Challenge 9

The revised scored C++ drivers start three calls on the same service from a barrier and check outcomes against permitted histories. For CP-091 through CP-094 the original scored drivers stay frozen. Only their separate ThreadSanitizer replay adds a contention probe. The probes check the returned values and the state after joining. For example, three concurrent adjustments must return a permutation of 11, 12 and 13 and leave a balance of 13.

In every Challenge 9 profile, `threadcheck` first confirms its known race. For each project it then runs a copy of the bundled primary implementation with locking removed. **A reported race for that copy is expected.** A clean run, startup failure, timeout or unrelated crash of this negative control stops the check. Both unmodified references and each passing saved solution must pass every requested repetition without a report. A pass covers the exercised schedules and cannot prove race freedom.

To recheck a completed original pilot use its original folder and Docker image with `threadcheck --profile challenge-9-pilot --repeats 3 --replay RUN_FOLDER`. Replay sends no generation requests and leaves existing results unchanged. Native mode runs bundled controls only and never creates Docker receipts.


## Challenge 9 pilot

Select `challenge-9-pilot` for 16 unranked projects. Each has three editable files, four development cases and 24 withheld cases. The primary metric is Round 1 accuracy. The controller also reports recoveries, final accuracy, last-attempt failures, hidden rejections and perfect domains. Keep the pilot separate from ranked runs.

| Suffix | Python | Concurrent C++20 | Vision with OpenCV | Graphics with C++20 |
| --- | --- | --- | --- | --- |
| 091 | Preference ranking with retractions | Optimistic transfers | Block motion and drift | Homogeneous clipping |
| 092 | Expiring links | Shared futures across cache generations | Stereo surfaces | Perspective depth and color |
| 093 | Minimum forest counts | Bounded queues and rollback | Boresight correction | Subpixel filtered shadows |
| 094 | Persistent range updates | Ordered publication after exceptions | Occluded targets | Morton traversal with a query limit |

**Round 1** allows 16,384 completion tokens and a 360-second timeout. Each strict miss gets **one 300-second Round 2 window** shared by all repairs, including feedback construction, grading and checkpointing. Downtime counts against a started window. A reply received before expiry may finish grading afterwards. A reply received at or after the deadline cannot score. The controller omits the Round 2 token cap. Previous profiles keep their original budgets and protocols.

The driver shows isolated masks in development examples and combines them in larger cases. A mask is a literal value. For example, flags 5 activates masks 1, 4 and 5. The Python problems include ranking up to 15 items and branching updates to arrays of up to 67,601 elements. Concurrent services must permit progress while a callback is paused. The graphics pyramid limits reads to 341 per frame. Public failure details identify the affected stage when available. Withheld cases provide no repair details.

From the project directory with the selected model ready, run each command in order. Stop if a command fails.

```powershell
.\controller.cmd setup --profile challenge-9-pilot --jobs 2
.\controller.cmd doctor --profile challenge-9-pilot --require-ready
.\controller.cmd benchmark ModelA --profile challenge-9-pilot --config model.local.json --plan
```

Check for 16 controls, 16 projects, one repeat, `ranked: false`, `smoke: false`, `round2.deadline_s: 300` and zero requests. Choose a fresh label and use it consistently.

```powershell
.\controller.cmd benchmark ModelA --profile challenge-9-pilot --config model.local.json
.\controller.cmd threadcheck --profile challenge-9-pilot --repeats 3 --replay runs/v5/challenge-9-pilot/ModelA-all-projects
```

The dashboard is in the replay directory. ThreadSanitizer checks the known race, both controls and any passing submitted solutions for CP-091 through CP-094. It does not change benchmark scores. Add `--match runs/v5/challenge-9-pilot/ModelA-all-projects` to the second model's plan and run to compare full pilots. Use a new label. The profiles are opt-in. The default benchmark is unchanged.

## Challenge 8.1

Use `--profile challenge-8.1` throughout the Challenge 8 commands below with a fresh label. The 32 projects retain the original scoring, cases, solutions and budgets. Prompts now use literal masks 1, 2 and 4 with an example of a combined mask. CG-089 specifies the intensity values selected from the cumulative histogram. The two profiles have independent receipts and protocol IDs. Use `challenge-8` when resuming an existing run, replaying its solutions or comparing with an original 8.0 run.

The bounded seven-element Python tasks permit enumeration. The concurrent service tests allow coarse locking where it satisfies the contract. Interpret these scores as functional correctness on those workloads. They do not measure scaling or throughput.

## Challenge 8

Use `--profile challenge-8` for 32 ranked projects with two editable files apiece. The eight pilot projects keep their own profile and receipts. Only a full run of the new collection is ranked. Each project has four development cases and 24 withheld cases. The primary metric is Round 1 accuracy. The report also shows recovery, final solves, failure types and perfect domains.

| Suffix | Python | C++20 | Vision with OpenCV | Graphics with C++20 |
| --- | --- | --- | --- | --- |
| 083 | Timetables and express passes | Optimistic edits and median partitions | Stabilization with drift | Depth-gated splats |
| 084 | Rotating multicover | Ordered futures and nested matches | Paired component tracking | Relief mapping and reprojection |
| 085 | Antiparallel cuts | Recursive listeners and parity components | Panoramic ridge tracking | Winding stencil distance fields |
| 086 | Shift register parsing | Pinned LRU and order statistics | Distance-map focus changes | Layered fog and persistent glow |
| 087 | Expiring preferences | Dependency cancellation and oscillations | Silhouette spans | Cubemap error diffusion |
| 088 | Dual crane trajectories | Range leases and circular placement | Closed-loop orientation | Stroke coverage and falloff |
| 089 | Wrapping rectangles | Branching undo and mirrored motifs | Palette eviction | Mip sampling and local exposure |
| 090 | Backbone auctions | Parallel exceptions and dispatch | Coherent seams | Ambient occlusion and seams |

The driver checks both processing stages. Public development cases report raw observations, so a failed pixel comparison can identify the frame, coordinates, expected value and actual value. Large examples in the prompt are abbreviated. Withheld cases check both stages with compact integer summaries. A development pass followed by a withheld failure prompts a general review and reveals no withheld values. Earlier profiles keep their original diagnostics.

Round 1 allows 16,384 completion tokens and 360 seconds. A strict failure opens a separate 360-second repair window without a controller token cap. A generation timeout means there was no timely answer to grade. Interpret it separately from a completed answer with wrong output. Difficulty goals are calibration targets. The grader awards every strict pass.

Load the intended model, check the configuration file and choose a fresh label. Stop if a command fails.

```powershell
.\controller.cmd list --profile challenge-8
.\controller.cmd setup --profile challenge-8 --jobs 2
.\controller.cmd doctor --profile challenge-8 --require-ready
.\controller.cmd benchmark ModelA --profile challenge-8 --config model.local.json --plan
.\controller.cmd benchmark ModelA --profile challenge-8 --config model.local.json
.\controller.cmd threadcheck --profile challenge-8 --repeats 3 --replay runs/v5/challenge-8/ModelA-all-projects
```

Check for 32 verified controls. The plan should show 32 projects, one repeat, `ranked: true`, `smoke: false` and zero requests. The benchmark writes `report.html` in the replay directory and a private ZIP beside it. To compare a second contestant use a new label and add `--match runs/v5/challenge-8/ModelA-all-projects` to both benchmark commands. The pilot has a different protocol and cannot serve as a matched reference.

ThreadSanitizer checks the known race first, then both controls and any passing submitted solutions for CP-083 through CP-090. It makes no model requests and leaves scores unchanged. Observed passes apply to the schedules exercised. Missing passing submissions are explicitly skipped. Developers can run the bundled examples alone with `./controller.sh native-controls --profile challenge-8` and `./controller.sh threadcheck --profile challenge-8 --native --repeats 3`. These native commands create no Docker receipt.

## Challenge 8 pilot

Use `--profile challenge-8-pilot` for **eight unranked projects**, two per domain. The default profile and earlier runs stay unchanged. Each project has two editable files. The locked driver checks intermediate results as well as final outputs. Round 1 remains the primary measure. It allows 16,384 completion tokens and 360 seconds. A strict failure opens a separate 360-second repair window with development feedback only.

| ID | Project | What the driver checks |
| --- | --- | --- |
| PY-081 | Cancellation during rollback | Concurrent preparation, retries, ordered cleanup under repeated cancellation and interval selection |
| PY-082 | Revision window statistics | Lockstep input, retained records, stacked revisions, expirations, weighted medians and inversion counts |
| CP-081 | Reserved settlement windows | Atomic batches, conflict rejection, independent progress, rollback, snapshot lifetime and optimal partitions |
| CP-082 | Retiring asset flights | Leader election, future completion, invalidation races, weak ownership and weighted subsequences |
| CV-081 | Identity through occlusion | OpenCV segmentation and global assignment through missing frames with exact tie counts |
| CV-082 | Stereo gaps and reacquisition | Patch costs, ordered correspondences, occlusion runs and temporal depth priors |
| CG-081 | Clipped multisample history | Edge ownership, clipping, transparent depth ties, reprojection and history rejection |
| CG-082 | Voxel shadow transport | Exact face crossings, shadow attenuation and shortest paths from distinct sources |

### Pilot run from PowerShell

Load the intended model in the local server and check the settings in your configuration file. Use a fresh label. Stop if a command fails.

```powershell
.\controller.cmd list --profile challenge-8-pilot
.\controller.cmd setup --profile challenge-8-pilot --jobs 2
.\controller.cmd doctor --profile challenge-8-pilot --require-ready
.\controller.cmd benchmark ModelA --profile challenge-8-pilot --config model.local.json --plan
.\controller.cmd benchmark ModelA --profile challenge-8-pilot --config model.local.json
.\controller.cmd threadcheck --profile challenge-8-pilot --repeats 3 --replay runs/v5/challenge-8-pilot/ModelA-all-projects
```

Check for eight verified controls and a plan showing eight projects, one repeat, `ranked: false` and zero generation requests. The run writes `report.html` in the replay directory and a private ZIP beside it. To compare a second contestant, use a fresh label with the same profile and `--match runs/v5/challenge-8-pilot/ModelA-all-projects`. Only full pilots qualify for matching. A smoke run selects 081 in each domain.

### Interpreting the pilot

Use the first and last attempt outcomes to distinguish algorithm errors from build, formatting and generation failures. Each solve changes the aggregate by 12.5 percentage points. For a rough calibration against 40–60% direct and 65–85% final, the nearest in-range outcomes are 4/8 and 6/8. A single run is a small sample. Above four solves at least one two-project domain must be perfect. Track those domains separately when choosing what to expand. The pilot has no score cap.

CP-081 pauses a validated transaction while the driver requests a conflicting operation, a disjoint commit and a snapshot. A watchdog releases a stalled callback. CP-082 accepts both legal orders of completion and invalidation. The separate ThreadSanitizer replay checks the known race, both controls and any passing submissions on the original worker. It cannot prove correctness on every schedule and leaves scores unchanged.

For local checks of the bundled code on Linux, run `./controller.sh native-controls --profile challenge-8-pilot` and `./controller.sh threadcheck --profile challenge-8-pilot --native --repeats 3`. Both use only trusted fixtures. Docker setup creates the worker receipt. Each reference must pass all 28 cases. Each of the three faulty variants must pass development and fail a distinct set of withheld cases. The starter must fail in all three partitions and retain a withheld success.

## Challenge 7

Use `--profile challenge-7` for 32 multi-file projects, eight per domain. The full run is ranked. A single domain or a four-project smoke run is unranked. Challenge 4 remains the default. Use a fresh label for every new run and keep the original model and worker settings for a resume.

| IDs | Workload | What the driver observes |
| --- | --- | --- |
| PY-071 through PY-078 | Event streams up to 46,000 records, rollback, leases, bounded async reads and online queries | Per-event admission or async concurrency, retries, stable order, ingestion and query results |
| CP-071 through CP-078 | C++20 concurrent services and their audit algorithms | Move ownership, stop and drain, transaction rollback, immutable snapshots, weak interning, reentrant callbacks and ordered output |
| CV-071 through CV-078 | Synthetic camera sequences with calibration targets, stereo, optical flow or binary correspondence | Required OpenCV calls, measurements, reconstruction and a regularized trajectory with optimal path counts |
| CG-071 through CG-078 | Two-frame CPU rendering with perspective clipping, visibility, translucency or deferred lighting | Frame and composite checks, exact tile loss, allocation and multiplicity |

### Run from PowerShell

```powershell
.\controller.cmd list --profile challenge-7
.\controller.cmd setup --profile challenge-7 --jobs 2
.\controller.cmd doctor --profile challenge-7 --require-ready
.\controller.cmd benchmark ModelA --profile challenge-7 --config model.local.json --plan
.\controller.cmd benchmark ModelA --profile challenge-7 --config model.local.json
.\controller.cmd threadcheck --profile challenge-7 --repeats 3 --replay runs/v5/challenge-7/ModelA-all-projects
```

Check the plan for 32 projects, ranked mode and zero requests. The final command runs the race detector control, both trusted implementations and each passing C++ submission in the original Docker image. This diagnostic is separate from the score. A clean replay only covers the schedules exercised.

For a matched second contestant, use `--match runs/v5/challenge-7/ModelA-all-projects` with the same profile and a new label. Profiles have separate controls, schedules and run directories. Keep earlier reports in their original profiles. A score of 32/32 remains possible.

### Interpretation and controls

Round 1 is the primary score. The terminal and Markdown reports break down the first and last recorded attempts by status, including build, format, runtime and correctness failures. The last attempt can fail before the overall repair window closes with a deadline. See the ranked summary for domains solved perfectly before and after repair. Domains reuse some service and stage contracts. Treat a single result as a measurement on this collection, with no claim that its eight tasks per domain are independent samples.

Each project has four development cases and 24 withheld cases. The prompt specifies all three policy bits. Development exercises the base behavior. Withheld cases combine the policies and include empty and full workloads. A driver expands each deterministic seed into a workload and records intermediate checks, including sampled values and integer checksums, to keep result files compact. The fixtures are public in the repository and withheld from the model during evaluation.

The four `*_answers.py` modules store the expected integer rows. Each row is checked against two bundled implementations. The starter must fail in all partitions and pass at least one withheld case. Each of three policy faults must pass development and fail a distinct set of withheld cases. C++ and graphics controls must agree in optimized and address/undefined-behavior sanitizer builds. The Linux commands `./controller.sh native-controls --profile challenge-7` and `./controller.sh threadcheck --profile challenge-7 --native --repeats 3` are for trusted bundled sources only. Docker setup creates the receipt required for inference.

## Challenge 6

Use **challenge-6.1** for new measurements. Its locked C++ driver includes `<thread>` directly. The original `challenge-6` driver relied on an editable header. Existing archives and control receipts stay bound to the original driver. For a historical replay select the original profile. Do not mix the profiles in a matched comparison or overwrite the original scores. The project cases, budgets and schedule are unchanged.

`--profile challenge-6.1` selects 32 new projects, eight per domain (061 through 068). It has a separate receipt, schedule and protocol under the v5 framework. Challenge 4 stays the default. Use a fresh label and the same inference settings for every model under comparison.

Each project connects three editable stages. The driver checks the output of the first two stages as well as an optimal cost and the number of ways to attain it. Each C++ project also ingests out-of-order revisions from concurrent writers and publishes immutable snapshots. Projects 062 and 065 in each domain include legacy code to repair. Other projects supply interfaces and a starter. A single reply must contain every editable file. The 16,384-token first answer and the shared 360-second repair window are unchanged.

| Domain | Example work |
| --- | --- |
| Python | Restore nested transactions, reconstruct connectivity after rollbacks, resolve late arrivals and optimize a stream |
| C++ | Preserve smart pointer lifetimes under concurrent updates, handle memory fragmentation and find a canonical allocation |
| Vision | Associate image regions, reconstruct scanline motion and optimize a seam using Python, NumPy and OpenCV |
| Graphics | Rasterize multisample coverage, composite splats in depth order and reconstruct history across scene cuts |

### Run from PowerShell

Use the existing v2 Docker worker. On a new installation first follow the [setup instructions](../README.md). Load the target model and check the local settings file, including the port, model ID, context, reasoning effort and runtime versions.

```powershell
.\controller.cmd list --profile challenge-6.1
.\controller.cmd setup --profile challenge-6.1 --jobs 2
.\controller.cmd doctor --profile challenge-6.1 --require-ready
.\controller.cmd threadcheck --profile challenge-6.1 --repeats 3
.\controller.cmd benchmark ModelA --profile challenge-6.1 --config model.local.json --plan
.\controller.cmd benchmark ModelA --profile challenge-6.1 --config model.local.json
.\controller.cmd report runs/v5/challenge-6.1/ModelA-all-projects
```

Setup verifies the two solutions, starter and three faults on each project without inference. Plan should show 32 projects, `ranked: true`, `smoke: false` and zero requests. The separate thread diagnostic verifies a known race before running both trusted implementations on all eight concurrent projects. It does not contribute to the score. To run it on passing model submissions too, use the same image and an isolated Docker worker.

```powershell
.\controller.cmd threadcheck --profile challenge-6.1 --repeats 3 `
    --replay runs/v5/challenge-6.1/ModelA-all-projects
```

If interrupted, restore the same endpoint, model and settings. Repeat the benchmark command with the **same label** and `--resume`. Downtime counts against an already-started repair window. Keep the original evidence intact.

To compare a second loaded model, use a new label and the first completed folder.

```powershell
.\controller.cmd benchmark ModelB --profile challenge-6.1 --config other.local.json `
    --match runs/v5/challenge-6.1/ModelA-all-projects
```

### Interpret the results

The primary result is Round 1 strict passes out of 32. The terminal summary lists any domains with 8/8 at Round 1 and after recovery. Treat a full domain as a signal to add harder projects in a future collection. Every correct answer earns credit, including a perfect run. Only the complete 32-project selection is ranked. Smoke checks use 061 and single-domain studies use eight projects. Both are unranked.

The projects combine reusable stages in different ways. Task scores can therefore be correlated. Use matched runs and report first-attempt solves, final solves and time separately. One run cannot establish a model's failure probability. Compare the same pack and protocol, and disclose changes in model settings or prior exposure.

On a trusted Linux developer host, `./controller.sh native-controls --profile challenge-6.1` and `./controller.sh threadcheck --profile challenge-6.1 --native --repeats 3` exercise only bundled sources. Neither creates a Docker receipt.

## Challenge 5

The full `challenge-5` collection schedules 32 new projects. Each domain contributes IDs 053 through 060. The original pilot and Challenge 4 remain available with their existing receipts and protocol IDs. Challenge 4 stays the default while the difficulty of the new collection is measured.

| Domain | Projects in ID order |
| --- | --- |
| Python | Ordered async fan-out, schema changes, versioned quantiles, crew rotation, event-time joins, shared async cache, formula engine, optimal byte patches |
| C++ | Concurrent image pool, stable iterators, work stealing, SPSC queue, callback dispatcher, allocator-aware storage, lazy ranges, constrained routing |
| Vision | Feature crossings, tiled segmentation, planar stabilization, rolling shutter, stereo matching, pose disambiguation, panorama seams, trajectory stitching |
| Graphics | Scene graph edits, skinning, clipped multisampling, hierarchical depth, render graph scheduling, temporal reconstruction, sparse media, cross-queue barriers |

### Prepare and compare runs

Use the usual worker image. Each profile needs its own setup receipt. These checks and the plan send no model requests.

```powershell
.\controller.cmd list --profile challenge-5
.\controller.cmd setup --profile challenge-5 --jobs 2
.\controller.cmd doctor --profile challenge-5 --require-ready
.\controller.cmd threadcheck --repeats 3
.\controller.cmd benchmark ModelA --profile challenge-5 --config model.local.json --plan
```

For a smaller calibration run, use `challenge-5-calibration` in setup, doctor, benchmark and paths. It takes PY-053/058, CP-053/055, CV-053/057 and CG-053/057 from the new collection. These eight overlap the full collection, so disclose prior exposure when interpreting results. A complete calibration run supports descriptive matching under its own protocol. Smoke runs take project 053 in each selected domain and cannot be matched.

When ready for inference, choose a fresh label per run and check that each settings file describes the model actually loaded.

```powershell
.\controller.cmd benchmark ModelA --profile challenge-5 --config model.local.json
.\controller.cmd benchmark ModelB --profile challenge-5 --config other.local.json `
    --match runs/v5/challenge-5/ModelA-all-projects
```

Only the full 32-project selection is ranked for Challenge 5. **Round 1 is the primary score**. Report recovered projects over eligible first-round misses and the final total separately. The shared recovery window, first strict pass, token budgets, generation seeds and development-only feedback follow the same rules as Challenge 4. A hidden rejection counts one response that passed development and failed withheld grading, including repair responses. Active time per final solve divides the sum of active session durations by final solves. It is unavailable when no project passes.

Setup checks 896 cases across the collection. Each project has two correct implementations, a starter and three intentionally faulty implementations. Every faulty implementation must pass all four development cases and fail at least one of the 24 withheld cases. Each of the three defects must fail a different set of withheld cases. The starter must both pass and fail withheld cases. C++ and graphics require agreement between optimized and ASan/UBSan builds. Controls establish that specific defects are detected. Model difficulty requires separate measurements.

### Multithreading checks

The scored worker runs real C++20 threads in these four projects. Barriers, latches, stop tokens and explicit handoffs control progress. The probes check observed behavior without scoring wall-clock speed. The worker deadline bounds deadlocks.

| ID | Behavior checked |
| --- | --- |
| CP-053 | Concurrent publication, alias ownership, stale generations and last-reader release |
| CP-055 | Persistent worker identity, local LIFO and remote FIFO order, cyclic stealing, cooperative stop, rejection and joins |
| CP-056 | Full and empty boundaries, capacity one, non-power-of-two wraparound and ordered concurrent transfers |
| CP-057 | Snapshot order, reentrant mutation, replacement, throwing callbacks and retired capture lifetime |

`threadcheck` is an additional diagnostic. It first requires ThreadSanitizer to identify a known data race. A separate instrumented build checks both trusted solutions on all 28 traces per project, twice by default. Choose 1 to 10 repetitions. A clean run cannot establish lock freedom or prove all possible interleavings safe. This command never changes scores or writes a setup receipt.

On some Linux and WSL hosts, a randomized mapping can conflict with ThreadSanitizer's reserved address space. [Older runtimes can fault before printing the mapping error](https://github.com/google/sanitizers/issues/1716). The diagnostic marks entry to and return from GCC's first `__tsan_init` call, before project constructors. It retries only the exact `unexpected memory mapping` fatal or a silent `SIGSEGV` between those markers. Any stdout, additional diagnostic, missing entry marker or completed initialization rules out a retry. Project crashes, race reports, timeouts and trace mismatches fail the check.

The launcher reuses the same binary and input and retains the original 10-second run deadline across at most 128 starts. Retry counts distinguish mapping errors from initialization signals. They describe prior starts and do not count as repetitions. On failure, check the final status, exit code and diagnostic excerpt immediately below the counts.

If initialization still fails, the thread diagnostic remains unverified. Check `doctor --profile challenge-5 --require-ready` for benchmark readiness independently. There is no need to change host address randomization, relax Docker isolation or rebuild an already verified scoring worker. For the bundled controls only, a separate Linux host with a compatible TSan runtime can run the native command below.

To check the passing answers of a completed full or C++ run, use the original Docker image and receipt. The controller verifies the sealed evidence before replay. Only Docker executes saved answers.

```powershell
.\controller.cmd threadcheck --replay runs/v5/challenge-5/ModelA-all-projects --repeats 3
```

For development on a trusted Linux host, these commands exercise bundled sources only. They require a C++20 compiler with sanitizer runtimes, Python, NumPy and OpenCV. Native checks leave Docker readiness unchanged.

```bash
./controller.sh native-controls --profile challenge-5
./controller.sh threadcheck --native --repeats 3
```

## Challenge 5 pilot

Run the pilot explicitly with `benchmark --profile challenge-5-pilot`. It uses the two-round budget, repair policy and isolated CPU worker. It has a separate receipt, schedule, protocol identity and output directory. All pilot runs are **unranked**. The historical design inventory called `pilot` remains separate.

| Domain | Expert | Challenge |
| --- | --- | --- |
| Python | PY-051 · Streaming median with expiry, correction and cancellation | PY-052 · Ordered async prefetch with cancellation, failure and cleanup |
| C++ | CP-051 · Aliasing smart pointers across frame replacement and retirement | CP-052 · Retry-safe recorder with injected clocks and sinks |
| Vision | CV-051 · Track features across occlusion with OpenCV | CV-052 · Synchronize cropped, distorted stereo observations and recover depth |
| Graphics | CG-051 · Preserve an affine scene hierarchy during reparenting | CG-052 · Schedule render passes with minimum compatible transient storage |

Each project has 4 development, 14 additional regression and 10 stress cases. All 28 must pass. C++ must also pass the checked build. CG-051 allows absolute error up to 1e-6. All other outputs are exact integers. Tracking requires every visible point after rounding, every rejection and immediate recovery of a returning ID. Stereo requires every pairing, validity decision and depth rounded to millimeters. The worker generates images locally using NumPy and OpenCV. No camera, codec, network or GPU is needed for grading.

Use a fresh label and a [local settings file](../README.md#run-a-benchmark) matching the actual model loaded in Strata. The following PowerShell sequence assumes the shared worker image already exists. On a fresh machine follow [worker setup](../README.md#prepare-the-worker-once) first.

```powershell
.\controller.cmd list --profile challenge-5-pilot
.\controller.cmd setup --profile challenge-5-pilot --jobs 2
.\controller.cmd doctor --profile challenge-5-pilot --require-ready
.\controller.cmd inspect --config model.local.json
.\controller.cmd benchmark Qwen4-Pilot-01 --profile challenge-5-pilot --config model.local.json --plan
```

Check for 8 verified controls, the intended served ID, `ranked=false`, 8 projects and zero generation requests. Run the same command without `--plan` once ready.

```powershell
.\controller.cmd benchmark Qwen4-Pilot-01 --profile challenge-5-pilot --config model.local.json
.\controller.cmd report runs/v5/challenge-5-pilot/Qwen4-Pilot-01-all-projects
```

For another model add `--match runs/v5/challenge-5-pilot/Qwen4-Pilot-01-all-projects` to a full pilot command with a different label and matching settings. Comparisons are descriptive. Smoke runs and domain subsets cannot be matched. Report the first-attempt count, recovered misses and final count separately. Eight projects give an initial difficulty check. One result changes a domain's solve rate by 50 percentage points.

## Supplemental Challenge 4 audit

The audit adds 16 pairs of separate inputs across 16 projects, four pairs per domain. For each pair, a deliberately faulty input transformation leaves every existing row unchanged and maps case A onto case B. The two expected answers differ under the original grading tolerance. This tests whether the added case detects a specific assumption. It says nothing about a particular model until its answer is replayed.

```powershell
.\controller.cmd audit
.\controller.cmd audit runs/v5/challenge-4/ModelA-all-projects --out summary-audit.json
.\controller.cmd audit --controls
.\controller.cmd audit runs/v5/challenge-4/ModelA-all-projects --replay --out replay-audit.json
```

- The first command checks the 32 frozen inputs, repository oracles, original-case invariants and numeric discrimination offline. With a sealed full Challenge 4 folder it also verifies the evidence, summarizes first-attempt outcomes and counts development passes rejected by the withheld tests across all attempts. The optional JSON destination must be new and outside the input folder.
- `--controls` requires the existing Challenge 4 Docker receipt. It checks both bundled solutions and the faulty adapter in every build mode. Use `setup --profile challenge-4` if a receipt is missing.
- `--replay` requires the original image ID and repeats the controls before grading the selected passing answers in Docker. Unsolved projects are marked separately. The output lists failed case letters and build status without exporting replies, diagnostics or code. Keep the original run folder and its private archive intact.

No audit mode makes model requests, changes the original score, writes to the input run or feeds supplemental cases back into recovery.

## Scoring and time

The official pack contains 20 unchanged anchor projects plus four harder candidates. The new projects require optimal encoding with overlapping copies, routing with periodic transfers, feature tracking across occlusions and compositing large volumes without visiting every sample. These raise the intended difficulty. Calibration needs measured model results. Six tasks per domain give each domain 25% of the total. No repeats are pooled. A scored domain reaching 6/6 in any run is flagged in `expand_next`. Increase its project count and difficulty in the next pack, maintain domain balance and freeze the current pack.

- **Round 1** starts with a fresh project prompt, temperature 0.2, one request, a 16,384 completion-token allowance and a 360-second request timeout. A pass requires all 28 cases in every required build. A length finish counts as a truncation. All strict failures qualify for round 2, including failures after a development pass.
- **Round 2** starts after the first failure is graded. One 360-second deadline covers all attempts on that project. Each prompt includes the original task, the last answer and development feedback. After a public pass it includes only a generic review instruction. This policy reveals that another attempt is needed, never the hidden case or diagnostic. Stop at the first strict pass or the deadline. The controller omits `max_tokens` entirely. Provider defaults, context capacity and transport limits can still restrict output. A failed infrastructure request stops the run. There is no automatic transport retry.
- **Clocks** use monotonic elapsed time within a session. Checkpointing, grading and prompt construction consume the second-round window. No late reply can score. A reply received before expiry can finish grading afterwards. The original start time survives a restart, so downtime consumes any remaining repair window. The server may continue processing after the client disconnects. Check it is idle before resuming.
- **Reporting** separates round 1 solves, recoveries divided by eligible failures and final cumulative solves. Skipped round 2 times are null. `trials.csv` has per-round model request seconds and elapsed seconds including grading. `scores.json` also provides aggregate request, active session and first-start-to-final-finish seconds, including interruptions in the latter. Lost work after a hard crash may be absent from active time. Sampling gaps and unsupported counters remain unknown. Energy is estimated from sampled GPU power. A timed miss measures inability to finish in the available time on that machine.
- **Seeds** derive from project, stage and attempt number. Each later retry uses its own one-based repair index. Requested seeds do not prove provider compliance. No seed fallback is attempted. With one trial per project the comparison's paired bootstrap describes sensitivity to the projects sampled. It cannot establish repeatability across generations.

Historical `run` profiles retain their original budgets, repetition policies and results. The new `benchmark` writes to `runs/v5/challenge-4`. Never pool scores across protocols or replace the original historical artifacts.
