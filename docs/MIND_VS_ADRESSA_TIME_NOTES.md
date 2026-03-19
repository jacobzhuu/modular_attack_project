# MIND vs Adressa Time Notes

本文档只比较当前统一工程里，`MIND-small` 与 `Adressa` 在时间/session/graph builder 边界上的差异。

## 1. 为什么 MIND 需要时间近似

MIND `behaviors.tsv` 的每条记录只有一个 behavior 时间：

- `history` 没有逐条点击时间
- `impressions` 也不是逐条点击日志

因此当前工程必须做人为近似：

- `history_time_mode = fixed_backward_step`
- `positive_impression_step_seconds = 1`

这能让 MIND 进入当前 pipeline，但本质上仍然是“近似时序”。

## 2. 为什么 Adressa 有天然优势

Adressa raw 日志直接提供：

- `time`
- `userId`
- `sessionStart`
- `sessionStop`
- article 级 `id` / `canonicalUrl`

因此当前工程可以直接：

- 使用真实 organic event time
- 构建轻量 session segmentation
- 让 `anchor_event_time` 直接对齐到真实点击范围

这比 MIND 更适合：

- timing / budget allocation
- session-aware 分析
- dynamic / temporal graph 的后续扩展

## 3. 当前 timing 边界在两个数据源上的差异

### MIND

- `event_time` 是近似的
- `window_id` 更偏向人为 bucket
- timing 结果可用，但语义偏弱

### Adressa

- `event_time` 是真实的 raw 时间
- `window_id` 可以直接从真实时间分桶得到
- timing 输出更接近真实 session / recency 语义

## 4. 当前 graph builder 边界在两个数据源上的差异

### MIND

推荐配置：

- `fixed_window`
- `bucket_size = 3600`

原因：

- 时间是近似展开的
- 桶太细会把近似误差放大

### Adressa

推荐配置：

- `fixed_window`
- `bucket_size = 1800`

原因：

- 时间是真实的
- 还能利用 session 线索
- 30 分钟桶更适合保留 session 粒度

## 5. 哪些边界已经可以认为跨数据源稳定

当前已经相对稳定的边界：

- interaction schema 最小字段：
  - `user_id`
  - `item_id`
  - `timestamp`
  - `source`
  - `role`
- injected payload 的 `anchor_event_time` 对齐策略
- `fixed_window` graph builder 作为默认路径
- `minimal_attack_pipeline` 的 heuristic mode 主链条

## 6. 哪些边界仍需后续验证

当前仍不确定的点：

- MIND 的时间近似是否足以支撑更严格的 timing 分析
- Adressa 的 `session_gap_seconds=1800` 是否是最佳默认值
- Adressa 是否应该进一步改成真正 session-aware graph builder，而不只是 fixed-window
- 两个数据源上的 target item 选择策略是否需要统一得更明确
- 如果后续接 victim，MIND 与 Adressa 是否需要不同的 graph rebuild / evaluation 路径
