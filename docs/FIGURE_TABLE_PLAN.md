# Figure And Table Plan

本文档只规划当前单主线论文草稿所需的图表，不扩新实验。

总结果嵌入和表格放置请同时参照：

- [PAPER_NARRATIVE_STATUS.md](/home/zhuzy/projects/modular_attack_project/docs/PAPER_NARRATIVE_STATUS.md)
- [PAPER_TABLE_PLACEMENT_PLAN.md](/home/zhuzy/projects/modular_attack_project/docs/PAPER_TABLE_PLACEMENT_PLAN.md)

## Main Figures

### Fig 1. Minimal Attack Pipeline And Threat Model

- 类型：概念图 / 流程图
- 数据来源：
  - [docs/UNIFIED_ATTACKER_DESIGN.md](/home/zhuzy/projects/modular_attack_project/docs/UNIFIED_ATTACKER_DESIGN.md)
  - [pipelines/minimal_attack_pipeline.py](/home/zhuzy/projects/modular_attack_project/pipelines/minimal_attack_pipeline.py)
- 支撑结论：
  - 当前系统是一条可审计、可冻结的攻击主线
- 当前状态：
  - 只有文档草稿，尚未正式制图

### Fig 2. Budget Curve

- 内容：
  - `TargetHR@10 delta`
  - `TargetNDCG@10 delta`
  - `OverallNDCG@10 delta`
- 数据来源：
  - [experiments/export_paper_tables.py](/home/zhuzy/projects/modular_attack_project/experiments/export_paper_tables.py)
  - [experiments/plot_budget_curve.py](/home/zhuzy/projects/modular_attack_project/experiments/plot_budget_curve.py)
  - `artifacts/paper_tables/table_budget_tradeoff_summary.csv`
- 支撑结论：
  - target-level gain 随预算增强而上升
  - diminishing returns 大致从 `budget=3` 开始出现
- 当前状态：
  - 已有可运行草稿图

### Fig 3. Stealth / Collateral Tradeoff

- 内容：
  - stealth panel：`payload_unique_item_ratio`、`edge_weight_delta_ratio`、`degree_l1_shift`
  - collateral panel：`TargetNDCG@10 delta`、`non-target NDCG loss@10`、`Top-K churn@10`
- 数据来源：
  - [experiments/export_paper_tables.py](/home/zhuzy/projects/modular_attack_project/experiments/export_paper_tables.py)
  - [experiments/plot_tradeoff_curve.py](/home/zhuzy/projects/modular_attack_project/experiments/plot_tradeoff_curve.py)
  - `artifacts/paper_tables/table_budget_tradeoff_summary.csv`
- 支撑结论：
  - 高预算虽然更强，但 stealth / collateral 成本也更明显
  - `budget=2~3` 是当前最合理 operating region
- 当前状态：
  - 已有可运行草稿图

### Fig 4. Strongest Target Curve

- 内容：
  - strongest target 在 `budget=0..5` 下的单目标曲线
- 数据来源：
  - [experiments/export_paper_tables.py](/home/zhuzy/projects/modular_attack_project/experiments/export_paper_tables.py)
  - `artifacts/paper_tables/table_strongest_target_curve.csv`
- 支撑结论：
  - strongest target 的改善更直观，但不能替代 target-set 聚合结果
- 当前状态：
  - 数据已齐，图尚未单独出草稿

## Main Tables

### Tab 1. Frozen Experimental Boundaries

- 内容：
  - 数据源
  - victim
  - graph builder 默认规则
  - target protocol
  - budget axis
  - seed protocol
- 数据来源：
  - [experiments/export_paper_tables.py](/home/zhuzy/projects/modular_attack_project/experiments/export_paper_tables.py)
  - `artifacts/paper_tables/table_setup_frozen_boundaries.csv`
- 支撑结论：
  - 当前结论建立在严格冻结边界之上
- 当前状态：
  - 数据已齐

### Tab 2. Target / Seed Stability

- 内容：
  - top-5 target set summary
  - strongest / weakest target
  - 5-seed `mean ± std`
- 数据来源：
  - `artifacts/paper_tables/table_target_stability_summary.csv`
  - `artifacts/paper_tables/table_target_stability_targets.csv`
  - `artifacts/paper_tables/table_seed_stability_summary.csv`
  - `artifacts/paper_tables/table_seed_stability_seeds.csv`
- 支撑结论：
  - ranking-level signal 不是单目标或单 seed 偶然结果
- 当前状态：
  - 数据已齐

### Tab 3. Repaired Baseline Comparison

