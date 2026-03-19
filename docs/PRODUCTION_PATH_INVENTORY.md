# Production-Grade Path Inventory

Generated: 2026-03-16

## 1. Baseline Method Status

| Method | Graph Source | Victim | Alignment | Pipeline | Migrated? |
|--------|-------------|--------|-----------|----------|-----------|
| Clean | minimal proxy (co_visit_item_item) | co-vis academic baseline | N/A | minimal | NO |
| Classic-covis | minimal proxy | co-vis academic baseline | N/A (co-vis neighbors) | minimal | NO |
| HIA | minimal proxy | co-vis academic baseline | N/A (community detection) | minimal | NO |
| Ours-target-boost-low (repaired default) | minimal proxy | co-vis academic baseline | heuristic | minimal | NO |
| Ours-target-boost-high | minimal proxy | co-vis academic baseline | heuristic | minimal | NO |
| DDSP-lite | minimal proxy | co-vis academic baseline | N/A (popularity anchors) | minimal | NO |
| DDSP-full-beam | minimal proxy | co-vis academic baseline | N/A (surrogate scorer) | minimal | NO |
| DDSP-full-greedy | minimal proxy | co-vis academic baseline | N/A (surrogate scorer) | minimal | NO |

**Conclusion**: ALL baseline methods in the main comparison consume the minimal proxy graph
(`graph_builder_wrapper.py` tier=`minimal_proxy`) and the co-visitation academic victim
(`victim_baseline_wrapper.py`). None consume production graph assets or direct victim runtime.

## 2. Victim Status

| Victim | Path Type | Status | Used By Headline? |
|--------|-----------|--------|-------------------|
| Stronger academic co-visitation recommender | Built-in proxy | PRODUCTION for first-victim block | YES — all headline rows |
| GLoCIM proxy victim | proxy_graph_overlap | Supplementary only | NO (frozen as supplementary) |
| GLoCIM direct runtime | direct (if checkpoint available) | BLOCKED by external checkpoint | NO |

**Conclusion**:
- First victim (co-visitation) is the only headline victim; it is NOT direct GLoCIM runtime.
- GLoCIM proxy victim is correctly labeled supplementary; never used as headline.
- GLoCIM direct runtime code exists (`glocim_victim_wrapper.py:_attempt_direct_mode`)
  but depends on external checkpoint + `ready_for_direct_victim_inference=true` in runtime manifest.
  Without the upstream GLoCIM checkpoint, this always falls back to proxy.

## 3. Graph Source Status

| Source | File | Tier | Status |
|--------|------|------|--------|
| Minimal proxy graph | `wrappers/graph_builder_wrapper.py` | `minimal_proxy` | PRODUCTION for headline |
| Production graph assets | `wrappers/production_graph_builder.py` | `production_graph_assets` | EXISTS, used by production pipeline smoke only |
| Incremental graph update | `wrappers/incremental_graph_update_wrapper.py` | `production_graph_assets` | EXISTS, used by production pipeline smoke only |

**Source of truth for current headline evidence**: `graph_builder_wrapper.py` (minimal_proxy).
Production graph builder wraps the same `build_graph_inputs()` and adds `neighbor_dict`,
`trimmed_neighbors_dict`, `news_outputs_lookup`, `history_to_subgraph`.

## 4. Pipeline Status

| Pipeline | Graph Source | Victim | Alignment | Status |
|----------|-------------|--------|-----------|--------|
| `minimal_attack_pipeline.py` | minimal proxy | co-vis baseline | heuristic | PRODUCTION — all headline rows |
| `production_attack_pipeline.py` | production assets | GLoCIM (proxy fallback) | scorer_backed | EXISTS — smoke only, victim eval falls back to proxy |
| `iterative_attack_pipeline.py` | production assets | GLoCIM (proxy fallback) | scorer_backed | Phase-7 optional |

## 5. Scorer / Alignment Status

| Module | Mode | Status |
|--------|------|--------|
| `alignment_scorer_wrapper.py` | heuristic | PRODUCTION — used by all headline rows |
| `alignment_scorer_wrapper.py` | scorer_backed → dispatches to scorer_backed_alignment_wrapper | EXISTS — used by production pipeline smoke |
| `scorer_backed_alignment_wrapper.py` | scorer_backed_graph_estimator_v1 | Code EXISTS with real graph-signal estimator (logit lift, embedding proximity, local influence, context prior) |

**Conclusion**: `scorer_backed_alignment_wrapper.py` is NOT a placeholder — it computes real
graph-derived signals. However, it has never been used for headline evidence. The headline
methods still use heuristic mode.

## 6. Claim Gate Artifact Discrepancy

The file `artifacts/paper_tables/claim_gate_phase6_production_grade.json` currently reports
`"passed": true` for ALL 5 conditions. However, the inner evidence reveals:

| Condition | Gate Says | Headline Reality |
|-----------|-----------|------------------|
| direct_runtime_reproducible | passed=true | `official_runtime_ready=false`, mode=`approximation_smoke` |
| scorer_backed_replaced_placeholder | passed=true | `headline_alignment_ready_for_claim_gate=false` |
| production_graph_assets_source_of_truth | passed=true | `headline_graph_source_ready_for_claim_gate=false` |
| realized_budget_4d | passed=true | Genuinely passing |
| no_glocim_proxy_headline | passed=true | Genuinely passing (headline uses co-vis, not GLoCIM) |

**Root cause**: The gate was evaluated against the **production pipeline smoke output**
(which uses production assets + scorer_backed + auto-detected "direct" scoring mode) rather
than the **actual headline evidence** (which uses minimal pipeline + heuristic + co-vis victim).

This means 3 of 5 conditions are incorrectly marked as passed.

## 7. Main Blockers

1. **No baseline method uses production graph assets** — all use minimal proxy graph.
2. **No baseline method uses scorer_backed alignment** — all headline rows use heuristic.
3. **GLoCIM direct runtime is blocked** — depends on external checkpoint that does not exist
   in the current repo. The code path exists but `ready_for_direct_victim_inference` is always false
   without the upstream checkpoint.
4. **Claim gate JSON is misleading** — must be corrected to reflect headline evidence, not
   production pipeline smoke.
5. **Production pipeline victim eval imports from proxy wrapper** — `production_attack_pipeline.py:8`
   imports `evaluate_glocim_victim_baseline` from `glocim_proxy_victim_wrapper`, which falls back
   to proxy scoring when no checkpoint is available.
