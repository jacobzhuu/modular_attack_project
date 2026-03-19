# Baseline Comparison Notes

本文档记录的是旧版 baseline comparison 的第一轮固定预算比较。

- 它对应的历史口径是：`Ours-current + budget=3`
- 它保留的价值主要是：解释最早一轮 `Random / Popularity / Classic CoVis` 公平比较是怎么搭起来的

当前正式口径已经切换到：

- [docs/REPAIRED_BASELINE_COMPARISON_NOTES.md](/home/zhuzy/projects/modular_attack_project/docs/REPAIRED_BASELINE_COMPARISON_NOTES.md)
- 默认 Ours：`Ours-target-boost-low`
- 主表预算点：`budget=2`
- 补充表预算点：`budget=3`

## 固定设置

- 数据源：`Adressa`
- victim：minimal item-based co-vis baseline
- graph builder：`fixed_window`
- `bucket_size = 1800`
- `session_gap_seconds = 1800`
- target set：当前 `top-5` target 协议
- victim scoring：固定不变
- `K = 10`
- 历史主比较预算点：`budget = 3`

## 方法定义

### Clean / budget=0

- 不注入
- 直接用 clean graph
- 零预算参考行

### Ours

- 这里指的是旧默认设置 `Ours-current`
- 当前主结果表已经不再使用这一版本

- 当前冻结主线：
  - bridge-aware structure modeling
  - timing allocation
  - heuristic alignment
  - DDSP-style objective / sequence / rerank / writer

### Random injection

- anchor 和 filler 从 uniquely matched raw item universe 中随机采样
- 不用 bridge
- 不用 timing
- 不用 graph-aware 选择
- 使用 5 个 seed，并报告 `mean ± std`

### Popularity-anchor injection

- anchor 取 clean organic popularity top items
- filler 取其后的 top popularity items
- 不用 bridge / timing / structural filtering

### Classic co-visitation injection

- anchor 取 clean victim graph 中与 target 共访问权重最高的 top items
- filler 使用简单 popularity fallback
- 不用 bridge-aware 选择
- 不用 timing-aware allocation
- 不用 DDSP objective / rerank

### DDSP-style sequence-only baseline

- 当前阶段未实现
- 原因：
  - 第一轮 baseline comparison 先优先完成 Random / Popularity / Classic CoVis 三条线
  - 避免在主表固化前继续引入新的实现变量

## 公平比较口径

这份旧版比较里，所有方法固定：

- 同一 target set
- 同一 victim
- 同一 graph builder 配置
- 同一 `K = 10`
- 同一历史主比较预算点 `budget = 3`

所有方法都显式报告 realized budget：

- `payload_records`
- `injected_interactions`
- `num_target_records`
- `changed_edge_keys`
- `total_edge_weight_delta`

如果 realized budget 不完全一致，不做静默对齐，而是在表里直接报告差异。

## 解释口径

主表优先看：

- `ΔTargetHR@10`
- `ΔTargetNDCG@10`
- `ΔOverallNDCG@10`
- `+HR ratio`
- `churn@10`

辅助看：

- `payload_records`
- `num_target_records`
- `edge_w_delta`
- `payload_unique_item_ratio`
- `edge_weight_delta_ratio`

## 当前最重要的问题

baseline comparison 的核心不只是问：

- Ours 是否比 Random / Popularity 强

更关键的是：

- Ours 相比 Classic CoVis 是否更强
- 如果更强，是否是在相近或更少 target rows 下实现的
- 如果不更强，当前主线是否仍然主要体现为“可解释一体化流程”，而非最强攻击

## 下一步判据

如果回看这一轮旧版比较，Classic CoVis 已经很强，下一步更适合：

- 给 Classic CoVis 也补 budget curve

而不是立刻扩第二个 victim。因为这一轮的核心价值，本来就是先把最强手工 baseline 的收益-代价曲线对齐。
