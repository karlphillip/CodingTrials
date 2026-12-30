# Technical guides

Start with the [official benchmark](../README.md) and [two-round operator guide](TWO-ROUND.md). Use these narrower guides for individual packs or when verifying historical evidence. Pack-specific examples have their own scope and request counts.

- [Results, comparison and offline exports](DASHBOARD.md)
- [Agent prompts for the default pack](V4-PROMPTS.md) and [controller reference](V4.md)
- [Challenge collections](CHALLENGE.md), [four-domain expansion](CHALLENGE-2.md) and [additional projects, device samples and budget studies](PREVIEW-5.md)
- [Earlier project suite](V3.md), [project descriptions](V3-PROJECTS.md) and [agent workflow](V3-STRATA.md)
- [Frozen protocols and development checks](PROTOCOL.md) and [historical setup](STRATA.md)

## Compatibility

Use `controller.cmd`, `controller.sh` or `python3 -B -m controller` in place of `ct4.cmd`, `ct4.sh` or `python3 -B -m ct4`. Existing arguments and output paths stay the same. The older `codingtrials v3` commands still work through `controller/core/`. Keep historical runs and receipts in place.

This source reorganization preserves the preceding domain catalog release's protocol and worker receipts. The exact source fingerprints are listed in [the compatibility table](../tools/releases.py).

The domain catalog release introduces a new controller identity. It reads completed archives from earlier previews, including sealed dashboard data. Continue an interrupted historical run in its original checkout. For a matched comparison, run every participant on the same protocol and scope. Use fresh labels and preserve prior receipts when running setup after an update.
