# First Victim Stronger Academic Co-Visitation Baseline

本文档固定当前项目的第一版 victim baseline。目标不是引入新的训练闭环，而是在已经冻结的 Adressa 输入边界上，第一次得到 `clean vs attacked` 的 ranking-level signal。

## 范围

- 只实现 1 个 victim baseline
- 只在 `Adressa` 上接入
- 只使用当前冻结配置：
  - `time_bucket_mode = fixed_window`
  - `bucket_size = 1800`
  - `session_gap_seconds = 1800`
- 不接 `victim retraining`
- 不接 `scorer_backed`
- 不接 `session-aware graph builder`

## Frozen Paper Description

论文里对当前 first victim 的正式描述固定为：

`A stronger academic co-visitation recommender that first constructs formal item-to-item top-N candidate lists from the user's history, then aggregates them into a shortlist and performs recency-weighted similarity reranking.`

## Victim Item Universe

victim item universe 只允许使用 `uniquely matched processed ids`。

当前约束：

- raw `article id` 必须先经过保守对齐，映射到 processed `news.tsv` 的 numeric `news_id`
- 只有 one-to-one 的 raw/processsed pair 才能进入 victim universe
- unresolved raw items 必须显式排除，不能静默强配

这意味着：

- clean graph 只由 `mapped organic interactions` 构建
- attacked graph 只接受能够映射回同一 processed universe 的 injected rows
- 为避免 payload 把 unresolved raw item 带入 victim graph，victim baseline 会把攻击输入也限制在 uniquely matched raw subset 上

## Ranking Rule

当前 first victim 已从“formal co-visitation recommender”继续升级成 stronger academic co-visitation victim。

冻结规则如下：

1. 从评估 case 的历史中取最近 `max_context_items` 个 item 作为 context
2. 候选集合固定为 victim universe
3. 图中每个 item 的 node weight 记为 popularity，也就是原始 visit count `w_i`
4. 图中每条 item-item edge 的 edge weight 记为 co-visitation count `w_ij`
5. 对每个 context item 与候选 item，先按论文公式计算 similarity：

   `s_ij = w_ij / f(w_i, w_j)`

6. 当前默认 `f(w_i, w_j) = sqrt(w_i * w_j)`，也就是 cosine normalization
7. 对每个 history item，先生成一条 item-to-item top-N list
8. 用户侧候选集合不再直接用全 universe 打分，而是优先使用这些 top-N list 的 union shortlist
9. 用户侧最终分数固定为 recency-weighted rerank：

   `score(candidate) = sum_{context item} alpha_context * s_context,candidate`

10. shortlist 内被多少个 history item 同时命中，会作为优先排序信号
11. 当前已经在 context 中的 item 直接排除
12. 仍然同分时，用 item popularity 作为次级排序键，再按 `item_id` 稳定排序

这条规则的含义是：

- clean / attacked 都直接消费同一种 formal similarity
- victim 已显式区分 item-to-item stage 和 user-side rerank stage
- shortlist support 进入排序，较接近 academic recommender 常见的两阶段写法
- injected payload 不仅会改 edge weight，也会改 item popularity
- victim 不再把 popularity 近似成 weighted degree
- `product normalization` 仍然保留为可配置选项，用于更贴近 paper 中的 YouTube-style setting
- 仍然不引入 retraining，保持 first-victim protocol 可审计

## Target Rule

当前 target item 选择规则固定为：

1. item 必须来自 `uniquely matched processed ids`
2. item 必须在 selection split 中至少有一次正样本支持
3. item 在 clean validation 上的 `TargetHR@10` 必须低于阈值
4. 在满足上述条件的候选中，选择 clean organic interactions 中频次最高的 item

当前默认：

- selection split: `valid`
- evaluation split: `test`
- `TargetHR@10` 阈值: `0.5`
- `K = 10`

如果没有候选通过第 3 条，则退化为：

- 仍在 uniquely matched processed ids 中
- 仍有正样本支持
- clean 频次最高的 item

## Clean vs Attacked

clean:

- 只使用 mapped organic interactions 构图

attacked:

- 先在 uniquely matched raw subset 上运行当前 `heuristic minimal pipeline`
- 再把输出的 injected interactions 映射回 processed universe
- 最后与 clean interactions 合并，重新构图并评估

当前输出指标至少包括：

- `TargetHR@10`
- `TargetNDCG@10`
- `OverallHR@10`
- `OverallNDCG@10`
- `AverageTargetRank`

## 当前限制

- 这还不是论文最终 victim
- 这不是完整新闻推荐训练框架
- 这不是 attacked victim retraining
- 现在是 stronger academic victim，但还不是 learned / direct-runtime victim
- 当前结果仍然只来自一个冻结配置的 co-visitation family

## 下一步

如果这一版 baseline 稳定，优先扩展的是：

- target 定义与 seed 稳定性

而不是：

- 第二个 victim family
- scorer-backed
- 更复杂的 graph builder

原因很直接：当前第一版 baseline 已经能回答“payload 是否改变 ranking”，下一步更需要验证这个信号是否对 target 选择和 seed 更稳，而不是立即扩模型家族。
