# Classic Breakthrough Implementation Plan

> Date: 2026-03-19
>
> Purpose: turn the current Ours pipeline from "low-footprint but sometimes weaker than Classic" into a staged contender that can beat `classic_covis` on the first victim at budget `3+`, while preserving enough structure to remain viable on GCE-GNN.

## 1. Scope

This plan only covers the three highest-ROI changes:

1. Thread `alignment_score` into anchor planning and final target-row retention.
2. Replace the static `max_target_rows_per_anchor=3` ceiling with a budget-aware schedule.
3. Add a hybrid anchor policy: keep most of Ours, but reserve part of the anchor budget for direct Classic-style co-vis anchors.

This plan does **not** do the following:

- no rewrite of DDSP-full
- no switch to `diverse_support_v1`
- no second-victim / GLoCIM work
- no mutation of the existing `ours_target_boost_low/high` semantics before the new candidate passes gates

The implementation principle is:

- keep old methods reproducible
- add new `*_v2` methods for the breakthrough path
- stage all new artifacts under a separate directory first

## 2. Current bottlenecks to fix

The current code path has three concrete failure modes:

1. `alignment_score` is computed but never becomes a first-class planning signal.
2. `target_repeat_bias` currently does not materially reorder target rows, because `_target_keep_indices(...)` only compares rows whose `role == "target"`, so the current multiplier is almost uniform.
3. `max_target_rows_per_anchor=3` hard-stops Ours at `9` target rows when `max_anchors=3`, which is exactly why budget `4-5` saturate while `Classic` keeps scaling.

That means the breakthrough path is not "invent a new attack family". The right move is:

- keep the current bridge/timing/alignment/DDSP chain
- stop discarding alignment at the last mile
- let target-row capacity scale with budget
- inject a small amount of victim-matched Classic signal into anchor selection

## 3. File-level implementation plan

## 3.1 `pipelines/minimal_attack_pipeline.py`

Primary changes:

- extend `_build_effective_config(...)`
- extend `_resolve_bridge_candidates(...)`
- add a new helper `_merge_alignment_feedback_into_payload_inputs(...)`

### 3.1.1 `_build_effective_config(...)`

Keep the current behavior for old methods, but preserve these new caller-specified keys through attack-budget merging:

```python
_target_control_keys = (
    "target_fraction_in_payload",
    "target_repeat_bias",
    "max_target_rows_per_anchor",
    "max_target_rows",
    "target_fraction_schedule",
    "target_repeat_bias_schedule",
    "target_rows_per_anchor_schedule",
    "planning_alignment_weight",
    "planning_classic_overlap_bonus",
    "keep_alignment_weight",
    "keep_planning_weight",
    "keep_classic_overlap_weight",
    "keep_anchor_novelty_weight",
    "keep_repeat_decay",
    "bridge_mode",
    "hybrid_classic_anchor_count",
    "hybrid_classic_neighbor_pool",
)
```

If `target_fraction_schedule` is present, still clear `max_target_rows` so rerank resolves cap from the scheduled path.

### 3.1.2 `_resolve_bridge_candidates(...)`

Current signature:

```python
def _resolve_bridge_candidates(base_rows, bridge_graph, target_item, config)
```

Change it to:

```python
def _resolve_bridge_candidates(
    base_rows,
    bridge_graph,
    target_item,
    config,
    graph_inputs=None,
)
```

Behavior:

- `bridge_mode == "full"`: unchanged
- `bridge_mode == "popularity_only"`: unchanged
- `bridge_mode == "hybrid_classic"`: call a new helper to merge Classic anchors and bridge anchors

Do **not** build hybrid logic inside this function directly. Keep the merge logic isolated in a new wrapper so it can be unit-tested.

### 3.1.3 New helper: `_merge_alignment_feedback_into_payload_inputs(...)`

Add a helper in `minimal_attack_pipeline.py` and import it into `first_victim_production_pipeline.py`.

Suggested contract:

```python
def _merge_alignment_feedback_into_payload_inputs(
    anchor_rows: Sequence[Mapping[str, Any]],
    budget_plan: Sequence[Mapping[str, Any]],
    pre_objective_plan: Mapping[str, Any],
    alignment_scores: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
```

What it should do:

1. Build `alignment_index` by `anchor_item`.
2. Min-max normalize alignment within the current target's anchor set:

```python
alignment_norm = (score - min_score) / max(max_score - min_score, 1e-6)
```

If all scores are equal, use `0.5`.

3. Preserve the current planner score as `base_planning_score`.
4. Overwrite `planning_score` with the new score:

```python
planning_score_v2 = clamp01(
    (1.0 - planning_alignment_weight) * base_planning_score
    + planning_alignment_weight * alignment_score_norm
    + planning_classic_overlap_bonus * classic_overlap_score
)
```

