# Production-Grade Main Path Manifest

Generated: 2026-03-16

## Target Production-Grade Main Path

```
clean logs / clean production graph assets
  -> bridge-structure modeling (run_bridge_structure_modeling)
  -> timing / budget allocation (run_timing_budget_allocation)
  -> scorer-backed alignment (compute_scorer_backed_alignment_scores)
  -> DDSP objective / sequence / rerank / writer
  -> incremental graph asset update (build_incremental_graph_asset_update)
  -> direct victim inference (rank_candidates_with_glocim_victim, direct mode)
  -> realized budget / footprint / ranking metrics report
```

## Current Module Readiness

| Step | Module | Ready? | Fallback Active? | Details |
|------|--------|--------|-------------------|---------|
| Clean graph assets | `production_graph_builder.py` | YES | No | Wraps minimal builder + adds neighbor_dict, trimmed_neighbors_dict |
| Bridge modeling | `wrappers/bridge_wrapper.py` | YES | No | Same module used by headline |
| Timing allocation | `wrappers/timing_wrapper.py` | YES | No | Same module used by headline |
| Scorer-backed alignment | `scorer_backed_alignment_wrapper.py` | YES (code) | YES — headline still uses heuristic | Real graph-signal estimator exists, not placeholder |
| DDSP objective/sequence/rerank/writer | `wrappers/ddsp_*.py` | YES | No | Same modules used by headline |
| Incremental graph update | `incremental_graph_update_wrapper.py` | YES | No | Builds clean+attacked assets, computes edge_delta |
| Direct victim inference | `glocim_victim_wrapper.py` | BLOCKED | YES — falls back to proxy_graph_overlap | Requires external GLoCIM checkpoint not in repo |
| Topology budget report | `topology_budget_wrapper.py` | YES | No | 4D budget coverage |
| Production pipeline orchestration | `production_attack_pipeline.py` | YES (code) | YES — victim eval falls back to proxy | All steps wired, but victim step is proxy |

## What Is Production-Ready Now

1. **Production graph assets**: `build_production_graph_assets()` produces `neighbor_dict`,
   `trimmed_neighbors_dict`, `news_outputs_lookup`, `history_to_subgraph` — all required by
   GLoCIM direct runtime when it becomes available.

2. **Scorer-backed alignment**: `compute_scorer_backed_alignment_scores()` computes 4 real
   graph-derived signals (logit lift, embedding proximity, local influence, context prior).
   Score source is `scorer_backed_graph_estimator_v1`. This is not a placeholder.

3. **Incremental graph update**: `build_incremental_graph_asset_update()` produces
   `clean_graph_assets`, `attacked_graph_assets`, `incremental_update_manifest` with
   edge delta and history delta.

4. **Topology budget**: 4D budget coverage (interaction/session/edge/window) is confirmed passing.

5. **Production pipeline**: `run_production_attack_pipeline()` wires all steps in order,
   uses scorer_backed alignment mode, and consumes production graph assets.

## What Is Blocked

1. **Direct victim runtime**: `_attempt_direct_mode()` in `glocim_victim_wrapper.py` requires
   `runtime_manifest.ready_for_direct_victim_inference == true` and a valid checkpoint file.
   The upstream GLoCIM checkpoint is not present in this repo. Without it, every call falls
   back to `proxy_graph_overlap` scoring.

2. **Headline migration**: All baseline methods in the main comparison still use:
   - `minimal_attack_pipeline.py` (not production pipeline)
   - `graph_builder_wrapper.py` (minimal proxy, not production assets)
   - `alignment_scorer_wrapper.py` in heuristic mode (not scorer_backed)
   - `victim_baseline_wrapper.py` co-visitation victim (not GLoCIM direct runtime)

## Direct Runtime vs Proxy — Current Truth

The production pipeline at `production_attack_pipeline.py:192` calls:
```python
from adapters.glocim.wrappers.glocim_proxy_victim_wrapper import evaluate_glocim_victim_baseline
```

This function (`glocim_proxy_victim_wrapper.py:154`) calls `rank_candidates_with_glocim_victim()`
which attempts direct mode first, then falls back to proxy. Without the checkpoint, it
**always** executes `proxy_graph_overlap` mode and returns `execution_mode="proxy_graph_overlap"`.

The previous claim gate misinterpreted this as `direct_runtime_used=true` because the
production pipeline's `scoring_mode="auto"` parameter was treated as evidence of direct
runtime, when in fact the actual execution fell back to proxy.

## Graph Asset Source-of-Truth

| Context | Source | File |
|---------|--------|------|
| Headline evidence (all baselines) | Minimal proxy co_visit_item_item | `wrappers/graph_builder_wrapper.py` |
| Production pipeline smoke | Production graph assets | `wrappers/production_graph_builder.py` |
| GLoCIM proxy victim | Derived from graph_inputs or production assets | `glocim_proxy_victim_wrapper.py:_build_graph_views` |
| GLoCIM direct victim | Production assets (when available) | `glocim_victim_wrapper.py` |

The production graph builder wraps the same `build_graph_inputs()` call, so the underlying
co-visit graph edges are identical. The production builder adds the asset layer
(neighbor_dict, trimmed_neighbors_dict) on top.
