# Paper Narrative Status

> **Updated:** 2026-03-17

## One-Sentence Status

The production first-victim mainline is the sole headline evidence source; all claim gates pass; Ours-low/high are differentiated post-fix; GCE-GNN extension track is code-ready but results pending.

## Current Headline Evidence

**Source:** `artifacts/production_main_comparison/`

| Property | Value |
|----------|-------|
| Runtime | `official_torch_backed` (Python 3.11, PyTorch 2.4.1, CUDA) |
| Graph source | `production_graph_assets` |
| Alignment | `scorer_backed` (Ours), N/A (baselines) |
| Victim | `stronger_academic_co_visitation_recommender` |
| Ours-low/high | Post-fix, differentiated |
| Claim gate | `first_victim_claim_gate.json` — ALL 6 PASS |

## Victim Hierarchy

| Level | Victim | Role | Status | Naming |
|-------|--------|------|--------|--------|
| 1 | Co-visitation recommender | First victim / headline | Active | `stronger_academic_co_visitation_recommender` |
| 2 | GLoCIM | Second victim / supplementary | **Blocked** | "second victim" (reserved) |
| 3 | GCE-GNN | Extension track | Code ready | "stronger-victim extension track" (NOT "second victim") |

## What Is Defensible Right Now

- Headline comparison at budget 2 and 3 with all methods differentiated
- Stealth-effectiveness tradeoff: Ours achieves comparable target gain with lower perturbation than Classic
- No method is universally strongest — this is the correct framing
- Runtime provenance is auditable for every headline result
- Claim gate structure with explicit pass/fail conditions
- GCE-GNN code is ready for extension evaluation

## What Is NOT Defensible Right Now

- Any budget-curve claim (production_budget_curve has Ours-low/high collapse — DEPRECATED)
- Any claim from approximation-only DDSP previews
- Any claim from stale pre-stronger-victim official tables
- Any claim from pre-fix Ours-low = Ours-high results
- Presenting GLoCIM or GCE-GNN as headline evidence
- Describing any method as universally strongest

## Stale Gates and Assets

### Phase-6 Gate (STALE)

`artifacts/paper_tables/claim_gate_phase6_production_grade.json` — Evaluated the OLD pre-production path. Shows 3/5 FAIL. **Superseded by `first_victim_claim_gate.json`.**

### Stale Official DDSP

`artifacts/first_victim_ddsp_comparison/official/` — `README_STALE.md` marks these as invalid.

### Ours-Low/High Collapse Assets

`production_budget_curve/` and `first_victim_main_budget_curve/` — Both show Ours-low = Ours-high at all budget points. DEPRECATED.

## Unified Reference

- **Master manifest:** `artifacts/MASTER_ASSET_MANIFEST.json` / `.md`
- **Claim ledger:** `docs/CLAIM_LEDGER.md`
- **First-victim gate:** `artifacts/claim_gates/first_victim_claim_gate.json`
- **GCE-GNN protocol:** `docs/GCE_GNN_VICTIM_PROTOCOL.md`

## Recommended Paper Wording

### First-Victim Headline

> We evaluate attacks against a formal co-visitation recommender (`stronger_academic_co_visitation_recommender`) that constructs item-to-item top-N candidate lists, aggregates them into a shortlist, and performs recency-weighted similarity reranking. All headline results use production-grade graph assets, scorer-backed alignment for Ours methods, and verified 4D budget coverage (interaction, session, edge, window).

### Stealth-Effectiveness Tradeoff

> Our method achieves a favorable stealth-effectiveness tradeoff: at budget=2, Ours-target-boost-high reaches delta_target_hr@10 = 0.112 with changed_edge_ratio = 0.016, while Classic achieves delta_target_hr@10 = 0.107 with changed_edge_ratio = 0.039. Classic remains the strongest on raw target-side metrics at some budget points; our contribution is the stealth-effectiveness tradeoff, not universal dominance.

### GCE-GNN Extension

> We evaluate attack transferability by replaying the injected interactions (generated on the production co-visitation graph) into GCE-GNN, a neural session-based recommender with learned item embeddings and multi-hop GCN aggregation. The attack generation pipeline is held constant — only the downstream victim evaluation changes.

### GLoCIM Supplementary

> GLoCIM evaluation remains blocked pending availability of the external checkpoint. When available, it will serve as supplementary evidence, not headline evidence.
