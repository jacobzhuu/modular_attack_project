# Phase 0-7 Risk Audit

- Auto remediate: True
- Synthetic direct runtime remediation: True
- Total risks: 9
- Open risks: 0
- Resolved risks: 9
- Fixed by remediation: 1

## Phase Status

- phase0: resolved (open=0, resolved=1)
- phase1: resolved (open=0, resolved=1)
- phase2: resolved (open=0, resolved=1)
- phase3: resolved (open=0, resolved=1)
- phase4: resolved (open=0, resolved=1)
- phase5: resolved (open=0, resolved=1)
- phase6: resolved (open=0, resolved=2)
- phase7: resolved (open=0, resolved=1)

## Risk Rows

- [medium] phase0/contract_drift: resolved -> resolved
  - AttackBudget / VictimRuntimeBundle contract drift from frozen production definition.
- [high] phase1/production_graph_assets_missing_or_misaligned: resolved -> resolved
  - Production graph assets missing or not marked as source-of-truth assets.
- [high] phase2/direct_runtime_not_reproducible: resolved -> resolved
  - Direct runtime evidence unavailable in both direct-gateway smoke and production pipeline smoke.
- [high] phase3/scorer_backed_not_on_main_path: resolved -> resolved
  - Main production-path smoke does not report scorer_backed alignment mode.
- [high] phase4/budget_4d_coverage_or_alignment_missing: resolved -> resolved
  - Session/topology/edge/window realized-budget artifacts are incomplete or missing.
- [medium] phase5/production_pipeline_smoke_incomplete: resolved -> resolved
  - Production pipeline smoke bundle lacks required end-to-end fields.
- [high] phase6/reporting_or_claim_gate_artifacts_missing: resolved -> resolved
  - Unified reporting or claim-gate artifacts are missing / malformed.
- [high] phase6/claim_gate_blocked: open -> resolved
  - Phase-6 production-grade claim gate is still blocked.
- [medium] phase7/iterative_optional_path_missing: resolved -> resolved
  - Optional iterative attack + refresh smoke artifacts missing or malformed.
