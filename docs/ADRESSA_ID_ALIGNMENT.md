# Adressa ID Alignment

本文档固定当前工程里 `Adressa raw article id -> processed news.tsv numeric id` 的保守对齐策略。目标不是追求最高 match rate，而是得到可解释、可审计、可重复的输入边界。

## 1. 对齐目标

当前需要连接两类 Adressa 标识：

- raw JSON logs 中的 article 标识：
  - `id`
  - `canonicalUrl`
  - `title`
- processed `train/valid/test/news.tsv` 中的 numeric `news_id`

其中：

- raw `id` 是文章级稳定 hash
- processed `news.tsv` 只显式给出 numeric id 和 title
- 因此对齐必须以 title 系列字段为主，而不能假设 raw hash 与 numeric id 存在直接映射

## 2. 对齐优先级

当前实现只使用保守、可解释的精确规则：

1. `exact_title`
   - raw `title` 与 processed `news.tsv` title 完全一致
   - 且该 title 在 processed `news.tsv` 中只对应一个 numeric id
2. `normalized_title`
   - 对 raw title 和 processed title 做轻量规范化后完全一致
   - 且规范化后的 title 只对应一个 numeric id
3. `canonical_slug`
   - 从 raw `canonicalUrl` 中提取 slug，轻量规范化后与 processed title 匹配
   - 且只对应一个 numeric id

当前不会做：

- 黑盒模糊匹配
- embedding 相似度匹配
- 基于编辑距离的强行对齐

## 3. Unresolved 规则

如果任何一步出现多个 processed 候选 id，则保留 unresolved，不强行选择。

当前 unresolved 至少分两类：

- `ambiguous_*`
  - 例如同一个 title 在 processed `news.tsv` 里被复用或重发
- `unmatched`
  - 当前三层精确规则都找不到唯一候选

这意味着：

- 可稳定对齐的项会被明确标为 `matched`
- 其余项会被明确标为 `unresolved`
- 不会为了提高 match rate 牺牲审计性

## 4. 默认 Report 范围

当前默认 report 使用固定、可复现的扫描范围：

- `raw_subset = one_week`
- `processed_split = train`
- `max_raw_files = 2`
- `max_events = 40000`

说明：

- 这不是全周全量统计
- 它是当前仓库里用于冻结输入边界的默认轻量 report 范围
- 如需扩大范围，可在脚本参数层继续放大

## 5. 当前默认 Report 结果

基于默认扫描范围，当前结果是：

- `total_raw_items = 223`
- `matched_items = 204`
- `unmatched_items = 19`
- `ambiguous_items = 19`
- `hard_unmatched_items = 0`
- `match_rate = 0.914798`

当前默认范围内，实际使用到的匹配字段只有：

- `exact_title`

也就是说：

- 已匹配项全部来自“raw title 精确匹配且唯一”
- 未匹配项全部来自“同标题对应多个 processed numeric id”
- 当前默认样本里没有遇到“需要 normalized_title / canonical_slug 才能唯一匹配”的案例

## 6. 当前 unresolved 边界

当前 unresolved 的主要原因是：

- processed `news.tsv` 中存在重复 title
- raw 日志中的同一篇标题可能对应多个 numeric news id

典型例子包括：

- `Se lesernes nyttårsbilder`
- `Her koker det over for Tønseth. Så stakk han fra stadion i sinne.`
- `Stina Nilsson parkerte de norske jentene på sprinten`

这些条目当前不能稳定落到单个 numeric id，因此必须保持 unresolved。

## 7. 对下一步 Victim Baseline 的含义

当前已经足够把对齐策略冻结下来，但必须带着明确边界：

- 如果下一步要接最小 victim baseline，推荐优先使用 uniquely matched subset
- unresolved items 不应被静默混入 processed victim item universe
- 若后续确实需要扩大覆盖率，必须先增加新的、同样可审计的规则，再更新文档与 report
