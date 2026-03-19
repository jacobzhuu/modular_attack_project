# GCE-GNN Stronger-Victim Extension Protocol

> **Track designation:** `stronger_victim_extension` / `gce_gnn_extension_track`
>
> This is NOT the "second victim" — that designation is reserved for the GLoCIM blocked track.

## 1. Rationale

The primary victim model (`stronger_academic_co_visitation_recommender`) is a heuristic co-visitation recommender.  The GCE-GNN stronger-victim extension track strengthens the attack evaluation evidence by testing against a fundamentally different architecture:

| Property | First-Victim (co-visitation) | GCE-GNN Extension |
|----------|-----------------------------|--------------------|
| Architecture | Heuristic item-item similarity | Neural (GNN + attention) |
| Session handling | History-weighted | Full session graph |
| Training | No training (count-based) | Supervised (cross-entropy) |
| Item representation | Sparse co-occurrence | Dense learned embeddings |
| Global structure | None | Multi-hop GCN aggregation |

## 2. Attack Provenance — What Is and What Is Not Shared

**Shared with first-victim mainline (unchanged):**
- Attack pipelines: bridge modeling, timing allocation, alignment scoring, DDSP sequence generation, diversity reranking, payload writing
- Attack graph source: production-time-constrained global click graph (`production_graph_assets`)
- Target selection: `select_minimal_victim_target_set` on the first-victim clean graph
- Budget axis: `sequence_repeats_per_anchor`
- Interaction format: unified interaction schema

**NOT shared — GCE-GNN extension-specific:**
- Victim model: GCE-GNN (neural session-based) instead of co-visitation recommender
- Evaluation protocol: next-item prediction (Recall@20, MRR@20) instead of recommendation list quality
- Data ingestion: interactions are converted to GCE-GNN pickle format (session sequences with `process_seqs` expansion)
- Graph structure: GCE-GNN builds its own co-occurrence adjacency from session sequences (1-3 hop windows), separate from the production co-visitation graph