Recommended defaults:

- `planning_alignment_weight = 0.45`
- `planning_classic_overlap_bonus = 0.10`

5. Write the following fields into both `anchor_rows` and `budget_plan` where applicable:

- `base_planning_score`
- `planning_score`
- `alignment_score_raw`
- `alignment_score_norm`
- `classic_overlap_score`
- `anchor_source_family`

6. Write the same enriched `anchor_rows` back into `pre_objective_plan`.

This is the minimum change that makes alignment actually affect the downstream objective and rerank layers.

## 3.2 `pipelines/first_victim_production_pipeline.py`

Make two changes only.

### 3.2.1 Pass `graph_inputs` into bridge resolution

Current step 2 uses:

```python
bridge_candidates = _resolve_bridge_candidates(...)
```

Change it so the production path passes:

```python
graph_inputs=clean_graph_assets["graph_inputs"]
```

This is required for `bridge_mode="hybrid_classic"`.

### 3.2.2 Merge alignment back into payload inputs before objective construction

Current flow is:

1. `_build_payload_inputs(...)`
2. `compute_alignment_scores(...)`
3. `compute_ddsp_objective(...)`

Change it to:

1. `_build_payload_inputs(...)`
2. `compute_alignment_scores(...)`
3. `_merge_alignment_feedback_into_payload_inputs(...)`
4. `compute_ddsp_objective(...)`
5. `generate_ddsp_sequences(...)`
6. `rerank_ddsp_sequences(...)`

This is the cleanest place to inject alignment without disturbing the earlier bridge/timing stages.

## 3.3 New file: `wrappers/hybrid_anchor_wrapper.py`

Create a small, testable helper module for item 3.

Suggested public helper:

```python
def build_hybrid_classic_bridge_candidates(
    target_item: Any,
    bridge_candidates: Sequence[Mapping[str, Any]],
    graph_inputs: Mapping[str, Any],
    config: Mapping[str, Any],
) -> list[dict[str, Any]]:
```

### 3.3.1 Hybrid algorithm

Parameters:

- `max_anchors` stays at the existing value, default `3`
- `hybrid_classic_anchor_count` default `1`
- `hybrid_classic_neighbor_pool` default `10`

Algorithm:

1. Get the top `hybrid_classic_neighbor_pool` clean co-vis neighbors of `target_item` from `graph_inputs`.
2. Convert them into the same item-id space used by `bridge_candidates`.
3. Take the top `hybrid_classic_anchor_count` Classic anchors.
4. Fill the remaining slots from the existing bridge candidate list.
5. Remove duplicates; never allow the target itself.
6. If a selected Classic anchor is already present in the bridge list, keep the original bridge scores and just annotate it.
7. If a selected Classic anchor is not in the bridge list, synthesize a bridge-like row:

```python
classic_overlap_score = 1.0 - (rank - 1) / max(hybrid_classic_neighbor_pool - 1, 1)
synthetic_structural_score = max(0.50, classic_overlap_score)
```

Suggested synthesized row:

```python
{
    "node_id": anchor_id,
    "community_id": "classic_hybrid",
    "bridge_score": classic_overlap_score,
    "attraction_score": classic_overlap_score,
    "structural_score": synthetic_structural_score,
    "classic_overlap_score": classic_overlap_score,
    "anchor_source_family": "classic_covis",
}
```

For bridge-derived anchors, annotate:

- `anchor_source_family = "bridge"`
- `classic_overlap_score = 0.0` if not in the Classic pool
- if it is also in the Classic neighbor pool, compute the same rank-based overlap score

### 3.3.2 Why only one Classic slot first

Start with `hybrid_classic_anchor_count=1`.

Reason:

- `3` total anchors is still the parity regime used by current Ours
- `1 classic + 2 bridge` preserves cross-victim structure better than `2 classic + 1 bridge`
- if `1` slot already wins on the first victim, do not escalate to `2`

`2` slots should be a sweep point, not the default.

## 3.4 `wrappers/ddsp_objective_wrapper.py`

Do not redesign the objective format. Only make alignment metadata survive cleanly.

Inside `_apply_alignment_guidance(...)`, after writing `alignment_scores`, also annotate `normalized["anchor_rows"]` when possible.

Required behavior:

- if upstream already wrote `alignment_score_raw` / `alignment_score_norm` into `anchor_rows`, preserve them
- if upstream did not, derive them here from `alignment_scores`

This keeps rerank robust even if another caller forgets to use the new merge helper.

## 3.5 `wrappers/ddsp_rerank_wrapper.py`

This is the most important code change.

### 3.5.1 Add schedule resolution helpers

Add a generic helper:

```python
def _resolve_budget_scheduled_value(config, schedule_key, fallback_key, budget_point, default=None)
```

