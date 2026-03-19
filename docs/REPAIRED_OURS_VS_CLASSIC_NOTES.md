# Repaired Ours Vs Classic Notes

本文档只回答一个问题：

- 修正过 target reinforcement 之后，Ours 是否只在 `budget = 3` 单点接近 `Classic CoVis`，
  还是在 `budget = 0..5` 的预算范围里都具备可竞争性？

## Frozen Setting

- dataset: `Adressa`
- victim: minimal co-vis baseline
- graph builder: `fixed_window`
- `bucket_size = 1800`
- `session_gap_seconds = 1800`
- target set: current `top-5` protocol
- `K = 10`

## Compared Methods

当前正式解读优先看：

- `Ours-target-boost-low`
- `Ours-target-boost-high`
- `Classic CoVis`

其中：

- `Ours-target-boost-low` 是当前默认 Ours
- `Ours-target-boost-high` 只作为 upper-bound 参考
- `Ours-current` 与 `Ours-target-boost-mid` 只保留为诊断参照，不再作为主结果口径

## Budget Axis

- `sequence_repeats_per_anchor = 0, 1, 2, 3, 4, 5`

## What This Diagnosis Should Decide

1. `boost-low` 是否足够替代当前默认 Ours
2. `boost-high` 是否应该只被视为 target-side upper bound
3. 修正后的 Ours 是否已经可以被描述成一个真正可竞争的 structured attack，而不只是保守 trade-off 版本

## Reading Rule

- 如果 `boost-low` 在多个预算点都接近 `Classic CoVis`，并且保持明显更低的 `churn / changed_edge_ratio`，
  那它就是更自然的默认主方法设置。
- 如果只有 `boost-high` 能接近甚至超过 `Classic CoVis`，但 collateral 明显更差，
  那么 `boost-high` 更适合作为 upper-bound 参考，而不是默认设置。

## Observed Findings

正式结果输出位于：

- `artifacts/diagnostics/repaired_ours_vs_classic_budget_curve.json`
- `artifacts/diagnostics/repaired_ours_vs_classic_budget_curve_methods.csv`
- `artifacts/diagnostics/repaired_ours_vs_classic_budget_curve_gaps.csv`
- `artifacts/diagnostics/repaired_ours_budget3_operating_points.csv`

### Budget = 1

- `boost-low` 还未明显区别于 `Ours-current`
- `boost-high` 已把 `target_rows` 从 `2` 提到 `3`
- 但 `Classic CoVis` 的 target gain 仍略高

### Budget = 2

- `Ours-target-boost-low` 和 `Ours-target-boost-high` 都已经超过 `Classic CoVis`
  的 target 指标
- 同时仍保留明显更低的：
  - `churn@10`
  - `changed_edge_ratio`
- 这也是为什么当前主结果表把 `budget=2` 固定为主比较点

### Budget = 3

- `boost-low` 已非常接近 `Classic CoVis`
- `boost-high` 在 target 指标上略微超过 `Classic CoVis`
- 但 `boost-high` 的 `Delta OverallNDCG@10` 和 `non-target Delta NDCG@10`
  比 `Classic CoVis` 更差
- 因此 `budget=3` 更适合作为 repaired Ours 的补充点，而不是新的主点

### Budget = 4..5

- 三个 boost 版都会收敛到 `target_rows = 9`
- `Classic CoVis` 继续增长到 `12 / 15`
- 因此高预算段 `Classic CoVis` 再次明显领先

## Practical Conclusion

这组曲线不支持下面这种说法：

- 修正后的 Ours 在所有预算点都超过 `Classic CoVis`

它支持的是下面这组当前正式口径：

- 默认 Ours 现在应固定为 `Ours-target-boost-low`
- `budget=2` 是 repaired Ours 当前最强、最干净的主比较点
- `budget=3` 作为补充点，仍能显示 repaired Ours 更低的 perturbation / churn
- `Ours-target-boost-high` 只适合作为 upper-bound
- 高预算段由于 target retention 上限饱和，repaired Ours 还不能长期压住 `Classic CoVis`
