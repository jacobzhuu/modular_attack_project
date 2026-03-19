# Master Asset Manifest

> **Date:** 2026-03-17 | **Version:** 1.0
>
> This is the definitive classification of all experiment result assets.
> It determines which files may be cited in paper main text, supplement, or not at all.

---

## Governing Facts

- **Headline evidence** comes ONLY from the production first-victim mainline
- **First victim** = `stronger_academic_co_visitation_recommender`
- **GLoCIM** = blocked supplementary victim ("second victim")
- **GCE-GNN** = stronger-victim extension track (NOT "second victim")
- **Ours-low/high collapse** = Pre-fix config-propagation bug caused identical results; those assets are DEPRECATED
- **No method may be described as universally strongest**

---

## Tier Definitions

| Tier | Paper Placement | Rule |
|------|----------------|------|
| **headline-valid** | Main text tables and figures | Official torch-backed runtime, production graph assets, post-fix Ours |
| **extension-valid** | Supplement only | GCE-GNN extension, GLoCIM supplementary, diverse-support |
| **deprecated** | **NONE — do not cite** | Known errors, stale gates, collapsed Ours-low/high |
| **archival-only** | Internal reference only | Superseded or approximation runtime; no quantitative claims |

---

## Headline-Valid Assets

| Asset | Description | Key Evidence |
|-------|-------------|-------------|
| `artifacts/production_main_comparison/` | Production first-victim comparison (budget 2, 3) | `official_torch_backed`, Ours-low ≠ Ours-high |
| `artifacts/claim_gates/first_victim_claim_gate.json` | Current claim gate — ALL 6 conditions PASS | Supersedes phase6 gate |
| `artifacts/claim_gates/first_victim_production_path_manifest.json` | Migration manifest | All methods migrated |
| `artifacts/production_graph_assets/` | Graph source of truth | clean + attacked manifests |
| `artifacts/production_ours_low_high_diagnostics/` | Post-fix Ours differentiation proof | configs differ, metrics differ |

**Sole source of headline numbers:** `production_main_comparison_main_table_budget2.csv` and `_budget3.csv`.

---

## Extension-Valid Assets (Supplement Only)

| Asset | Type | Status |
|-------|------|--------|
| `artifacts/gce_gnn_main_comparison/` | GCE-GNN extension track | Not yet generated |
| `artifacts/glocim_calibrated_block/` | GLoCIM supplementary | Blocked (no checkpoint) |
| `artifacts/glocim_stage2*/` | GLoCIM stage-2 analysis | Blocked |
| `artifacts/glocim_stage2_deepening/` | GLoCIM operating points, per-target | Blocked |
| `artifacts/claim_gates/second_victim_claim_gate.json` | GLoCIM gate | Blocked |
| `artifacts/first_victim_diverse_support/` | Diverse-support diagnostic | Supplement |

---

## Deprecated Assets (DO NOT CITE)

| Asset | Reason |
|-------|--------|
| `artifacts/production_budget_curve/` | **Ours-low/high COLLAPSE** at all budget points 1-5 |
| `artifacts/first_victim_main_budget_curve/` | **Dual taint**: approximation runtime + Ours-low/high collapse |
| `artifacts/baseline_comparison/` | Pre-repair, minimal_proxy graph |
| `artifacts/first_victim_ddsp_comparison/official/` | Stale (README_STALE.md) — pre stronger-victim |
| `artifacts/paper_tables/claim_gate_phase6_production_grade.json` | Stale — evaluated old path, superseded by first_victim_claim_gate |
| `artifacts/paper_tables/table_main_victim_official_ddsp_budget*.csv/.json` | Stale — pre stronger-victim |
| `artifacts/diagnostics/ours_target_boost_sweep.*` | Pre-fix sweep |
| `artifacts/diagnostics/ours_vs_classic_budget_curve.*` | Pre-repair curve |

**Any table containing collapsed Ours-low = Ours-high rows MUST NOT be used for comparing these variants.**

---

## Archival-Only Assets (No Quantitative Claims)

| Asset | Reason |
|-------|--------|
| `artifacts/baseline_comparison_repaired/` | Superseded by production_main_comparison |
| `artifacts/first_victim_ddsp_comparison/` (non-official) | Approximation-only preview |
| `artifacts/first_victim_ablation/` | Approximation runtime |
| `artifacts/first_victim_diverse_support_smoke/` | Smoke only |
| `artifacts/glocim_direct_runtime/` | Early demo |
| `artifacts/glocim_stage1/` | Early demo |
| `artifacts/production_attack_smoke/` | Smoke only |
| `artifacts/iterative_attack_refresh_smoke/` | Smoke only |
| `artifacts/phase0_7_risk_audit/` | Audit trail |
| `artifacts/production_paper_assets/` | May reference stale data |
| `artifacts/paper_tables/table_repaired_baseline_*` | Superseded |
| `artifacts/paper_tables/report_phase6_*` | Older data path |
| `artifacts/paper_tables/summary_paper_results_master.*` | Stale phase6 gate embedded |
| `artifacts/paper_tables/paper_results_bundle.json` | Pre-production path |
| `artifacts/diagnostics/repaired_ours_*` | Pre-production |
| `artifacts/diagnostics/same_target_rows_alignment.*` | Pre-production |
| `artifacts/diagnostics/ddsp_lite_diagnosis.*` | Pre-production |

---

## Ours-Low/High Collapse Audit

**Bug:** `_build_effective_config` in `pipelines/minimal_attack_pipeline.py` stomped caller's `target_fraction_in_payload` / `target_repeat_bias` / `max_target_rows_per_anchor`, causing Ours-low and Ours-high to receive identical configs.

**Fix verified:** `artifacts/production_ours_low_high_diagnostics/ours_low_high_diagnostics.json` — configs now differ, metrics now differ.

**Post-fix headline asset:** `artifacts/production_main_comparison/` (Ours-low ≠ Ours-high confirmed).

**Tainted assets (collapsed):**
- `artifacts/production_budget_curve/` — all budget points
- `artifacts/first_victim_main_budget_curve/` — all budget points
- `artifacts/diagnostics/ours_target_boost_sweep.*`

**Remediation:** Re-run `experiments/report_production_budget_curve.py` to get post-fix budget curve.

---

## Claim Gate Reconciliation

| Gate | Status | Evaluates |
|------|--------|-----------|
| `first_victim_claim_gate.json` | **ALL 6 PASS** | Current production path |
| `claim_gate_phase6_production_grade.json` | 3/5 FAIL | Old pre-production path (STALE) |

The **first_victim_claim_gate** is the current valid gate. The phase6 gate is stale because it evaluated the old headline path (heuristic + minimal_proxy), which has since been superseded by the production path (scorer_backed + production_graph_assets).

---

## Victim Hierarchy

| Victim | Role | Status | Naming |
|--------|------|--------|--------|
| Co-visitation recommender | First victim / headline | Active, all gates pass | `stronger_academic_co_visitation_recommender` |
| GLoCIM | Second victim / supplementary | **Blocked** (no checkpoint) | "second victim" is reserved for GLoCIM |
| GCE-GNN | Extension track / complement | Code ready, results pending | "stronger-victim extension track" — NOT "second victim" |
