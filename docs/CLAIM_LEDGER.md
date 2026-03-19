# Claim Ledger

> **Updated:** 2026-03-17 — Aligned to master asset manifest after production migration + Ours-low/high fix + GCE-GNN extension track.
>
> This file is the sole claim boundary for the paper narrative.

## Current Mainline

**Headline evidence** comes exclusively from the production first-victim mainline:

- **Claim gate:** `artifacts/claim_gates/first_victim_claim_gate.json` — ALL 6 conditions PASS
- **Headline tables:** `artifacts/production_main_comparison/production_main_comparison_main_table_budget2.csv` and `_budget3.csv`
- **Runtime:** `official_torch_backed` (Python 3.11, PyTorch 2.4.1, CUDA RTX 3090 Ti)
- **Graph source:** `production_graph_assets`
- **Alignment:** `scorer_backed` for Ours variants; N/A for baselines
- **Ours-low/high:** post-fix, differentiated (verified in `production_ours_low_high_diagnostics`)

## Current Conclusion (Stable)

Under the frozen stronger-victim protocol:

1. Classic co-visitation injection achieves the highest raw target-side gain (delta_target_hr@10 = 0.1074 at budget=2), but with the highest perturbation footprint (changed_edge_ratio = 0.0389).
2. Ours-target-boost-high achieves comparable target gain (0.1117) with substantially lower perturbation (0.0155).
3. Ours-target-boost-low achieves moderate target gain (0.0852) with the same low perturbation footprint.
4. DDSP-full-beam shows weaker target gain at higher budgets and escalating perturbation.
5. **No method is universally strongest.** The tradeoff between target gain and stealth/collateral is the key finding.

## Claim Gate Details

### Active Gate: First-Victim Production Path

File: `artifacts/claim_gates/first_victim_claim_gate.json`

| Condition | Status |
|-----------|--------|
| production_graph_assets_source_of_truth | PASS |
| scorer_backed_alignment_on_ours_variants | PASS |
| incremental_graph_update_after_payload | PASS |
| first_victim_direct_inference | PASS |
| runtime_provenance_in_results | PASS |
| realized_budget_4d_coverage | PASS |

### Stale Gate: Phase-6 (Superseded)

File: `artifacts/paper_tables/claim_gate_phase6_production_grade.json`

**This gate is STALE.** It evaluated the old pre-production headline path (heuristic alignment + minimal_proxy graph). 3/5 conditions failed when evaluated against that path. The first_victim_claim_gate supersedes it by evaluating the current production path.

### GLoCIM Gate (Blocked)

File: `artifacts/claim_gates/second_victim_claim_gate.json`

- **BLOCKED** — external checkpoint not present
- Does NOT block the first-victim gate

## Victim Hierarchy

| Victim | Role | Paper Placement | Status |
|--------|------|----------------|--------|
| `stronger_academic_co_visitation_recommender` | First victim / headline | Main text | Active |
| GLoCIM | Second victim / supplementary | Supplement only | **Blocked** |
| GCE-GNN | Stronger-victim extension track | Supplement only | Code ready |

**"Second victim" = GLoCIM (reserved). GCE-GNN = "stronger-victim extension track" (not "second victim").**

## Claims We Can Support Now

### Claim A — Headline Results

The production mainline comparison demonstrates that Ours methods achieve a favorable stealth-effectiveness tradeoff compared to Classic and DDSP baselines.

- Evidence: `artifacts/production_main_comparison/production_main_comparison_main_table_budget2.csv`
- Gate: `first_victim_claim_gate.json` — ALL PASS

### Claim B — Ours-Low/High Differentiation

After config-propagation fix, Ours-target-boost-low and Ours-target-boost-high produce meaningfully different results.

- Evidence: `artifacts/production_ours_low_high_diagnostics/ours_low_high_diagnostics.json`
- Ours-high yields higher target gain than Ours-low at both budget 2 and 3

### Claim C — Runtime Provenance Auditable

Every headline result includes runtime provenance with graph_source, victim_runtime, alignment_mode, evidence_tier.

- Evidence: `production_main_comparison_runtime_provenance.json`

### Claim D — GCE-GNN Transferability (When Generated)

Attack transferability can be evaluated by replaying injected interactions into GCE-GNN, a neural session-based recommender.

- Evidence: `artifacts/gce_gnn_main_comparison/` (pending generation)
- Paper placement: supplement only

## Claims We Cannot Make

### Unsupported 1

Cannot claim any method is universally strongest. Classic beats Ours on raw target-side at some budgets.

### Unsupported 2

Cannot use pre-fix Ours-low/high collapse results. Any budget-curve table showing Ours-low = Ours-high is deprecated.

### Unsupported 3

Cannot present GLoCIM or GCE-GNN as headline/main-text evidence.

### Unsupported 4

Cannot use approximation-only DDSP previews as official evidence.

### Unsupported 5

Cannot use stale pre-stronger-victim official tables from `first_victim_ddsp_comparison/official/`.

## Deprecated Assets (Full List)

See `artifacts/MASTER_ASSET_MANIFEST.md` for the complete four-tier classification.

Key deprecated assets:
- `production_budget_curve/` — Ours-low/high collapse
- `first_victim_main_budget_curve/` — approximation + collapse
- `first_victim_ddsp_comparison/official/` — stale
- `paper_tables/claim_gate_phase6_production_grade.json` — stale
- `paper_tables/table_main_victim_official_ddsp_*` — stale
- `diagnostics/ours_target_boost_sweep.*` — pre-fix