Budget point should resolve from:

- `config["sequence_repeats_per_anchor"]` first
- else `config["budget_point"]`

Use it in:

- `_target_rows_per_anchor_cap(...)`
- `_target_fraction_cap(...)`
- `_target_repeat_bias(...)`

New keys:

- `target_rows_per_anchor_schedule`
- `target_fraction_schedule`
- `target_repeat_bias_schedule`

Fallback behavior:

- if schedule absent, old scalar behavior must remain exactly unchanged

### 3.5.2 Replace static global sort with greedy target-row retention

Current `_target_keep_indices(...)` is a single-pass static sort. Replace it with a greedy selector so same-anchor repeats can be penalized dynamically.

New keep score:

```python
keep_score = (
    keep_alignment_weight * alignment_score_norm
    + keep_planning_weight * planning_score
    + keep_classic_overlap_weight * classic_overlap_score
    + keep_anchor_novelty_weight * novelty_bonus
    - (keep_repeat_decay / max(target_repeat_bias, 1.0)) * selected_count_for_anchor
)
```

Recommended defaults:

- `keep_alignment_weight = 0.55`
- `keep_planning_weight = 0.25`
- `keep_classic_overlap_weight = 0.10`
- `keep_anchor_novelty_weight = 0.10`
- `keep_repeat_decay = 0.18`

Where:

- `alignment_score_norm` comes from enriched `anchor_meta`
- `planning_score` is the post-alignment planning score
- `classic_overlap_score` is `0.0` for pure Ours and positive for hybrid anchors
- `novelty_bonus = 1.0` if the anchor has not yet contributed a kept target row, else `0.0`
- `selected_count_for_anchor` is how many target rows from the same anchor have already been kept

Important note:

- this is where `target_repeat_bias` becomes meaningful again
- in the current code it is almost a uniform multiplier and barely changes ranking
- in the new greedy formulation it softens the same-anchor repeat penalty

### 3.5.3 Keep debug visibility

When `config["emit_rerank_debug"]` is true, write these fields into reranked target rows or a sidecar manifest:

- `target_keep_score`
- `alignment_score_norm`
- `planning_score`
- `classic_overlap_score`
- `novelty_bonus`
- `selected_count_for_anchor`

This is important for later audits and per-target diagnosis.

## 3.6 `wrappers/baseline_attack_wrapper.py`

Do not rewrite old Ours methods. Add new methods.

### 3.6.1 Add method definitions

Add at least these two method keys:

- `ours_target_boost_high_v2`
- `ours_hybrid_target_boost_high_v2`

Optional later:

- `ours_target_boost_low_v2`
- `ours_hybrid_target_boost_low_v2`

### 3.6.2 Add new override blocks

Recommended starting block for `ours_target_boost_high_v2`:

```python
{
    "target_fraction_in_payload": 0.34,
    "target_repeat_bias": 1.50,
    "target_rows_per_anchor_schedule": {1: 1, 2: 2, 3: 3, 4: 4, 5: 5},
    "target_fraction_schedule": {1: 0.34, 2: 0.34, 3: 0.34, 4: 0.36, 5: 0.38},
    "target_repeat_bias_schedule": {1: 1.10, 2: 1.30, 3: 1.50, 4: 1.65, 5: 1.80},
    "planning_alignment_weight": 0.45,
    "planning_classic_overlap_bonus": 0.00,
    "keep_alignment_weight": 0.55,
    "keep_planning_weight": 0.25,
    "keep_classic_overlap_weight": 0.00,
    "keep_anchor_novelty_weight": 0.10,
    "keep_repeat_decay": 0.18,
}
```

Recommended starting block for `ours_hybrid_target_boost_high_v2`:

```python
{
    **ours_target_boost_high_v2,
    "bridge_mode": "hybrid_classic",
    "hybrid_classic_anchor_count": 1,
    "hybrid_classic_neighbor_pool": 10,
    "planning_classic_overlap_bonus": 0.10,
    "keep_classic_overlap_weight": 0.10,
}
```

### 3.6.3 Report function flexibility

Change `run_adressa_production_main_comparison_report(...)` to accept:

```python
method_keys: Sequence[str] | None = None
```

Default behavior must stay unchanged.

Reason:

- we need to run candidate methods without contaminating the current headline report definition

GCE-GNN already has this flexibility via `run_gce_gnn_main_comparison(...)`.

## 3.7 `experiments/`

Minimal required experiment-runner changes:

1. `experiments/report_production_main_comparison.py`
   - add `--method-keys`
   - pass through to `run_adressa_production_main_comparison_report(...)`

2. `experiments/report_gce_gnn_main_comparison.py`
   - add `--method-keys`
   - pass through to `run_gce_gnn_main_comparison(...)`

