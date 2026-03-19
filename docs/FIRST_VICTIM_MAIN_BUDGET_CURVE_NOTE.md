# First-Victim Main Budget Curve Note

更新时间：2026-03-13

这条资产的定位只有一个：

- 为 main victim 的 main comparison 补一条 `budget=1,2,3,4,5` 的趋势曲线

它的作用边界也只有四点：

- 它强化 main-victim trend analysis
- 它补充现有 `budget=2/3` 的 frozen comparison block
- 它不改 frozen mainline protocol
- 它不替代 formal one-factor ablation，也不改变 second-victim positioning

## Frozen protocol

这条 budget curve 继续沿用当前 frozen first-victim protocol：

- dataset：`Adressa`
- victim：`stronger_academic_co_visitation_recommender`
- selection/evaluation split：与当前 frozen mainline 保持一致
- target set：当前 frozen first-victim target set
- `K = 10`
- shared seeds：`[0, 1, 2, 3, 4]`
- budget axis：`sequence_repeats_per_anchor`

## Budget alignment note

这条资产不重新定义 budget。

- headline operating point 仍然是 `budget=2`
- supplementary operating point 仍然是 `budget=3`
- 新增的 `budget=1` 和 `budget=4/5` 只用于补齐低预算与高预算趋势
- budget 对齐口径继续按当前项目冻结的 injected interaction budget logic 审计，并在导出表里显式保留 `injected_interactions`

## Method scope

主曲线默认只保留少量关键方法：

- `Classic co-visitation injection`
- `DDSP-full-beam`
- `Ours-target-boost-low`
- `Ours-target-boost-high`

`DDSP-lite` 只作为可选补充，不作为默认 headline 曲线线条。

## Non-goals

这轮不做下面这些事：

- 不扩 second victim
- 不做 formal ablation
- 不引入新 baseline 或新方法
- 不修改 Ours headline 参数
- 不改 DDSP official/runtime gate
