# Project catalog and repository map

Each runnable project has exactly one entry in its domain's `catalog.json`. The stable ID is case-sensitive. For example, `cp41` and `CP-041` describe different projects. Difficulty is an authored level, independent of any model's score.

| Field | Meaning |
| --- | --- |
| `id`, `title`, `language` | Stable identity, display name and implementation language (`py` or `cpp`) |
| `goal`, `expected_result` | Public task objective and observable success criteria |
| `difficulty` | One of the four filter values listed in the [README](../README.md#choose-projects) |
| `framework_versions` | Major framework versions that include the task |
| `profiles` | Runnable collections containing the project, including `complete` for historical tasks and `challenge-4` for official tasks |
| `smoke_profiles` | Default smoke membership. A difficulty-filtered smoke takes the first matching project per domain. |

The 16 records each in `challenge-9-pilot` and `challenge-9-pilot-r2`, the eight records each in `challenge-5-pilot` and `challenge-8-pilot` and the 32 records each in `challenge-5`, `challenge-6`, `challenge-7` and `challenge-8` carry a version 1 `contract` with `family`, `task_type`, `skills`, `runtime`, `data_format` and `grader`. The two-round manifest binds these fields. The trusted builders select the worker language and grading tolerance. A changed or unsupported contract fails validation. Historical records retain the original schema. The Challenge 5 pilot includes one Expert and one Challenge project per domain. The full Challenge 5 collection includes two Expert and six Challenge projects per domain. Eight of these projects also belong to the unranked `challenge-5-calibration` subset.

[Challenge 9 pilot revision 2.1](../docs/TWO-ROUND.md#challenge-9-pilot-revision-21) shares IDs 095–098 with `challenge-9-pilot-r2`. Only the statements for CG-097 and CV-097 differ between the two profiles. The [builder](../controller/revision.py) loads [offline algorithms](python/offline.py), [concurrent services](cpp/contention.py), [image processing](vision/perception.py) and [rendering](graphics/spatial.py). The [supplemental contention probes](cpp/race_checks.py) preserve original scoring. Smoke runs select 095 in each domain.

[Challenge 9 pilot](../docs/TWO-ROUND.md#challenge-9-pilot) adds four projects per domain (091–094). The [builder](../controller/stress.py) combines [deterministic inputs](scale.py) with [dynamic algorithms](python/dynamic.py), [concurrent progress](cpp/progress.py), [motion inference](vision/motion.py) and [visibility](graphics/visibility.py). Every project has three editable files. Smoke selects 091. All four C++ service tasks support ThreadSanitizer replay.

[Challenge 8](../docs/TWO-ROUND.md#challenge-8) adds projects 083–090 in each domain. Its [builder](../controller/composition.py) combines [planning](python/planning.py), [coordination](cpp/coordination.py), [lifetime management](cpp/lifetimes.py), [video sequences](vision/sequences.py) and [optics](graphics/optics.py). Each domain has eight independent tasks and a corresponding answer module. The smoke subset uses 083. All eight C++ service tasks support ThreadSanitizer replay.

[Challenge 8 pilot](../docs/TWO-ROUND.md#challenge-8-pilot) adds projects 081 and 082 in each domain, all at Challenge difficulty. The [builder](../controller/interactions.py) loads [recovery](python/recovery.py), [isolation](cpp/isolation.py), [reacquisition](vision/reacquire.py) and [compositing](graphics/compositor.py) with their adjacent answer modules. Project 081 in each domain belongs to the smoke subset.

[Challenge 7](../docs/TWO-ROUND.md#challenge-7) adds projects 071–078 per domain. The [event streams](python/eventlog.py), [concurrent services](cpp/services.py), [camera sequences](vision/camera.py) and [renderer](graphics/renderer.py) each define eight workloads. Adjacent answer modules hold expected integer checks. The [builder](../controller/systems.py) assembles the locked and editable files, inputs and controls. The smoke subset uses 071 in each domain.

[Challenge 6](../docs/TWO-ROUND.md#challenge-6) uses independent project IDs 061–068 and the Challenge difficulty. The four domain modules define separate stage contracts and their project combinations. Shared planning algorithms live in `python/coding.py` and `cpp/coding.py`. Each project has one independently generated input corpus and a read-only driver. The controller builds reference and alternate solutions plus one faulty variant for each pipeline stage. Eight repair starters contain older algorithms and incomplete policy handling.

The [Challenge 5 operator guide](../docs/TWO-ROUND.md#challenge-5) describes the profiles and threading diagnostics. Each project has 4 development and 24 withheld cases. The three faulty controls must pass development and fail distinct sets of withheld cases in every applicable build. The starter must fail in all three partitions and retain at least one withheld success.

Each domain's `supplemental.py` holds four pairs of Challenge 4 audit cases, their host-side answers, oracle functions and input transformations. They are excluded from scored case lists. See the [operator guide](../docs/TWO-ROUND.md#supplemental-challenge-4-audit).

The JSON describes public behavior. The adjacent Python modules construct the model-facing source tree, executable cases, oracles and controls. The loader validates IDs and metadata against bundled implementations. It never imports paths or executes code from JSON. The complete profile preserves catalog order, checks shared definitions and requires agreeing control receipts on a single worker image.

## Where changes belong

| Path | Responsibility |
| --- | --- |
| [python](python/), [cpp](cpp/), [vision](vision/), [graphics](graphics/) | One catalog per domain. Each `core.py` contains sixteen projects. The matching `boundaries.py` holds their regression and stress inputs. Other modules contain additional engineering challenges. |
| [controller](../controller/) | Current CLI, scheduling, protocol validation, dashboard exports, controls and live viewer |
| [controller/core](../controller/core/) | Shared project builders, grading, evidence verification and the historical command line |
| [controller/tests](../controller/tests/) | Framework regression tests, offline fixtures and platform launcher checks |
| [engineering](../engineering/), [bench](../bench/), [projects](../projects/) | Frozen evaluators, legacy tasks and shared consumer templates |
| [labworker](../labworker/), [worker](../worker/) | Linux worker images and sandbox launchers |
| [tools](../tools/), [supplements](../supplements/) | Release checks, controller utilities and supplemental audits |

## Adding a project

1. Place the implementation and controls in the appropriate domain. Give it a unique ID and add one catalog record. Keep the goal and expected result free of solution code and hidden vectors.
2. Register its trusted builder in the intended pack. Keep previous protocol memberships and orders reproducible. Add new pack dependencies to `controller.scope.COMPONENTS` when necessary.
3. Add positive and negative checks in `controller/tests/`. Verify listing, difficulty filters, schedule order, counts, smoke membership and worker controls. Update the count table and agent prompt if membership changes.
4. Follow [the release checks](../docs/PROTOCOL.md#changing-the-framework). Never reuse an old evaluator identity for changed tasks. The frozen compatibility mapping is limited to reviewed, equivalent source bundles.
