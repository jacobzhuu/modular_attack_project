# HIA Adapters

## Purpose
- This directory holds the minimum useful subset extracted from HIA for reuse in this project.
- The scope is intentionally small: bridge/community scoring, temporal importance scoring, and payload injection scaffolding.
- The extraction follows the repository notes in `docs/hia_notes/` and avoids copying full HIA attack executors.

## Files

| File | Extracted from | Serves module | Reuse level | Notes |
| --- | --- | --- | --- | --- |
| [bridge_helpers.py](/home/zhuzy/projects/hia/attack_modules/hia_adapters/bridge_helpers.py) | `hia/attacker_higa.py` | `a) bridge-structure modeling` | `包一层复用` | Keeps community detection, high-attraction selection, and bridge-node selection. Removes HIA-specific DataFrame/CSR graph coupling. |
| [temporal_importance.py](/home/zhuzy/projects/hia/attack_modules/hia_adapters/temporal_importance.py) | `hia/temporal_metrics.py` | `b) timing / budget allocation` | `直接复用` | Keeps the clean temporal scoring logic with a more generic interface and fewer dependencies. |
| [injection_utils.py](/home/zhuzy/projects/hia/attack_modules/hia_adapters/injection_utils.py) | `hia/attacker_higa.py` | `c) payload generation / injection` | `仅保留思想，需重写` | Keeps timestamp sampling and record-merge skeleton only. Graph write-back is delegated to caller hooks because HIA's original implementation is too format-specific. |

## Reuse boundary

`直接复用`
- `temporal_importance.py` can be used as-is for time-windowed importance scoring.

`包一层复用`
- `bridge_helpers.py` should sit behind a project-specific adapter that defines graph input shape and how community/bridge scores are consumed.

`仅保留思想，需重写`
- `injection_utils.py` is intentionally incomplete at the graph-storage layer.
- HIA's original `add_perturbations` logic assumes HIA-only fields such as `ext_full_indices`, `ext_full_ts`, `ext_full_eid`, and dataframe columns like `Unnamed: 0` / `ext_roll`.
- Any project with its own graph store, edge ids, or payload layout should rewrite the graph update path instead of trying to preserve HIA's storage assumptions.

## Why this subset
- It matches the extraction notes in [HIA_EXTRACTION_MANIFEST.md](/home/zhuzy/projects/hia/docs/hia_notes/HIA_EXTRACTION_MANIFEST.md).
- It follows the migration strategy in [HIA_ADAPTATION_PLAN.md](/home/zhuzy/projects/hia/docs/hia_notes/HIA_ADAPTATION_PLAN.md).
- It avoids importing the full HIA training stack, surrogate model stack, and sampler/runtime dependencies into the main project.
