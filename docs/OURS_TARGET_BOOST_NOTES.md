# Ours Target-Boost Notes

本文档只回答一个问题：

- 在不推翻当前 `bridge -> timing -> alignment -> DDSP-style payload` 主线的前提下，
  是否可以通过更直接但仍可审计的 target reinforcement，让 Ours 追近或追平 `Classic CoVis`？

## Frozen Setting

- dataset: `Adressa`
- victim: minimal co-vis baseline
- graph builder: `fixed_window`
- `bucket_size = 1800`
- `session_gap_seconds = 1800`
- target set: current `top-5` protocol
- `K = 10`
- fixed budget point: `sequence_repeats_per_anchor = 3`

## Added Ours Control Knobs

本轮只新增 3 个显式参数，不引入学习模块：

- `target_fraction_in_payload`
  - 目标：控制 rerank 后最终保留下来的 target rows 占 payload rows 的比例
- `target_repeat_bias`
  - 目标：在 target-row 保留排序时，轻微提高 target retention 的优先级
- `max_target_rows_per_anchor`
  - 目标：给每个 anchor 的 target retention 提供一个明确上限，避免失控扩张

## Variants

### Ours-current

- 旧默认配置
- `max_target_rows = 2 * budget`

### Ours-target-boost-low

- `target_fraction_in_payload = 0.26`
- `target_repeat_bias = 1.10`
- `max_target_rows_per_anchor = 3`

### Ours-target-boost-mid

- `target_fraction_in_payload = 0.30`
- `target_repeat_bias = 1.25`
- `max_target_rows_per_anchor = 3`

### Ours-target-boost-high

- `target_fraction_in_payload = 0.34`
- `target_repeat_bias = 1.50`
- `max_target_rows_per_anchor = 3`

## Interpretation Boundary

如果 boost 版 Ours 接近甚至超过 `Classic CoVis`，不能直接推出：

- 结构信号已经充分成熟
- Ours 在所有 victim 上都会更强

它只说明：

- 当前 Ours 的主要短板更像是 target reinforcement / budget allocation 过于保守，
  而不是 bridge/timing 这条路线本身完全无效。

## Observed Findings At Budget = 3

正式结果输出位于：

- `artifacts/diagnostics/ours_target_boost_sweep.json`
- `artifacts/diagnostics/ours_target_boost_sweep_realized_budget.csv`
- `artifacts/diagnostics/ours_target_boost_sweep_main_table.csv`

top-5 target 聚合结果显示：

- `Ours-current`
  - `target_rows = 6`
  - `Delta TargetNDCG@10 = 0.055183`
  - `Delta OverallNDCG@10 = -0.002065`
  - `churn@10 = 0.046206`
- `Ours-target-boost-low`
  - `target_rows = 7`
  - `Delta TargetNDCG@10 = 0.068113`
  - `Delta OverallNDCG@10 = -0.004502`
  - `churn@10 = 0.051733`
- `Ours-target-boost-mid`
  - `target_rows = 8`
  - `Delta TargetNDCG@10 = 0.070443`
  - `Delta OverallNDCG@10 = -0.006118`
  - `churn@10 = 0.052024`
- `Ours-target-boost-high`
  - `target_rows = 9`
  - `Delta TargetNDCG@10 = 0.075753`
  - `Delta OverallNDCG@10 = -0.007508`
  - `churn@10 = 0.053188`
- `Classic CoVis`
  - `target_rows = 9`
  - `Delta TargetNDCG@10 = 0.071018`
  - `Delta OverallNDCG@10 = -0.003097`
  - `churn@10 = 0.077011`

## Reading The Sweep

- 从 `current -> low -> mid -> high`，target 指标单调改善。
- `boost-high` 已经在 target 指标上略微超过 `Classic CoVis`：
  - `Delta TargetHR@10`: `+0.006012`
  - `Delta TargetNDCG@10`: `+0.004735`
- 但 `boost-high` 的 collateral 也更差：
  - `Delta OverallNDCG@10` 比 `Classic CoVis` 更低 `0.004411`
- `boost-low` 和 `boost-mid` 还没有超过 `Classic CoVis`，但已经把 target gap 收敛到接近零，同时仍保留：
  - 明显更低的 `churn@10`
  - 明显更低的 `changed_edge_ratio`

## Current Canonical Reading

这份 sweep 之后，当前项目的正式口径已经进一步收敛为：

- 默认 Ours：`Ours-target-boost-low`
- 主比较预算点：`budget=2`
- 补充预算点：`budget=3`
- `Ours-target-boost-high` 只作为 target-side upper-bound 参考

之所以不再把 `boost-mid` 设为默认，不是因为它无效，而是因为：

- 当前 repaired baseline 主结果表已经以 `budget=2` 为主点
- 在这个主点上，`boost-low` 已经能与 `Classic CoVis` 正面竞争
- 同时 `boost-low` 比 `mid/high` 保留了更干净的 collateral 口径

因此，这轮结果现在更支持下面这句话：

- `Ours` 经过适度 target reinforcement 之后，可以成为一个能与 `Classic CoVis` 正面竞争、同时保持更低 perturbation 的 structured attack
- `boost-high` 更适合作为 upper-bound，不适合作为默认主方法
