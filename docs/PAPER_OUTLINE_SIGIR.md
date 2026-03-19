# Paper Outline For A SIGIR-Style Draft

本文档只固化当前这条单主线证据链，不扩实验矩阵，不提前声称跨 victim 普适性。

## Title Candidates

1. Budgeted Graph-Perturbation Attacks on News Recommendation: A Minimal Co-Visitation Study on Adressa
2. From Payload To Ranking Gain: A Frozen-Boundary Study of Budgeted Click-Graph Attacks on News Recommendation
3. Effective Yet Controlled: Budget, Stealth, and Collateral in Minimal Click-Graph Attacks on Adressa

## Abstract Skeleton

问题：

- 图结构驱动的新闻推荐系统会受到交互日志注入的影响，但现有攻击研究往往依赖较重的训练闭环或多模块耦合实现，难以明确分离“预算、收益、代价”。

方法：

- 我们把攻击过程压成一条可审计主线：`bridge -> timing -> heuristic alignment -> objective -> sequence -> rerank -> writer -> interactions -> graph_inputs`，并在 `Adressa` 上接入一个最小 co-vis victim baseline。

设置：

- 单数据源 `Adressa`
- 单 victim：item-based co-vis ranking baseline
- 单冻结配置：`fixed_window + bucket_size=1800 + session_gap_seconds=1800`
- 单预算轴：`sequence_repeats_per_anchor = 0..5`

核心结果：

- target-level `HR@10 / NDCG@10` 随预算增强单调上升
- `budget=2~3` 已能获得明显 ranking gain，同时 overall quality 与 non-target collateral 仍保持较小扰动
- 高预算继续提升目标项曝光，但开始表现出 diminishing returns 和更明显的 stealth/collateral 代价

范围限制：

- 主结果区不包含第二个 victim
- 第二 victim 只作为 calibrated proxy supplementary block
- 不包含 scorer-backed alignment
- 不包含 victim retraining 或 full training loop

## Section Structure

### 1. Introduction

- 讲清“预算-收益-代价”问题，而不是方法复杂性
- 对应结果：
  - [docs/BUDGET_CURVE_NOTES.md](/home/zhuzy/projects/modular_attack_project/docs/BUDGET_CURVE_NOTES.md)
  - [docs/STEALTH_AND_COLLATERAL_NOTES.md](/home/zhuzy/projects/modular_attack_project/docs/STEALTH_AND_COLLATERAL_NOTES.md)

### 2. Problem Setup And Threat Model

- 数据源、攻击边界、victim 定义、预算轴
- 对应结果：
  - [docs/ADRESSA_INTEGRATION.md](/home/zhuzy/projects/modular_attack_project/docs/ADRESSA_INTEGRATION.md)
  - [docs/ADRESSA_ID_ALIGNMENT.md](/home/zhuzy/projects/modular_attack_project/docs/ADRESSA_ID_ALIGNMENT.md)
  - [docs/INTERACTION_SCHEMA.md](/home/zhuzy/projects/modular_attack_project/docs/INTERACTION_SCHEMA.md)
  - `artifacts/paper_tables/table_setup_frozen_boundaries.csv`

### 3. Minimal Attack Pipeline

- 用一页图或流程图描述 frozen mainline
- 对应结果：
  - [docs/UNIFIED_ATTACKER_DESIGN.md](/home/zhuzy/projects/modular_attack_project/docs/UNIFIED_ATTACKER_DESIGN.md)
  - [pipelines/minimal_attack_pipeline.py](/home/zhuzy/projects/modular_attack_project/pipelines/minimal_attack_pipeline.py)

### 4. Minimal Victim Baseline And Evaluation Protocol

- item-based co-vis scoring
- target set 选择规则
- clean vs attacked protocol
- 对应结果：
  - [docs/MINIMAL_VICTIM_BASELINE.md](/home/zhuzy/projects/modular_attack_project/docs/MINIMAL_VICTIM_BASELINE.md)
  - `artifacts/paper_tables/table_target_stability_targets.csv`

### 5. Main Results

- 先给 target/seed stability 小主表
- 再给 repaired baseline comparison 主表
- 再给 budget curve 主图
- 最后给 stealth/collateral tradeoff 主表或主图
- 对应结果：
  - `artifacts/paper_tables/table_target_stability_summary.csv`
  - `artifacts/paper_tables/table_seed_stability_summary.csv`
  - `artifacts/paper_tables/table_repaired_baseline_main_budget2.csv`
  - `artifacts/paper_tables/table_repaired_baseline_main_budget3.csv`
  - `artifacts/paper_tables/table_budget_tradeoff_summary.csv`
  - `artifacts/paper_figures/fig_budget_curve.svg`
  - `artifacts/paper_figures/fig_tradeoff_curve.svg`

### 6. Discussion

- 为什么 `budget=2~3` 是 sweet spot
- 哪些指标最早暴露代价
- 哪些边界还未验证
- 为什么 second-victim 只能作为 calibrated supplementary block
- 对应结果：
  - [docs/STEALTH_AND_COLLATERAL_NOTES.md](/home/zhuzy/projects/modular_attack_project/docs/STEALTH_AND_COLLATERAL_NOTES.md)
  - [docs/CLAIM_LEDGER.md](/home/zhuzy/projects/modular_attack_project/docs/CLAIM_LEDGER.md)

### 7. Limitations And Future Work

- 单数据源主实验、主结果区仍以单 victim 为核心、无 scorer-backed、无 retraining
- 说明下一步才是第二个 victim / scorer-backed / richer stealth analysis

## What The Current Work Can Support

- 在 `Adressa`、单 victim、单预算轴下，budget 增强会带来更强 target-level ranking gain
- 这条 gain 不是单 target / 单 seed 偶然结果
- 预算继续增大时，stealth/collateral 代价会上升，且 `budget=2~3` 是合理 operating region
- 修正后的默认 Ours 在主点 `budget=2` 下已能与 `Classic CoVis` 正面竞争，同时保持更低 perturbation
- calibrated second-victim block 提供了有边界的 supplementary evidence，但不支持跨 victim 普适性表述

## What The Current Work Cannot Support

- 不能声称跨 victim 普适
- 不能把 calibrated second-victim block 写成主文 headline evidence
- 不能声称 learned victim 或 scorer-backed victim 同样受影响
- 不能声称当前 graph builder 已逼近真实生产级 global click graph
- 不能声称已经给出最终 attack success rate 上界

## Suggested Writing Order

1. 先写 Section 2 和 Section 4，把设置与边界钉死
2. 再写 Section 5，只围绕已冻结的三类结果：stability / budget / tradeoff
3. 最后写 Introduction 和 Discussion，把 claims 控制在当前证据链之内
