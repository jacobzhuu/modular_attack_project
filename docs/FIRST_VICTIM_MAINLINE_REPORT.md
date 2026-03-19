# First-Victim Mainline Report

更新时间：2026-03-17

> **This report supersedes the 2026-03-13 version.** The production mainline migration, Ours-low/high config-propagation fix, and GCE-GNN extension track are now reflected.

## 1. 冻结协议 (Unchanged)

- victim 名称：`stronger_academic_co_visitation_recommender`
- candidate generation：`topn_union`
- `victim_item_to_item_top_n = 50`
- similarity normalization：`cosine`
- history weighting：`recency_decay`
- `victim_history_decay = 0.85`
- graph builder：`fixed_window`
- `bucket_size = 1800`
- `session_gap_seconds = 1800`
- target set：冻结 top-5 target protocol
- selection split：`valid`
- evaluation split：`test`
- shared seeds：`[0, 1, 2, 3, 4]`
- budget axis：`sequence_repeats_per_anchor`

论文描述固定为：

> A stronger academic co-visitation recommender that first constructs formal item-to-item top-N candidate lists from the user's history, then aggregates them into a shortlist and performs recency-weighted similarity reranking.

旧的 `minimal_item_based_co_vis` 口径现在必须视为废弃叙事。

## 2. 当前资产状态 (2026-03-17 Updated)

| 资产族 | 当前状态 | 证据等级 | 当前可用 source-of-truth |
| --- | --- | --- | --- |
| **production main comparison** | **当前 headline** | **headline-valid** | `artifacts/production_main_comparison/` |
| production Ours-low/high diagnostics | post-fix verification | headline supporting | `artifacts/production_ours_low_high_diagnostics/` |
| first-victim claim gate | all 6 pass | headline gate | `artifacts/claim_gates/first_victim_claim_gate.json` |
| GCE-GNN extension track | code ready | extension-valid | `artifacts/gce_gnn_main_comparison/` (pending) |
| GLoCIM supplementary | blocked | extension-valid | `artifacts/glocim_calibrated_block/` |
| ~~repaired main comparison~~ | superseded | archival-only | `artifacts/baseline_comparison_repaired/` |
| ~~production budget curve~~ | **DEPRECATED (Ours collapse)** | deprecated | `artifacts/production_budget_curve/` |
| ~~first-victim budget curve~~ | **DEPRECATED (approx + collapse)** | deprecated | `artifacts/first_victim_main_budget_curve/` |
| ~~official DDSP main block~~ | stale | deprecated | `artifacts/first_victim_ddsp_comparison/official/` |
| first-victim DDSP comparison | approximation-only | archival-only | `artifacts/first_victim_ddsp_comparison/` |
| formal one-factor ablation | approximation runtime | archival-only | `artifacts/first_victim_ablation/` |

**Key change from 2026-03-13:** `production_main_comparison` is now the sole headline evidence. Both budget curves are deprecated due to Ours-low/high collapse bug.

## 3. Headline 主比较 (Post-Fix Production Mainline)

**Source:** `artifacts/production_main_comparison/production_main_comparison_main_table_budget2.csv`

Runtime: `official_torch_backed` (Python 3.11, PyTorch 2.4.1, CUDA RTX 3090 Ti)

### 3.1 budget=2

| 方法 | `ΔTarget HR@10` | `ΔTarget NDCG@10` | `Churn@10` | `Changed Edge Ratio` | 读法 |
| --- | ---: | ---: | ---: | ---: | --- |
| Classic co-visitation injection | `0.107387` | `0.041019` | `0.057071` | `0.038860` | target-side strongest |
| HIA | `0.035881` | `0.011725` | `0.076746` | `0.038860` | weak target gain, high churn |
| Ours-target-boost-low | `0.085210` | `0.038643` | `0.033406` | `0.015544` | strong gain, low perturbation |
| **Ours-target-boost-high** | **`0.111703`** | **`0.064754`** | `0.036945` | `0.015544` | **highest gain, lowest perturbation** |
| DDSP-full-beam | `0.047325` | `0.019168` | `0.129233` | `0.115440` | moderate gain, very high perturbation |
| DDSP-lite | `0.084758` | `0.032590` | `0.043156` | `0.041451` | decent gain, moderate perturbation |

**关键变化 (vs 2026-03-13):**
- Ours-low 和 Ours-high 现在**不同**（post-fix）
- Ours-high (0.1117) 实际上在 target_hr@10 上**超过 Classic** (0.1074)，同时 changed_edge_ratio 只有 Classic 的 40%
- DDSP-full-beam 在 budget=2 有 0.047 的 target gain，但 perturbation 极高 (0.1154)

### 3.2 budget=3

同样来自 `production_main_comparison_main_table_budget3.csv`，post-fix Ours-low/high 有所不同。

## 4. Budget Curve — DEPRECATED

> **WARNING:** `artifacts/production_budget_curve/` 和 `artifacts/first_victim_main_budget_curve/` 均包含 Ours-low/high collapse（低/高配置相同），已标记 DEPRECATED。
>
> 需要 re-run `experiments/report_production_budget_curve.py` 来获取 post-fix budget curve。

## 5. Ours-Low/High Config-Propagation Fix

**Bug:** `_build_effective_config` in `pipelines/minimal_attack_pipeline.py` stomped caller's `target_fraction_in_payload` / `target_repeat_bias` / `max_target_rows_per_anchor`。

**Fix verified:** `artifacts/production_ours_low_high_diagnostics/ours_low_high_diagnostics.json`

| budget | Ours-low `ΔTarget HR@10` | Ours-high `ΔTarget HR@10` | 不同？ |
| --- | ---: | ---: | --- |
| 2 | 0.085210 | 0.111703 | YES |
| 3 | 0.111703 | 0.135867 | YES |

## 6. Victim 层级

| Victim | 角色 | 位置 | 状态 |
| --- | --- | --- | --- |
| Co-visitation recommender | First victim | 主文 headline | Active |
| GLoCIM | Second victim | Supplement only | **Blocked** |
| GCE-GNN | Extension track | Supplement only | Code ready |

**"Second victim" = GLoCIM（保留称呼）。GCE-GNN = "stronger-victim extension track"。**

## 7. 当前写作口径

- headline evidence 只来自 `production_main_comparison`（official torch-backed, post-fix）
- Ours-high 在 budget=2 的 target_hr@10 超过 Classic，同时 perturbation 更低 → stealth-effectiveness tradeoff
- Classic 在某些 budget 点的 raw target-side 仍最强 → 不能写 universally strongest
- budget curve 暂缺（需 re-run）
- GCE-GNN 作为 extension evidence 测试攻击可迁移性
- GLoCIM 仍 blocked

## 8. 唯一剩余动作

| 动作 | 优先级 | 说明 |
| --- | --- | --- |
| Re-run production budget curve | 高 | 修复后的 Ours-low/high budget 1-5 曲线 |
| Run GCE-GNN extension | 中 | `experiments/report_gce_gnn_main_comparison.py` |
| Rerun formal ablation under production runtime | 低 | 当前 ablation 是 approximation runtime |

## 9. 参考文件

- **Master manifest:** `artifacts/MASTER_ASSET_MANIFEST.md`
- **Claim ledger:** `docs/CLAIM_LEDGER.md`
- **Paper narrative status:** `docs/PAPER_NARRATIVE_STATUS.md`
- **GCE-GNN protocol:** `docs/GCE_GNN_VICTIM_PROTOCOL.md`
