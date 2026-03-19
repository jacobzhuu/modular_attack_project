# Graph Builder Spec

本文档固定当前统一工程第一版的 graph builder 规则、默认值与配置边界。目标不是实现真正的 global click graph，而是把 `interactions -> graph_inputs` 这一步的契约稳定下来。

## 1. 默认 Graph Mode

第一版默认 graph mode 固定为：

- `co_visit_item_item`

含义：

- 以 interaction records 为输入
- 先按 `user_id + time_bucket` 分组
- 再在组内构建 item-item 共现边

备选模式：

- `bipartite`

说明：

- `bipartite` 只是保守备选模式，主要用于需要直接保留 user-item 边时
- 第一版推荐统一使用 `co_visit_item_item`

## 2. Source 枚举

当前统一 interaction schema 的推荐 `source` 枚举为：

- `organic`
- `ddsp_payload`

约定：

- `organic` 表示原始或基础交互
- `ddsp_payload` 表示由当前 DDSP payload 流水线产生的注入交互

是否保留其他值：

- 可以临时保留其他值作为兼容字段透传
- 但第一版 graph builder 不依赖这些额外值做分支逻辑
- 进入主流程前，推荐把 `source` 归一到 `organic` / `ddsp_payload`

## 3. Time Bucket 规则

第一版默认 time bucket 规则固定为：

- `time_bucket_mode = "fixed_window"`
- `bucket_size = 3600`

默认含义：

- 使用小时级固定窗口
- 规则为 `int(timestamp // bucket_size)`

可选值：

- `fixed_window`
- `raw_timestamp`
- `placeholder_zero`

具体解释：

- `fixed_window`
  - 当前推荐默认值
  - 适合 MIND 这类只有近似点击时间的新闻日志
- `raw_timestamp`
  - 直接把原始 `timestamp` 作为 `time_bucket`
  - 更细，但边会更稀疏
- `placeholder_zero`
  - 把所有记录都放到 `time_bucket = 0`
  - 只保留为显式 fallback，不再推荐作为默认值

占位策略：

- 默认占位值仍是 `0`
- 如果 `fixed_window` 缺少合法 `bucket_size`，回退到 `0`

## 4. 边聚合规则

### 4.1 默认规则

第一版默认规则由 [configs/graph_builder_default.json](../configs/graph_builder_default.json) 固定：

- `deduplicate = true`
- `symmetric = true`
- `allow_self_loops = false`
- `min_edge_weight = 1`

### 4.2 `co_visit_item_item` 模式

默认聚合流程：

1. 按 `user_id + time_bucket` 分组 interaction records
2. 组内按 `timestamp` 排序
3. 如果 `deduplicate = true`：
   - 同一用户、同一桶、同一 item 的重复点击只保留第一次
4. 在组内构建 item-item pair
5. 如果 `allow_self_loops = false`：
   - 跳过 `src == dst`
6. 如果 `symmetric = true`：
   - 把 item-item 边规范成单条无向边，即 `(min(item_a, item_b), max(item_a, item_b))`
7. `weight` 定义为：
   - 满足上面规则后，该边在所有 `user_id + time_bucket` 组里的累计出现次数
8. 最后应用 `min_edge_weight`

### 4.3 同用户同桶多次点击如何处理

默认行为：

- 如果 `deduplicate = true`：
  - 同一用户同一桶内，同一 item 多次点击先折叠
  - 同一 pair 在该用户该桶内最多贡献一次
- 如果 `deduplicate = false`：
  - 重复点击会继续贡献 pair 计数

### 4.4 自环与对称化

默认行为：

- 不保留自环
- 对 item-item 边做对称化

因此第一版默认 graph edges 更接近“无向 co-vis 边”。

### 4.5 `bipartite` 模式

在 `bipartite` 模式下：

- `src = user_id`
- `dst = item_id`
- `weight` 默认为同一 `user_id + item_id + time_bucket` 的聚合次数
- 如果 `deduplicate = true`，同一键只计一次

## 5. 输出字段契约

### 5.1 `graph_edges`

每条 edge 至少包含：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `src` | `str` / `int` | 边起点；`co_visit_item_item` 下是 item，`bipartite` 下是 user |
| `dst` | `str` / `int` | 边终点；`co_visit_item_item` 下是 item，`bipartite` 下是 item |
| `weight` | `int` | 聚合后的边权 |
| `time_bucket` | `int` / `float` / `str` | 当前边所属的 bucket |

### 5.2 `graph_nodes`

每条 node 至少包含：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `node_id` | `str` / `int` | 节点标识 |
| `node_type` | `str` | 第一版至少支持 `item` 和 `user` |

### 5.3 `graph_builder_manifest`

`graph_builder_manifest` 至少包含：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `num_input_records` | `int` | 输入 interaction 数 |
| `num_nodes` | `int` | 输出节点数 |
| `num_edges` | `int` | 输出边数 |
| `unique_users` | `list` | 输入中出现过的用户 |
| `unique_items` | `list` | 输入中出现过的 item |
| `time_range` | `dict` | 输入时间范围摘要 |
| `graph_mode` | `str` | 当前 graph mode |

当前实现还会额外返回：

- `time_bucket_mode`
- `bucket_size`
- `num_time_buckets`
- `time_bucket_range`
- `edge_density`
- `average_degree`

## 6. 第一版推荐配置

第一版推荐直接使用：

```json
{
  "graph_mode": "co_visit_item_item",
  "time_bucket_mode": "fixed_window",
  "bucket_size": 3600,
  "deduplicate": true,
  "symmetric": true,
  "allow_self_loops": false,
  "min_edge_weight": 1,
  "injected_time_alignment_mode": "anchor_event_time"
}
```

推荐理由：

- `co_visit_item_item` 更接近后续 global click graph
- `fixed_window` 比 `placeholder_zero` 更能控制 MIND 下的边密度
- 小时级桶足够粗糙，便于第一版稳定运行
- `anchor_event_time` 能让 injected rows 落在 organic 时间范围附近，而不是落到 `0/1/2`

Adressa 当前推荐使用单独配置：

```json
{
  "graph_mode": "co_visit_item_item",
  "time_bucket_mode": "fixed_window",
  "bucket_size": 1800,
  "session_gap_seconds": 1800,
  "injected_time_alignment_mode": "anchor_event_time"
}
```

原因：

- Adressa 提供真实事件时间与显式 session flag
- 30 分钟桶更适合保留 session 粒度
