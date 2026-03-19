# MIND Integration

本文档描述当前项目如何把 `MIND-small` 接到现有的 `heuristic minimal pipeline`。

## 1. 当前接入范围

当前只做第一阶段最小接入：

- 读取 `MIND-small` 原始 `behaviors.tsv` 与 `news.tsv`
- 映射到当前项目统一 interaction schema
- 把真实新闻交互送入 `minimal_attack_pipeline`

当前不承诺：

- 复现 MIND 官方训练流程
- 复现论文级新闻推荐实验结果
- 对接 victim training 或 full training loop

## 2. 原始字段到 Interaction Schema 的映射

### 2.1 来自 `behaviors.tsv`

MIND `behaviors.tsv` 的核心字段为：

- `impression_id`
- `user_id`
- `time`
- `history`
- `impressions`

当前映射规则：

| MIND 原始字段 | interaction 字段 | 当前处理方式 |
| --- | --- | --- |
| `user_id` | `user_id` | 直接映射 |
| `history` / `positive impressions` 中的 `news_id` | `item_id` | 直接映射 |
| `time` | `timestamp` | 解析为可排序整数时间戳 |
| 固定值 | `source` | 固定为 `organic` |
| 固定值 | `role` | 固定为 `organic` |
| 固定值 | `source_anchor` | 固定为 `None` |

### 2.2 来自 `news.tsv`

MIND `news.tsv` 的核心字段为：

- `news_id`
- `category`
- `subcategory`
- `title`

当前用途：

- 读取 `news.tsv` 以建立最小 news index
- 在 interaction rows 中补充轻量元数据：
  - `news_category`
  - `news_subcategory`

这些字段当前只是透传辅助字段，不属于最小主流程的必需契约。

## 3. Organic 日志如何生成

当前 `prepare_mind.py` 的做法是：

- `history` 中的 item 视为 organic 历史点击
- `impressions` 中 label 为 `1` 的 item 视为 organic 正样本点击

当前默认时间近似策略：

- `history_time_mode = "fixed_backward_step"`
- `history_step_seconds = 60`
- `positive_impression_step_seconds = 1`

含义：

- `history` item 被顺序放到 behavior time 之前
- positive impression item 被顺序放到 behavior time 及其之后

说明：

- 这只是为了让当前 `minimal_attack_pipeline` 能消费真实新闻数据
- 它不是 MIND 官方日志重放规则
- 更完整的比较见 [MIND_TIME_HEURISTICS.md](./MIND_TIME_HEURISTICS.md)

## 4. 当前 Graph Builder 如何消费 MIND

当前推荐默认组合为：

- `history_time_mode = "fixed_backward_step"`
- `graph_mode = "co_visit_item_item"`
- `time_bucket_mode = "fixed_window"`
- `bucket_size = 3600`

这比旧的 `placeholder_zero` 更适合 MIND，因为：

- 不会把大量 history / injected 记录压到同一桶
- 能让 item-item co-visit 边密度更可控
- merged graph 的 `time_range` 更接近真实 organic 时间范围

## 5. 当前接入服务于什么

当前接入只服务于：

- `heuristic minimal pipeline`

也就是：

`bridge -> timing -> heuristic alignment -> objective -> sequence -> rerank -> writer -> interactions -> graph_inputs`

这里所谓“完整闭环”只到：

- `payload -> interactions -> graph_inputs`

不包括：

- victim training
- scorer_backed
- full training loop

## 6. 当前仍未完成的部分

当前仍未完成：

- victim training
- scorer_backed
- 更严格的新闻推荐评估
- 更真实的 MIND session / timestamp 建模

`Adressa` 也不建议立即接入，优先顺序是：

1. 先把 MIND 的时间近似与 graph builder 规则稳定下来
2. 再决定是否扩展到 `Adressa`
