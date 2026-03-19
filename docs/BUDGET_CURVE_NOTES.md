# Budget Curve Notes

本文档固定当前第一版 budget curve 的边界。目标不是做大规模超参扫描，而是在已经冻结的 `Adressa + minimal victim baseline` 上，验证 ranking-level gain 是否会随着攻击预算增强而提高。

## 固定不变的部分

- 数据源：`Adressa`
- victim：minimal item-based co-vis baseline
- `time_bucket_mode = fixed_window`
- `bucket_size = 1800`
- `session_gap_seconds = 1800`
- target set：当前 `top-5` target 选择协议
- seed：默认 `0`

## 预算轴

当前只保留一条预算轴：

- `sequence_repeats_per_anchor`

定义：

- 对每个 anchor 生成多少组 placeholder sequence triplets
- 每组 triplet 固定包含 `anchor / target / filler` 三条记录

因此：

- planned budget 是 `sequence_repeats_per_anchor`
- realized budget 以实际输出为准，至少包括：
  - `payload_records`
  - `injected_interactions`
  - `num_target_records`
  - `changed_edge_keys`
  - `total_edge_weight_delta`

默认预算点：

- `0, 1, 2, 3, 4, 5`

其中：

- `0` 表示 clean graph，作为零预算参考点
- `1` 对应当前默认强度附近
- `5` 仍然保持在当前最小 pipeline 可控范围内，不需要改 graph builder 或 victim

## 读图方式

top-5 target set 的聚合曲线至少看：

- mean `TargetHR@10` delta
- mean `TargetNDCG@10` delta
- mean `OverallNDCG@10` delta
- mean `AverageTargetRank` delta
- `TargetHR@10` 提升为正的 target 比例
- `TargetNDCG@10` 提升为正的 target 比例

另外保留 strongest target 的单目标曲线作为补充。

## 当前解释口径

如果预算点增加时：

- `TargetHR@10` 和 `TargetNDCG@10` 基本单调上升
- `OverallNDCG@10` 仍然只发生小幅变化

那么这条曲线就已经足够支撑论文第一版主图。

如果更高预算开始出现：

- gain 增长变慢
- `OverallNDCG@10` 的负向扰动变大

则可以把这个区间解释为：

- diminishing returns
- collateral 开始增大

## 下一步

在当前单 victim 已经完成 target / seed 稳定性之后，更适合先扩的是：

- 预算曲线之后的更细 stealth / collateral 指标

而不是马上扩第二个 victim。原因是第二个 victim 会同时引入新的模型差异，先补 collateral 更能强化当前主线的可解释性。
