# Project-Level Paper Result Summary

> **Updated:** 2026-03-17 — Reflects production mainline migration + Ours-low/high fix + GCE-GNN extension track.

## Current Status

- **Headline evidence source:** `artifacts/production_main_comparison/` (official_torch_backed, post-fix)
- **Claim gate:** `artifacts/claim_gates/first_victim_claim_gate.json` — **ALL 6 conditions PASS**
- **First victim:** `stronger_academic_co_visitation_recommender` — headline
- **GLoCIM (second victim):** blocked supplementary — external checkpoint not present
- **GCE-GNN (extension track):** code ready, results not yet generated — supplement only
- **Master manifest:** `artifacts/MASTER_ASSET_MANIFEST.json`

## Strongest Defensible Claim

Under the frozen stronger-victim protocol, the production mainline comparison (official torch-backed, scorer-backed alignment, production graph assets) shows:

- At budget=2: Ours-target-boost-high achieves the highest target-side gain (delta_target_hr@10 = 0.1117) with the lowest perturbation footprint (changed_edge_ratio = 0.0155), while Classic achieves similar target gain (0.1074) with much higher collateral (changed_edge_ratio = 0.0389).
- Ours-target-boost-low and Ours-target-boost-high are now properly differentiated (post config-propagation fix).
- DDSP-full-beam shows lower target gain and higher perturbation at higher budgets.
- Classic remains the strongest on raw target-side metrics; Ours achieves a better stealth-effectiveness tradeoff.

**Do not describe any method as universally strongest.**

## Victim Hierarchy

| Victim | Role | Status | Paper Placement |
|--------|------|--------|----------------|
| Co-visitation recommender | First victim / headline | Active | Main text |
| GLoCIM | Second victim / supplementary | **Blocked** | Supplement only |
| GCE-GNN | Extension track / complement | Code ready | Supplement only |

**The term "second victim" is reserved for GLoCIM. GCE-GNN is the "stronger-victim extension track."**

## Deprecated Assets (DO NOT USE)

- `artifacts/production_budget_curve/` — Ours-low/high collapse at all budget points
- `artifacts/first_victim_main_budget_curve/` — approximation runtime + Ours collapse
- `artifacts/first_victim_ddsp_comparison/official/` — stale (pre stronger-victim)
- `artifacts/paper_tables/table_main_victim_official_ddsp_*` — stale
- `artifacts/paper_tables/claim_gate_phase6_production_grade.json` — superseded

See `artifacts/MASTER_ASSET_MANIFEST.md` for the full four-tier classification.

## Forbidden Overclaims

- Do not claim any method is universally strongest.
- Do not use pre-fix Ours-low/Ours-high collapse results for main conclusions.
- Do not cite approximation-only DDSP previews as official evidence.
- Do not present GLoCIM or GCE-GNN as headline/main-text evidence.
- Do not reuse stale pre-stronger-victim official tables.

## Phase-6 Claim Gate (STALE — Superseded)

> **WARNING:** The phase6 gate at `claim_gate_phase6_production_grade.json` is **STALE**.
> It evaluated the OLD pre-production headline path (heuristic + minimal_proxy).
> The CURRENT valid gate is `first_victim_claim_gate.json` (all 6 conditions pass).

## Current Valid Gate: First-Victim Claim Gate

- Gate: `artifacts/claim_gates/first_victim_claim_gate.json`
- Gate passed: **True** (all 6 conditions)
- [PASS] production_graph_assets_source_of_truth
- [PASS] scorer_backed_alignment_on_ours_variants
- [PASS] incremental_graph_update_after_payload
- [PASS] first_victim_direct_inference
- [PASS] runtime_provenance_in_results
- [PASS] realized_budget_4d_coverage
