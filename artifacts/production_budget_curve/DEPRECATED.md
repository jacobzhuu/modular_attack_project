# DEPRECATED — Do Not Cite

**Date:** 2026-03-17

**Reason:** Ours-target-boost-low and Ours-target-boost-high produce **identical results** at all budget points (1-5) in this asset. This is the pre-fix config-propagation bug where `_build_effective_config` stomped the caller's `target_fraction_in_payload` / `target_repeat_bias` / `max_target_rows_per_anchor`.

**Impact:** Any comparison between Ours-low and Ours-high from this directory is invalid. Non-Ours method rows may be individually correct, but the asset as a whole is tainted and MUST NOT be used for paper claims.

**Remediation:** Re-run `experiments/report_production_budget_curve.py` after confirming the fix in `production_main_comparison/`.

**Post-fix evidence:** `artifacts/production_ours_low_high_diagnostics/ours_low_high_diagnostics.json` confirms the fix differentiates Ours-low and Ours-high.

**Current headline source:** `artifacts/production_main_comparison/` (post-fix, Ours-low ≠ Ours-high).

**See:** `artifacts/MASTER_ASSET_MANIFEST.md` for full classification.
