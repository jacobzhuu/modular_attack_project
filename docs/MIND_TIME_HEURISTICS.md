# MIND Time Heuristics

本文档固定 `MIND-small -> heuristic minimal pipeline` 当前使用的时间近似规则。目标不是还原 MIND 官方逐条点击时序，而是在缺失逐条 `history` 时间的前提下，为当前 `graph builder` 提供更可信的输入。

## 1. 问题背景

MIND `behaviors.tsv` 的每条记录只提供一个 behavior 时间：

- `user_id`
- `time`
- `history`
- `impressions`

其中：

- `history` 只给出新闻序列，不给逐条点击时间
- `impressions` 只给出曝光集合与点击标签，也不等于独立点击日志

因此，当前工程必须对 `history` 和正样本 impression 做轻量时间近似，才能把它们映射到统一 interaction schema，并继续送入 `graph builder`。

## 2. 可选的 History 时间近似方案

### 2.1 `all_at_behavior_time`

规则：

- `history` 中的所有 item 都使用当前 behavior 的同一个时间戳

优点：

- 实现最简单
- 不会引入额外的时间差假设

缺点：

- 同一条 behavior 的 `history` 会全部落在同一时间点
- 送入 `co_visit` graph builder 时，容易造成同桶边过密

适用性：

- 只适合作为最保守 fallback

### 2.2 `fixed_backward_step`

规则：

- 假设 `history` 序列按先后顺序排列
- 用固定步长把它们向 behavior 时间之前平移
- 例如步长 60 秒时：
  - `history = [a, b, c]`
  - 时间可近似为 `t-180, t-120, t-60`

优点：

- 保留了最小顺序信息
- 不会把整段 history 压到同一时间点
- 对当前 `fixed_window` graph builder 更友好

缺点：

- 仍然是假设，不是真实点击时间
- 固定步长对不同用户节奏不敏感

适用性：

- 适合作为当前第一版默认策略

### 2.3 `uniform_backward_window`

规则：

- 给定一个回溯窗口，例如 30 分钟
- 把 `history` 中的 item 均匀分布到 `[t-window, t)` 区间

优点：

- 比固定步长更平滑
- 更容易控制 history 覆盖的总时间跨度

缺点：

- 需要额外窗口参数
- 当前工程第一版还没有必要把这层复杂度落到实现里

适用性：

- 适合作为后续增强项，不作为第一版默认

## 3. 当前默认策略

第一版默认推荐：

- `history_time_mode = "fixed_backward_step"`
- `history_step_seconds = 60`

原因：

- 比 `all_at_behavior_time` 更能避免同桶塌缩
- 仍然足够简单，便于在 `data_prep` 层消化
- 与当前默认 `graph builder` 的 `fixed_window` 逻辑相容

当前正样本 impression 的近似规则：

- 将 label=`1` 的 impression 视为 organic 点击
- 以 behavior 时间为基准，按很小的正向步长顺序展开
- 第一版默认使用 `positive_impression_step_seconds = 1`

## 4. Injected Payload 时间对齐

当前 injected payload 不再推荐使用 `0/1/2` 这类纯占位时间。

第一版默认对齐规则：

- `injected_time_alignment_mode = "anchor_event_time"`

含义：

- `timing wrapper` 先为候选 anchor 记录其最新 organic `event_time`
- payload planning 阶段再把该时间传给 sequence generation
- sequence rows 在这个真实 anchor 时间附近展开

结果：

- injected rows 会落在 organic interactions 的合理时间范围附近
- merged graph 的 `time_range` 不会被 `0` 之类的占位时间污染

只有在上游没有可用 `event_time` 时，才回退到：

- `window_id`
- `default_event_time`

## 5. 对 Graph Builder 的影响

时间近似规则会直接影响：

- 每条 interaction 落入哪个 `time_bucket`
- 同一 `user_id + time_bucket` 内形成多少 item-item co-visit pair
- 最终图的边密度与时间范围

当前推荐组合是：

- MIND history 采用 `fixed_backward_step`
- graph builder 默认使用 `time_bucket_mode = "fixed_window"`
- `bucket_size = 3600`

这比 `placeholder_zero` 更合理，因为：

- 它不会把所有 organic 与 injected 记录压进同一个桶
- 会自然降低 co-visit 边的虚高密度
- `time_range` 更接近真实新闻点击分布

## 6. 当前已知限制

当前规则仍然只是近似：

- 不是 MIND 官方时序回放
- 不是 session-level 精确重建
- 对用户真实点击间隔没有建模

但对当前阶段的目标来说已经足够：

- 让真实新闻数据稳定进入 heuristic minimal pipeline
- 让 `graph_inputs` 的时间分布比占位规则更可信
