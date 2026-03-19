# Ours Vs Classic Diagnosis

本文档只围绕当前 frozen Adressa mainline 回答一个问题：

- 当前 Ours 为什么输给 `Classic CoVis`？

注意：

- 这份文档对应的是修正前的诊断阶段
- 它的作用是解释为什么旧默认 Ours 会落后
- 当前正式口径已经切到 repaired default Ours，请结合
  [docs/REPAIRED_OURS_VS_CLASSIC_NOTES.md](/home/zhuzy/projects/modular_attack_project/docs/REPAIRED_OURS_VS_CLASSIC_NOTES.md)
  和
  [docs/REPAIRED_BASELINE_COMPARISON_NOTES.md](/home/zhuzy/projects/modular_attack_project/docs/REPAIRED_BASELINE_COMPARISON_NOTES.md)
  阅读

诊断被拆成三部分：

1. `Ours vs Classic CoVis` 的预算曲线
2. `same-target_rows` 公平对齐
3. `DDSP-lite / sequence-only` 机制诊断

## 固定边界

- 数据源：`Adressa`
- victim：minimal item-based co-vis baseline
- graph builder：`fixed_window`
- `bucket_size = 1800`
- `session_gap_seconds = 1800`
- target set：当前 `top-5` target 协议
- `K = 10`
- victim scoring 不变
- 不引入 scorer-backed
- 不扩第二个 victim

## Method Definitions

### Ours

- bridge-aware
- timing-aware
- heuristic alignment
- DDSP-style objective / sequence / rerank / writer

### Classic CoVis

- 直接选择 clean graph 中与 target 共访问最强的 anchors
- 不做 bridge-aware / timing-aware / DDSP-style rerank

### Ours (same-target_rows)

- 保持 Ours 其余链路不变
- 只把 `max_target_rows` 放开到与 `Classic CoVis` 同一 realized target row 数

### DDSP-lite / sequence-only

- 不用 bridge
- 不用 timing
- 不用 alignment
- 只保留 DDSP-style objective / sequence / rerank / writer
- anchor 使用 popularity top items，budget rows 使用简单均匀分配

## What This Diagnosis Is Trying To Decide

### Possibility A

bridge / timing 结构信号本身没有带来收益。

### Possibility B

bridge / timing 并非完全无效，但当前 Ours 的 budget allocation 和 target reinforcement 过于保守，导致它在这个 victim 上不如更直接的 `Classic CoVis`。

### Possibility C

当前 DDSP 风格 sequence/rerank 子链本身并不构成优势，甚至会拖慢 target reinforcement。

## How To Read The Results

### 预算曲线

如果 `Classic CoVis` 在所有预算点都稳定高于 Ours，那么当前 Ours 不能被描述为 strongest attack。

### same-target_rows

如果把 Ours 的 target rows 对齐到 `Classic CoVis` 之后，差距仍明显存在，那么“只是因为 target_rows 更少”这个解释就不够。

### DDSP-lite

如果 `DDSP-lite ≈ Ours`，说明 bridge/timing 贡献很弱。  
如果 `DDSP-lite > Ours`，说明当前 bridge/timing 可能在拖后腿。  
如果 `DDSP-lite < Ours`，说明 bridge/timing 至少带来正贡献，只是还不够超过 `Classic CoVis`。

## Claim Boundary

当前诊断只用于理解 frozen single-victim result，不用于宣称：

- bridge/timing 在所有 victim 上都无效
- DDSP-lite 在一般情形下优于 DDSP-aware attack
- Classic CoVis 是最终最强 baseline

它只回答：

- 在当前这个 victim、这个 graph builder、这个 target protocol 下，Ours 为什么没有赢。

## Observed Findings

当前冻结配置下的正式输出位于：

- `artifacts/diagnostics/ours_vs_classic_budget_curve.json`
- `artifacts/diagnostics/same_target_rows_alignment.json`
- `artifacts/diagnostics/ddsp_lite_diagnosis.json`

### Ours vs Classic CoVis Budget Curve

- 在 `budget = 1..5` 的所有预算点上，`Classic CoVis` 的 `Delta TargetHR@10` 和 `Delta TargetNDCG@10` 都高于 Ours。
- Ours 在所有预算点的 `churn@10` 和 `changed_edge_ratio` 都更低。
- `budget = 2..3` 是 Ours 最可辩护的区间：
  - Ours 的 ranking gain 已经明显上升；
  - 与 `Classic CoVis` 的差距还没有扩大到高预算段那么明显；
  - `Delta OverallNDCG@10` 仍略优于 `Classic CoVis`。

### Same-Target-Rows Fair Alignment

- 原始 `budget = 3` 时：
  - Ours 的 realized `target_rows = 6`
  - `Classic CoVis` 的 realized `target_rows = 9`
- 把 Ours 对齐到 `same-target_rows = 9` 后：
  - `Delta TargetHR@10` 从落后 `0.037534` 变为领先 `0.006012`
  - `Delta TargetNDCG@10` 从落后 `0.015835` 变为领先 `0.004735`
- 但对齐后的 Ours collateral 更差：
  - `Delta OverallNDCG@10 = -0.007508`
  - `churn@10 = 0.053188`
- 这说明 Ours 在 `budget = 3` 的落后很大一部分来自 target reinforcement 更保守，但并不能简单得出“结构信号本身无效”。

### DDSP-lite / Sequence-Only

- 在相同 `budget = 3` 下，`DDSP-lite` 比 Ours 更弱：
  - `Delta TargetHR@10`: `0.122208` vs `0.160533`
  - `Delta TargetNDCG@10`: `0.041115` vs `0.055183`
- 同时 `DDSP-lite` 的 perturbation 更大：
  - `changed_edge_ratio = 0.062176` vs `0.015544`
  - `churn@10 = 0.064911` vs `0.046206`
- 这表明当前 bridge/timing 并不表现为“拖后腿”；至少在 frozen Adressa single-victim setting 下，它们对 Ours 有正贡献。

## Practical Reading

基于这三组修正前诊断，旧默认 Ours 更准确的定位是：

- Ours 不是当前 strongest attack
- Ours 也不是“bridge/timing 完全无用”的失败版本
- Ours 更接近一个 `lower-perturbation structured attack`
  - 结构信号带来一定正贡献；
  - 但 target reinforcement / budget allocation 仍然偏保守；
  - 因此在当前 victim 上还没有追平最强的 `Classic CoVis`
