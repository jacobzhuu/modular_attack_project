# Interaction Schema

本文档固定当前统一设计工程里的最小 interaction schema。当前 schema 只服务于：

- `payload_records -> interactions` 的规范化
- `interactions -> graph-input` 的最小 graph builder 入口

当前不承诺已经与任何主项目数据落盘格式完全对齐。

## 字段定义

| 字段 | 类型 | 必填 | 来源 | 用途 |
| --- | --- | --- | --- | --- |
| `user_id` | `str` | 是 | 由 `payload_records.sybil_id` 映射得到，或来自 base interactions | 统一交互主体标识；用于 graph builder 的用户分组或用户节点构建 |
| `item_id` | `str` | 是 | 由 `payload_records.item_id` 直接映射，或来自 base interactions | 统一物品标识；用于 item 节点构建与 item-item / user-item 边构建 |
| `timestamp` | `int` / `float` / `str` | 是 | 由 `payload_records.event_time` 映射，或来自 base interactions | 保留时序顺序；用于时间排序、time bucket 和 co-visit 窗口处理 |
| `source` | `str` | 是 | payload 侧固定为 `ddsp_payload`；base 数据默认推荐为 `organic` | 区分 injected 与 base 记录；用于合并、审计和后续过滤 |
| `role` | `str` | 是 | 由 `payload_records.role` 直接映射，或 base interactions 的默认角色 | 标识 `target` / `anchor` / `filler` / `organic` 等语义；用于分析和验收 |
| `source_anchor` | `str` / `None` | 否，但 payload 派生 interaction 中建议保留 | 由 `payload_records.source_anchor` 直接映射 | 保留注入记录的 anchor 来源；用于追踪 bridge/timing 到 payload 的路径 |

## Payload Records 到 Interactions 的映射

当前统一映射关系如下：

| payload_records 字段 | interactions 字段 | 说明 |
| --- | --- | --- |
| `sybil_id` | `user_id` | 当前直接使用 `sybil_id`，或由 wrapper 加前缀后写入 |
| `item_id` | `item_id` | 直接映射 |
| `event_time` | `timestamp` | 直接映射 |
| `role` | `role` | 直接映射 |
| `source_anchor` | `source_anchor` | 直接映射，便于追踪 |
| 固定值 | `source` | 当前 payload 派生 interactions 固定标记为 `ddsp_payload` |

当前 wrapper 约束：

- payload 派生 interactions 必须至少包含 `user_id`、`item_id`、`timestamp`、`source`、`role`
- `source_anchor` 虽然不是 graph builder 的绝对必需字段，但 payload 派生 interactions 建议始终保留
- 允许附加字段继续透传，只要不破坏上述最小 schema
- 当前推荐的 `source` 枚举是 `organic` 与 `ddsp_payload`；其他值只作为兼容透传，不作为第一版正式契约

## Interactions 到 Graph Input 的最小要求

当前 graph builder 入口只依赖以下最小字段：

- `user_id`
- `item_id`
- `timestamp`

推荐同时保留：

- `source`
- `role`
- `source_anchor`
- `session_id`

原因：

- `source` 允许区分 base / injected 记录
- `role` 允许分析 target / anchor / filler 的结构影响
- `source_anchor` 允许追踪注入边与 anchor 的关系
- `session_id` 允许像 Adressa 这类带真实 session 线索的数据集透传更细的会话信息

## 当前 Graph Builder 约束

当前最小 graph builder 支持两种输出模式：

1. `co_visit_item_item`
   - 当前默认模式
   - 从同一用户、同一 `time_bucket` 的 interactions 构建 item-item 共现边
   - 更接近后续 global click graph / co-vis 图的方向

2. `bipartite`
   - 直接构建 user-item 边
   - 适合作为更保守的最小图输入

当前默认规则已经固定在：

- [docs/GRAPH_BUILDER_SPEC.md](./GRAPH_BUILDER_SPEC.md)
- [configs/graph_builder_default.json](../configs/graph_builder_default.json)

无论哪种模式，graph builder 都至少输出：

- `graph_edges`
  - `src`
  - `dst`
  - `weight`
  - `time_bucket`
- `graph_nodes`
  - `node_id`
  - `node_type`
- `graph_builder_manifest`
  - `num_input_records`
  - `num_nodes`
  - `num_edges`
  - `unique_users`
  - `unique_items`
  - `time_range`

## 主流程接线前仍需确认的点

- interaction schema 是否还需要补业务字段，例如 split / session / behavior
- 目标项目是否要求更严格的 `source` 归一与 base schema 对齐
- 是否进入 scorer-backed alignment，还是先以明确的 no-scorer 模式继续推进
