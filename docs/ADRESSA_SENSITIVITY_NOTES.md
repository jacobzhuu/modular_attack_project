# Adressa Sensitivity Notes

本文档记录当前 `fixed_window` 主线下，Adressa 输入边界的轻量敏感性扫描结论。目标不是比较攻击效果，而是冻结 `session_gap_seconds` 与 `bucket_size` 的默认值。

## 1. 扫描范围

当前默认扫描范围为：

- 数据源：`data/adressa/raw/one_week`
- `max_raw_files = 2`
- `max_events = 40000`

扫描参数：

- `session_gap_seconds ∈ {900, 1800, 3600}`
- `bucket_size ∈ {900, 1800, 3600}`

固定主线：

- `graph_mode = co_visit_item_item`
- `time_bucket_mode = fixed_window`
- `alignment_mode = heuristic`
- 不接 victim training

## 2. 关键统计表

| session_gap | bucket_size | num_sessions | num_edges | num_time_buckets | edge_density | average_degree | bridge | timing | alignment | payload |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 900 | 900 | 7677 | 709 | 3 | 0.028643 | 6.358744 | 3 | 3 | 3 | 9 |
| 900 | 1800 | 7677 | 664 | 2 | 0.026825 | 5.955157 | 3 | 3 | 3 | 9 |
| 900 | 3600 | 7677 | 592 | 1 | 0.023916 | 5.309417 | 3 | 3 | 3 | 9 |
| 1800 | 900 | 7630 | 709 | 3 | 0.028643 | 6.358744 | 3 | 3 | 3 | 9 |
| 1800 | 1800 | 7630 | 664 | 2 | 0.026825 | 5.955157 | 3 | 3 | 3 | 9 |
| 1800 | 3600 | 7630 | 592 | 1 | 0.023916 | 5.309417 | 3 | 3 | 3 | 9 |
| 3600 | 900 | 7629 | 709 | 3 | 0.028643 | 6.358744 | 3 | 3 | 3 | 9 |
| 3600 | 1800 | 7629 | 664 | 2 | 0.026825 | 5.955157 | 3 | 3 | 3 | 9 |
| 3600 | 3600 | 7629 | 592 | 1 | 0.023916 | 5.309417 | 3 | 3 | 3 | 9 |

补充说明：

- `organic_time_range = 1483225202 -> 1483227388`
- `merged_time_range = 1483225202 -> 1483227390`
- 当前 sample 下，bridge/timing/alignment/payload 数量在 9 组组合中保持稳定

## 3. 结果解读

### 3.1 `bucket_size = 3600`

表现：

- `num_time_buckets = 1`
- `num_edges = 592`

结论：

- 会把当前 sample 的时间结构压到单桶
- 对 Adressa 这种有真实 event time 的日志来说，时间结构被压得过粗
- 不推荐作为主线默认值

### 3.2 `bucket_size = 900`

表现：

- `num_time_buckets = 3`
- `num_edges = 709`
- `edge_density = 0.028643`

结论：

- 比 1800 更细，能保留更多时间差异
- 但第一版主线下，这种更细粒度并没有带来新的稳定结构收益
- 反而更容易把当前 fixed-window 路线推向“过细分桶”

### 3.3 `bucket_size = 1800`

表现：

- `num_time_buckets = 2`
- `num_edges = 664`
- `edge_density = 0.026825`

结论：

- 保留了比 3600 更明确的时间分离
- 又没有像 900 那样继续把时间桶细化
- 是当前 fixed-window 主线下最稳的中间值

## 4. Session Gap 的影响

当前 sample 下：

- `900 -> 7677 sessions`
- `1800 -> 7630 sessions`
- `3600 -> 7629 sessions`

结论：

- `session_gap_seconds` 会影响 session 计数
- 但在当前 graph builder 仍以 `user_id + time_bucket` 为主的情况下，图结构变化很小
- 也就是说：当前阶段主导图边界的主要是 `bucket_size`，不是 `session_gap_seconds`

## 5. 冻结建议

当前建议把 Adressa 主线默认值冻结为：

- `session_gap_seconds = 1800`
- `bucket_size = 1800`
- `time_bucket_mode = fixed_window`

理由：

- `1800/1800` 是当前扫描里的最稳中间值
- 不会像 `3600` 一样把时间压成单桶
- 也不需要像 `900` 一样把时间结构切得更细
- `session_gap_seconds = 1800` 还能与当前 `anchor_event_time` 和轻量 session 规则保持一致

## 6. 当前阶段的结论

对下一步最小 victim baseline 来说，当前输入边界已经基本足够冻结：

- graph builder 主线继续保持 `fixed_window`
- Adressa 默认值固定为 `1800/1800`
- 不需要现在就引入 session-aware graph builder

后续如果要继续改，只能作为第二阶段增强项，而不是这条主线上的继续漂移
