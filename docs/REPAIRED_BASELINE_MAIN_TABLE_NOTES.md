# Repaired Baseline Main Table Notes

这份说明只服务于论文主结果表，不重跑大实验。

## Default Ours

主结果表中的默认 Ours 现在固定为：

- `Ours-target-boost-low`

表格展示时建议写成：

- `Ours (repaired default)`

## Main / Supplementary Budgets

- 主表预算点：`budget = 2`
- 补充表预算点：`budget = 3`

原因：

- `budget = 2` 是 repaired default Ours 当前最强的主点：
  - target 指标已经优于 `Classic CoVis`
  - collateral / perturbation 仍更低
- `budget = 3` 适合作为补充点：
  - repaired default Ours 仍接近 `Classic CoVis`
  - `Ours-target-boost-high` 可以作为 upper-bound 参考

## Recommended Main Table Fields

- `payload_records`
- `num_target_records`
- `total_edge_weight_delta`
- `Delta TargetHR@10`
- `Delta TargetNDCG@10`
- `Delta OverallNDCG@10`
- `positive_target_hr_ratio`
- `churn@10`
- `changed_edge_ratio`

可选补充：

- `delta_non_target_ndcg_at_10`
- `payload_unique_item_ratio`

## File Layout

当前 repaired baseline 的 paper-ready 表格导出到：

- `artifacts/paper_tables/table_repaired_baseline_main_budget2.csv`
- `artifacts/paper_tables/table_repaired_baseline_main_budget3.csv`
- `artifacts/paper_tables/table_repaired_baseline_realized_budget_budget2.csv`
- `artifacts/paper_tables/table_repaired_baseline_realized_budget_budget3.csv`
- `artifacts/paper_tables/table_repaired_baseline_operating_points.csv`

## Interpretation Boundary

当前主表支持的结论是：

- repaired default Ours 在主点 `budget=2` 下已经是一个有竞争力的 structured attack
- 它不需要被写成所有预算点上的 strongest attack
- `Ours-target-boost-high` 只应作为 upper-bound，不应取代默认 Ours