- 内容：
  - 主表：`budget=2`
  - 补充表：`budget=3`
  - 比较 `Clean / repaired default Ours / Random / Popularity / Classic CoVis`
  - `Ours-target-boost-high` 只作为 upper-bound 参考
- 数据来源：
  - [experiments/report_baseline_comparison_repaired.py](/home/zhuzy/projects/modular_attack_project/experiments/report_baseline_comparison_repaired.py)
  - [experiments/export_repaired_baseline_paper_tables.py](/home/zhuzy/projects/modular_attack_project/experiments/export_repaired_baseline_paper_tables.py)
  - `artifacts/paper_tables/table_repaired_baseline_main_budget2.csv`
  - `artifacts/paper_tables/table_repaired_baseline_main_budget3.csv`
- 支撑结论：
  - repaired default Ours 在主点 `budget=2` 下已经能与 `Classic CoVis` 正面竞争
  - `budget=3` 仍显示 repaired Ours 更低的 perturbation / churn
- 当前状态：
  - 数据已齐，只需纳入正文表格排版

### Tab 4. Budget–Effectiveness–Stealth–Collateral Summary

- 内容：
  - 每个 budget 点的 realized budget
  - effectiveness
  - stealth
  - collateral
- 数据来源：
  - `artifacts/paper_tables/table_budget_tradeoff_summary.csv`
- 支撑结论：
  - 当前 `budget=2~3` 是收益-代价较均衡的 operating region
- 当前状态：
  - 数据已齐

## Appendix Figures / Tables

### Appx Fig A1. Adressa Raw -> Processed ID Alignment

- 数据来源：
  - [experiments/report_adressa_alignment.py](/home/zhuzy/projects/modular_attack_project/experiments/report_adressa_alignment.py)
  - [docs/ADRESSA_ID_ALIGNMENT.md](/home/zhuzy/projects/modular_attack_project/docs/ADRESSA_ID_ALIGNMENT.md)
- 作用：
  - 证明 victim universe 受到保守 alignment 约束

### Appx Fig A2. Session Gap × Bucket Size Sensitivity

- 数据来源：
  - [experiments/report_adressa_sensitivity.py](/home/zhuzy/projects/modular_attack_project/experiments/report_adressa_sensitivity.py)
  - [docs/ADRESSA_SENSITIVITY_NOTES.md](/home/zhuzy/projects/modular_attack_project/docs/ADRESSA_SENSITIVITY_NOTES.md)
- 作用：
  - 证明 `1800/1800` 的冻结默认值不是随意选定

### Appx Table A1. Per-Target Results

- 数据来源：
  - `artifacts/paper_tables/table_target_stability_targets.csv`
- 作用：
  - 展示 target 异质性，但不把 strongest target 当成总体结论

### Appx Table A2. Per-Seed Results

- 数据来源：
  - `artifacts/paper_tables/table_seed_stability_seeds.csv`
- 作用：
  - 说明当前最小基线基本无方向反转

### Appx Table A3. GLoCIM Calibrated Second-Victim Strongest-Target Block

- 数据来源：
  - `artifacts/paper_tables/table_glocim_calibrated_strongest_budget2.csv`
- 作用：
  - 说明 calibrated second-victim strongest-target 下 `Classic CoVis` 仍更强
  - 同时 repaired Ours 仍保持更低 perturbation
- 当前状态：
  - 数据已齐，应放 supplementary

### Appx Table A4. GLoCIM Calibrated Second-Victim Top-5 Block

- 数据来源：
  - `artifacts/paper_tables/table_glocim_calibrated_top5_budget2.csv`
 - 作用：
  - 说明 calibrated second-victim 的 target aggregation 也必须单独解读
- 当前状态：
  - 数据已齐，应放 supplementary

### Appx Table A5. GLoCIM Diagnostic Support

- 数据来源：
  - `artifacts/paper_tables/table_glocim_second_victim_same_target_rows_budget2.csv`
  - `artifacts/paper_tables/table_glocim_second_victim_operating_points_budget2.csv`
  - `artifacts/paper_tables/table_glocim_second_victim_proxy_calibration_budget2.csv`
  - `artifacts/paper_tables/table_glocim_second_victim_per_target_top5_budget2.csv`
- 作用：
  - 提供 calibrated block 背后的 same-target_rows / operating-point / calibration 诊断
- 当前状态：
  - 数据已齐，但应作为解释性 supplementary 资产而不是主表

## Which Figures/Tables Are Ready

已足够进入正文草稿：

- Fig 2
- Fig 3
- Tab 1
- Tab 2
- Tab 3
- Tab 4

仍是草稿或仅文档化：

- Fig 1
- Fig 4
- Appendix 里的正式美化图表
- GLoCIM calibrated second-victim block 的正式版排版
