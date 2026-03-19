# Adressa Integration

本文档描述当前项目如何把 `Adressa` 的真实日志接到现有的 `heuristic minimal pipeline`。

## 1. 当前接入范围

当前只做第一阶段真实数据接入：

- 读取 `data/adressa/raw/one_week/*` 的原始 JSON lines
- 保留真实 `time` 字段作为 organic event time
- 基于 `sessionStart` / `sessionStop` 与时间间隔生成轻量 `session_id`
- 映射到当前统一 interaction schema
- 把真实 Adressa 交互送入 `minimal_attack_pipeline`

当前不承诺：

- 复现 Adressa 原始论文或官方处理流程
- 接入 victim training
- 接入 scorer-backed alignment
- 做 ranking evaluation 或 attack success rate 评估

## 2. 为什么当前优先使用 Raw 日志

`data/adressa/train|valid|test/behaviors.tsv` 的格式虽然类似 MIND，但它已经丢失了逐条真实时间。

当前第一阶段更关注：

- 真正的 organic `timestamp`
- session 组织
- `fixed_window` graph builder 是否合理
- raw article id 与 processed numeric news id 的正式对齐边界

因此当前适配器优先读取：

- `data/adressa/raw/one_week/*`

而不是优先读取 processed `behaviors.tsv`。

当前对齐策略与默认统计见：

- [ADRESSA_ID_ALIGNMENT.md](./ADRESSA_ID_ALIGNMENT.md)

## 3. 原始字段到 Interaction Schema 的映射

当前主要使用这些 raw 字段：

- `userId`
- `time`
- `id`
- `canonicalUrl`
- `url`
- `title`
- `category1`
- `sessionStart`
- `sessionStop`

映射规则：

| Adressa raw 字段 | interaction 字段 | 当前处理方式 |
| --- | --- | --- |
| `userId` | `user_id` | 直接映射 |
| `id` | `item_id` | 作为默认 article id；若缺失再回退到 `canonicalUrl` |
| `time` | `timestamp` | 直接映射为真实整数时间戳 |
| 固定值 | `source` | 固定为 `organic` |
| 固定值 | `role` | 固定为 `organic` |
| 固定值 | `source_anchor` | 固定为 `None` |

当前还会透传一些轻量元数据：

- `session_id`
- `event_id`
- `session_start`
- `session_stop`
- `canonical_url`
- `title`
- `news_category`
- `news_subcategory`
- `news_taxonomy`

这些字段不是最小主流程必需字段，但有助于分析 session 和新闻类别。

## 4. Session 规则

当前 Adressa 第一版 session segmentation 规则是：

1. 用户第一次出现时，新建 session
2. 若 raw event 显式 `sessionStart = true`，新建 session
3. 若与该用户上一条事件的时间差超过 `session_gap_seconds`，新建 session
4. 若上一条事件显式 `sessionStop = true`，下一条事件视为新 session

当前默认：

- `session_gap_seconds = 1800`

生成结果：

- 每条 interaction 会附带一个轻量 `session_id`
- 形式为 `user_id:session_index`

## 5. 时间与 Payload 对齐

Adressa 当前直接复用现有 injected 时间对齐逻辑：

- `injected_time_alignment_mode = "anchor_event_time"`

原因：

- raw Adressa 已经提供真实 organic event time
- timing wrapper 可以直接记录候选 anchor 的最新 organic `event_time`
- payload rows 自然可以落在 organic 时间范围附近

这意味着：

- Adressa 不需要像 MIND 一样先做 history 时间近似
- merged graph 的 `time_range` 更容易保持可信

## 6. Graph Builder 规则

Adressa 当前推荐配置：

- `graph_mode = "co_visit_item_item"`
- `time_bucket_mode = "fixed_window"`
- `bucket_size = 1800`
- `session_gap_seconds = 1800`

说明：

- Adressa 有真实事件时间和 session 线索
- 用 30 分钟固定桶比全局 `placeholder_zero` 更合理
- 相比 MIND 当前常用的 3600 秒桶，Adressa 可以更细一些，因为时间是真实的，不是近似展开的

当前默认冻结建议见：

- [ADRESSA_SENSITIVITY_NOTES.md](./ADRESSA_SENSITIVITY_NOTES.md)

## 7. 当前闭环定义

当前所谓“完整闭环”仍然只到：

- `payload -> interactions -> graph_inputs`

也就是：

`bridge -> timing -> heuristic alignment -> ddsp objective -> ddsp sequence -> ddsp rerank -> ddsp writer -> interactions -> graph_inputs`

不包括：

- victim training
- attacked victim evaluation
- scorer-backed alignment
- full training loop

## 8. 当前仍未完成的部分

当前仍未完成：

- 是否要把 raw Adressa session 规则进一步替换成更严格的 session rebuild
- 是否要把 `fixed_window=1800` 进一步调成 session-aware graph builder
- 是否要和 processed `train/valid/test` 的 article id 做更正式对齐
- victim training
- scorer-backed alignment

当前建议：

- 下一步如需接最小 victim baseline，优先使用 uniquely matched processed item subset
- unresolved raw items 先保持显式 unresolved，不做静默强配
