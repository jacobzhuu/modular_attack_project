# Target And Seed Stability

本文档只服务于当前 `Adressa + minimal victim baseline`。目标是回答两件事：

- 当前 ranking-level signal 是否只对单个 target 有效
- 当前 heuristic pipeline 在记录 seed 的情况下是否会出现方向反转

## 固定边界

本阶段不改变以下设定：

- victim 仍是 item-based co-vis ranking baseline
- `graph_mode` 不变
- `time_bucket_mode = fixed_window`
- `bucket_size = 1800`
- `session_gap_seconds = 1800`
- 不引入 `scorer_backed`
- 不扩第二个 victim
- 不做预算 sweep

## Target Set

当前 target set 的默认定义是 `top-5`。

每个 target 必须满足：

1. 来自 `uniquely matched processed ids`
2. 在 `valid` split 有正样本支持
3. clean validation `TargetHR@10 < 0.5`

排序方式保持与当前单 target 规则一致：

1. 先按 clean interaction frequency 降序
2. 再按 selection split positive support 降序
3. 最后按 `item_id`

默认 target stability 报告不使用 fallback target。

只有单 target 入口才保留 fallback 兜底逻辑；如果未来显式开启 fallback，才允许用未通过第 3 条的候选补齐 `N`。

## Seed Handling

当前 heuristic minimal pipeline 在冻结输入下本质上是 deterministic 的：

- bridge / timing / alignment / objective / sequence / rerank 都没有显式随机采样
- tie-break 采用稳定排序

因此 seed 在当前阶段的作用是：

- 显式记录复现实验条件
- 验证没有隐藏的方向反转

默认 seed 集合是：

- `0, 1, 2, 3, 4`

如果未来 payload generation 或 rerank 加入真实随机采样，这一组 seed 报告就会立刻变成真正的方差检查入口。

## 当前建议输出

target stability:

- 每个 target 的 clean / attacked `TargetHR@10`
- 每个 target 的 clean / attacked `TargetNDCG@10`
- 每个 target 的 clean / attacked `AverageTargetRank`
- 每个 target 的 clean / attacked `OverallNDCG@10`
- 汇总均值、中位数、正向比例、最强个案、最弱个案

seed stability:

- 每个 seed 的 clean / attacked 指标
- `mean ± std`
- 是否存在方向反转

## 论文位置

在当前工程状态下，这一组稳定性结果已经足够支撑“第一版小主表”，前提是表述保持克制：

- 单数据源：`Adressa`
- 单 victim：minimal co-vis baseline
- 单冻结配置：`1800/1800`
- 单攻击主线：heuristic minimal pipeline

这还不是最终论文主结果，但已经比单 target / 单 run 的 demo 强得多。

## 下一步

在 target / seed 稳定性补齐之后，更适合扩展的是：

- 预算曲线

而不是：

- 第二个 victim

原因是当前 baseline 的内部稳定性已经被验证，下一步最有信息量的是看 ranking-level gain 是否随着预算或 payload 强度呈现可解释变化；直接换第二个 victim 只会把“模型差异”这个新变量提前引入。
