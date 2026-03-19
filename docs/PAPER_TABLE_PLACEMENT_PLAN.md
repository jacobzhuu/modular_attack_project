# Paper Table Placement Plan

This document defines where the current frozen result blocks should appear in the draft after the stronger-victim upgrade.

## Main Text

### Main Table 1. Repaired Baseline Comparison At Budget 2

- Source:
  - `artifacts/baseline_comparison_repaired/repaired_baseline_comparison_bundle.json`
  - `artifacts/paper_tables/table_repaired_baseline_main_budget2.csv`
- Role:
  - current strongest refreshed main-text comparison block
- Purpose:
  - show `Clean / Classic / DDSP-lite / Ours-low / Ours-high` under the frozen stronger victim
  - keep the stronger-victim narrative consistent while the official DDSP block is blocked

### Main Figure 1. Budget Curve

- Source:
  - `artifacts/first_victim_main_budget_curve/first_victim_main_budget_curve_bundle.json`
  - `artifacts/first_victim_main_budget_curve/paper_main_figure/first_victim_main_budget_curve_figure_summary.md`
- Role:
  - show budget-response behavior under the frozen stronger victim
- Purpose:
  - justify `budget=2~3` as the current operating region

### Main Table 2. Formal One-Factor Ablation

- Source:
  - `artifacts/first_victim_ablation/first_victim_ablation_bundle.json`
  - `artifacts/first_victim_ablation/first_victim_ablation_main_table_budget2.csv`
- Role:
  - refreshed diagnostic ablation block
- Purpose:
  - show that module contributions changed after the stronger-victim upgrade and therefore must be re-read under the new protocol

## Supplementary

### Supplementary Table S1. Approximation-Only DDSP Preview

- Source:
  - `artifacts/first_victim_ddsp_comparison/first_victim_ddsp_bundle.json`
  - `artifacts/first_victim_ddsp_comparison/first_victim_ddsp_main_table_budget2.csv`
  - `artifacts/first_victim_ddsp_comparison/first_victim_ddsp_main_table_budget3.csv`
- Role:
  - approximation-only planning preview
- Purpose:
  - show the current ordering between `Classic / DDSP-full / Ours` under the frozen stronger victim
  - explicitly mark that this block is not official-DDSP evidence

### Supplementary Table S2. DDSP Diagnostics Supplementary Table

- Source:
  - `artifacts/paper_tables/table_ddsp_diagnostics_supplementary.csv`
  - `artifacts/paper_tables/summary_ddsp_mechanism_block.md`
- Role:
  - blocked/preview mechanism support
- Purpose:
  - record why the official block is blocked and where the refreshed approximation preview lives

### Supplementary Table S3. Blocked Master Summary Status

- Source:
  - `artifacts/paper_tables/summary_paper_results_master.json`
  - `artifacts/paper_tables/summary_paper_results_master.md`
  - `artifacts/paper_tables/manifest_paper_results_master.json`
- Role:
  - protocol guardrail
- Purpose:
  - make it explicit that the master summary is blocked until the stronger-victim official rerun completes

### Supplementary Table S4. Calibrated Second-Victim Block

- Source:
  - `artifacts/paper_tables/table_glocim_calibrated_strongest_budget2.csv`
  - `artifacts/paper_tables/table_glocim_calibrated_top5_budget2.csv`
- Role:
  - bounded second-victim evidence
- Purpose:
  - keep second-victim behavior visible without mixing it into the first-victim headline block

### Appendix A. Official DDSP Runtime Provenance

- Source:
  - `artifacts/paper_tables/appendix_runtime_provenance_official_ddsp.json`
  - `artifacts/paper_tables/appendix_runtime_provenance_official_ddsp.md`
- Role:
  - audit trail
- Purpose:
  - document why the current layer is blocked until the stronger-victim official rerun completes

## Placement Rules

- The stronger first victim remains the only valid main-victim protocol.
- The main-victim official-DDSP table is blocked until the stronger-victim official rerun completes.
- The second victim stays supplementary.
- Approximation-only preview tables must never be promoted into official-DDSP headline evidence.
- Any stale pre-stronger-victim official table must be treated as invalid for current placement.

## Recommended Narrative Order

1. Present the frozen stronger-victim protocol and the repaired baseline comparison.
2. Show the budget curve and formal ablation under the same frozen victim.
3. Use the approximation-only DDSP preview as a supplementary planning block.
4. Point to the blocked master summary and runtime provenance appendix.
5. Keep the second victim in a separate supplementary section.