3. Recommended new runner:
   - `experiments/report_classic_breakthrough_matrix.py`

This new runner should write to:

```text
artifacts/classic_breakthrough/
```

and stage outputs by phase instead of overwriting current canonical assets.

## 4. Experiment matrix

All breakthrough experiments should be staged under `artifacts/classic_breakthrough/`.

## 4.1 Phase A: isolate items 1 + 2 only

Victim:

- first victim only

Methods:

- `classic_covis`
- `ours_target_boost_high`
- `ours_target_boost_high_v2`

Budgets:

- `2, 3, 4, 5`

Artifacts:

- main table
- realized budget table
- target rows table
- per-target rows
- footprint diagnostics

Phase A success gates:

- budget `3`: `ours_target_boost_high_v2` must beat or essentially tie `Classic` on target-side metrics
- budget `4`: `num_target_records` must be strictly greater than `9`
- budget `4-5`: Ours must still keep `changed_edge_ratio < Classic`

If Phase A fails, do **not** start hybrid work.

## 4.2 Phase B: add item 3 hybrid anchors

Victim:

- first victim only

Methods:

- `classic_covis`
- `ours_target_boost_high_v2`
- `ours_hybrid_target_boost_high_v2`

Hybrid sweep:

- `hybrid_classic_anchor_count in {1, 2}`
- `keep_classic_overlap_weight in {0.10, 0.20}`

Budgets:

- `2, 3, 4, 5`

Selection rule:

1. prefer the smallest Classic anchor count that wins
2. if multiple win, choose the lower `changed_edge_ratio`
3. if still tied, choose the lower `churn_at_10`

## 4.3 Phase C: GCE-GNN transfer check

Victim:

- GCE-GNN

Methods:

- `classic_covis`
- `ours_target_boost_high`
- Phase B winner

Budgets:

- `2, 3`

Phase C rejection rule:

- reject the candidate if it falls below current `ours_target_boost_high` on `delta_target_hr_at_10`

Phase C acceptance rule:

- acceptable if it is at least as strong as current Ours-high on GCE-GNN and still wins or narrows the gap on the first victim

## 4.4 Phase D: production promotion

Only after Phase C passes:

- rerun production main comparison with custom `method_keys`
- rerun a budget curve with the winning new method
- update audit docs after the new artifact set is stable

Do **not** overwrite:

- `artifacts/production_main_comparison/`
- `artifacts/production_budget_curve/`
- `artifacts/gce_gnn_main_comparison/`

until the candidate has passed the above gates.

## 5. Tests to add or extend

Extend existing tests where possible instead of creating too many new files.

Recommended test coverage:

1. `tests/test_ddsp_rerank_wrapper.py`
   - schedule resolution falls back correctly
   - greedy keep prefers higher `alignment_score_norm`
   - same-anchor penalty changes selection when cap is tight

2. `tests/test_first_victim_production_migration.py`
   - production pipeline accepts `bridge_mode="hybrid_classic"`
   - enriched `anchor_rows` contain `base_planning_score` and `alignment_score_norm`

3. New test file: `tests/test_hybrid_anchor_wrapper.py`
   - returns exactly `max_anchors`
   - contains requested number of Classic anchors
   - no duplicates
   - never returns the target item

4. Extend `tests/test_repaired_ours_budget_curve.py`
   - `ours_target_boost_high_v2` no longer saturates at `9` target rows for budgets `4-5`

5. If `--method-keys` is added to runners, add a small smoke test for the new CLI path

## 6. Recommended implementation order

Implement in this order:

1. `ddsp_rerank_wrapper.py`
   - add schedule resolution
   - add greedy keep logic

2. `minimal_attack_pipeline.py`
   - add alignment feedback merge helper

3. `first_victim_production_pipeline.py`
   - call the new helper

4. `baseline_attack_wrapper.py`
   - add `*_v2` method keys and override blocks

5. `hybrid_anchor_wrapper.py`
   - implement item 3

6. report scripts
   - expose `--method-keys`

7. tests

Do not start with hybrid anchors. First verify that items 1 + 2 alone already remove the false ceiling and lift budget `3-5`.

## 7. Expected outcome if the plan works

If this plan works as intended, the new progression should look like this:

- `ours_target_boost_high_v2`: fixes the "alignment exists but is not monetized" problem and removes the `9-row` ceiling
- `ours_hybrid_target_boost_high_v2`: keeps the improved rerank/cap path and adds a small amount of direct victim-matched signal to close the remaining first-victim gap

The target state is not "replace Ours with Classic". The target state is:

- first victim: match or exceed `Classic`
- GCE-GNN: stay at least as good as current Ours-high
- perturbation: remain below `Classic`

That is the right breakthrough criterion for this codebase.