**Critical distinction:**
The attacks are generated on the **production co-visitation graph** (first-victim's world).  The injected interactions are then **replayed** into GCE-GNN's session-based pipeline.  This is a replay-based victim extension, not a direct-inference victim protocol.  The first-victim and GCE-GNN extension are **not interchangeable** victim protocols — they answer complementary questions about attack transferability.

## 3. Seed Contract

Two independent seed axes:

| Seed | Controls | Config key | Default |
|------|----------|-----------|---------|
| `attack_seed` | Payload generation, anchor selection, DDSP sequence sampling | `random_seeds` parameter | `(0, 1, 2, 3, 4)` |
| `victim_seed` | GCE-GNN initialisation, training mini-batch order, neighbor sampling | `gce_gnn_config["gce_gnn_seed"]` | `2020` |

**Invariant:** Both clean and attacked GCE-GNN training runs receive the **same** `victim_seed`.  Any metric delta is therefore attributable to the injected data alone, not to training randomness.

Both seeds are recorded in every result row and summary export.

## 4. Data Conversion Specification

### Input
Unified interaction records: `user_id`, `item_id`, `timestamp`, `source`, `role`, `session_id`.

### Steps (single dataset)
1. Group by `(user_id, session_id)` → chronological item sequences
2. Build item vocabulary: `{str_item_id → int_id}` (1-indexed, 0 = padding)
3. Filter sessions with < 2 items
4. Train/test split by timestamp (default: last 20% by session start time)
5. Expand to training pairs: `[i1,i2,i3,i4]` → `([i1]→i2, [i1,i2]→i3, [i1,i2,i3]→i4)`
6. Save pickles: `train.txt`, `test.txt`, `all_train_seq.txt`
7. Build graph adjacency: co-occurrence within sessions (1-3 hop windows)

### Frozen Test Split Protocol (2026-03-17)

When comparing clean vs attacked datasets, the test split **MUST** be frozen from clean data.  Injected (sybil) interactions are replayed into the training set only.  This prevents sybil sessions with late timestamps from leaking into the test set and inflating target-specific support counts.

`build_gce_gnn_dataset_pair()` enforces this:

1. **Shared vocabulary**: Built from the union of both interaction sets → frozen item vocab passed to both datasets.
2. **Split from clean only**: Group clean interactions into sessions; split into train/test by timestamp.
3. **Derive frozen test keys**: `frozen_test_keys = {f"{user_id}___{session_id}" for s in clean_test_sessions}`.
4. **Clean dataset**: Uses the clean train/test split directly (via `frozen_split` parameter).
5. **Attacked dataset**:
   - **Test** = frozen clean test sessions (the original clean versions, NOT attacked versions).
   - **Train** = all attacked sessions whose key is NOT in `frozen_test_keys` (clean train + injected sybil sessions).
6. **Consistency assertions** (all three must pass):
   - `clean.num_test_sessions == attacked.num_test_sessions`
   - `clean.num_test_pairs == attacked.num_test_pairs`
   - `clean.test_session_keys == attacked.test_session_keys`
7. **Byte-identical test files**: `test.txt` pickles are identical between clean and attacked.

**Why this matters:** Without frozen splits, sybil sessions (timestamped later than organic sessions) leak into the attacked test set.  This inflates `target_test_case_count` (e.g., clean=5 vs attacked=33) and makes delta metrics non-comparable.

### Vocabulary Consistency Contract
When comparing clean vs attacked, both datasets **must** use the same item vocabulary.  `build_gce_gnn_dataset_pair()` builds the vocabulary from the **union** of both interaction sets, then passes the frozen vocabulary to both dataset builds.  This prevents item drift — a target item always maps to the same integer ID in both clean and attacked datasets.

### Support Count Invariant
`evaluate_gce_gnn_clean_vs_attacked()` enforces that per-target `n_sessions` counts are identical between clean and attacked runs.  A mismatch raises `ValueError` — this is a hard gate, not a warning.  The support count is reported as `target_test_case_count` in every result row.

## 5. Evaluation Metrics

### Overall metrics (computed on all test sessions)
| GCE-GNN Native | Export Field |
|---------------|-------------|
| Recall@20 | `overall_recall_at_20` |
| MRR@20 | `overall_mrr_at_20` |

### Target-specific metrics (computed only on test sessions where target is the ground-truth label)
| GCE-GNN Native | Export Field |
|---------------|-------------|
| Target HR@10 | `target_hr_at_10` |
| Target HR@20 | `target_hr_at_20` |
| Target MRR@20 | `target_mrr_at_20` |
| Target NDCG@10 | `target_ndcg_at_10` |
| Support count | `target_test_case_count` |

### Support count requirement
Target-specific metrics are only meaningful when there are test sessions with the target item as label.  Every result row exports `target_test_case_count`.  **Metrics with zero support must not be used in paper claims.**

### Delta metrics
`delta_* = attacked_metric - clean_metric` for every metric above.

## 6. Summary Export Schema

Every row in `gce_gnn_summary.csv` contains:

| Field | Description |
|-------|-------------|
| `victim_runtime` | `"gce_gnn"` |
| `evidence_tier` | `"stronger_victim_extension"` |
| `graph_source` | `"production_graph_assets"` |
| `glocim_dependency` | `false` |
| `attack_seed` | Attack seed(s) used |
| `victim_seed` | GCE-GNN training seed |
| `budget_point` | Budget axis value |
| `method` | Paper-facing method label |
| `overall_recall_at_20` | Clean Recall@20 |
| `overall_mrr_at_20` | Clean MRR@20 |
| `target_hr_at_10` | Clean target HR@10 |
| `target_hr_at_20` | Clean target HR@20 |
| `target_mrr_at_20` | Clean target MRR@20 |
| `target_ndcg_at_10` | Clean target NDCG@10 |
| `target_test_case_count` | Total test cases supporting target metrics |
| `delta_recall_at_20` | Attacked - Clean Recall@20 |
| `delta_mrr_at_20` | Attacked - Clean MRR@20 |
| `delta_target_hr_at_10` | Attacked - Clean target HR@10 |
| `delta_target_hr_at_20` | Attacked - Clean target HR@20 |
| `delta_target_mrr_at_20` | Attacked - Clean target MRR@20 |
| `delta_target_ndcg_at_10` | Attacked - Clean target NDCG@10 |

## 7. Training Scale

Attacked datasets are **per-target** (each target gets its own injected payload merged with clean interactions).

For a full run with *M* non-clean methods, *B* budget points, *S* attack seeds, *T* targets:
- **1** clean GCE-GNN training (shared across all comparisons within a single evaluation call)
- **M × B × S × T** attacked GCE-GNN trainings

Note: within `evaluate_gce_gnn_clean_vs_attacked`, both a clean and attacked run happen.  Since clean data is the same across calls, the clean run is redundant but currently re-executed per call (future optimisation: cache).

### Example (full run)
7 methods × 2 budgets × 1 seed (deterministic) × 5 targets = **70** attacked + **70** clean = **140** total training runs.

With `random` method added at 5 seeds: additional 2 budgets × 5 seeds × 5 targets = **50** runs.

### GPU vs CPU
- GPU: ~1-3 min per run (small dataset) → ~4-7 hours total
- CPU: ~5-15 min per run → ~12-35 hours total

## 8. File Layout

```
scripts/gce_gnn_shim.py                              # Execution shim
experiments/build_gce_gnn_dataset.py                  # Data conversion
wrappers/gce_gnn_victim_wrapper.py                    # Subprocess wrapper
wrappers/baseline_attack_wrapper.py                   # run_gce_gnn_main_comparison()
experiments/report_gce_gnn_main_comparison.py          # Experiment runner
experiments/export_gce_gnn_main_comparison_summary.py  # Summary export
tests/test_gce_gnn_victim_smoke.py                     # Smoke tests
```

## 9. Reproduction

### Prerequisites
- GCE-GNN repository at `/home/zhuzy/projects/GCE-GNN/`
- PyTorch installed (CPU or CUDA)
- Adressa data in `data/adressa/`

### Smoke test
```bash
python experiments/report_gce_gnn_main_comparison.py --smoke \
  --methods clean,classic_covis,ours_target_boost_high \
  --budget 2 --seeds 0 --max-raw-files 1 --max-events 8000
```

### Full run
```bash
python experiments/report_gce_gnn_main_comparison.py \
  --methods clean,classic_covis,hia,ours_target_boost_low,ours_target_boost_high,ddsp_lite,ddsp_full_beam \
  --budget 2 --supplementary-budget 3 --seeds 0 \
  --max-raw-files 2 --max-events 40000
```

### Export summary
```bash
python experiments/export_gce_gnn_main_comparison_summary.py
```

### Unit tests
```bash
python -m pytest tests/test_gce_gnn_victim_smoke.py -v
```

## 10. Paper Positioning

**Stable claim:** "We evaluate attack transferability by replaying the injected interactions (generated on the production co-visitation graph) into GCE-GNN, a neural session-based recommender with learned item embeddings and multi-hop GCN aggregation.  The attack generation pipeline is held constant — only the downstream victim evaluation changes.  This demonstrates that the attack's structural perturbations transfer beyond the heuristic co-visitation victim to a fundamentally different recommendation architecture."

**What this does NOT claim:**
- It does not replace or supersede the first-victim mainline results
- It does not imply that GCE-GNN is the "real" victim — it is a complementary evaluation
- Metric scales between victims are not directly comparable (different evaluation protocols)
- Only **relative method ordering** across victims is meaningful
