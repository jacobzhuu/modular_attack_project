# GLoCIM Stage-2 Deepening Notes

这一步不把 GLoCIM 直接拉进正式主表，也不扩成完整第二 victim baseline matrix。  
目标只是把 `glocim_proxy_victim` 从 stage-2 fixed-point smoke/comparative block，推进到一个更可信的 second-victim block。

## 1. 固定边界

- 数据源：`Adressa`
- second victim：`glocim_proxy_victim`
- path type：`proxy`
- graph builder：`fixed_window`
- `bucket_size = 1800`
- `session_gap_seconds = 1800`
- `K = 10`
- 主预算点：`budget = 2`
- unresolved raw items：继续显式排除

## 2. 四条深化线

### 2.1 operating-point sweep

只比较：

- `Ours-target-boost-low`
- `Ours-target-boost-mid`
- `Ours-target-boost-high`
- `Classic co-visitation injection`

固定：

- `budget = 2`
- 默认 `strongest-target`

目的：

- 看 GLoCIM 上最合适的 repaired Ours operating point 到底是 `low / mid / high` 哪一档。

### 2.2 same-target_rows

只比较：

- `Ours (repaired default)`
- `Ours (repaired default, same-target_rows)`
- `Classic co-visitation injection`

固定：

- `strongest-target`
- `budget = 2`

对齐方式：

- 不改别的预算量
- 只把 repaired Ours low 的 `max_target_rows` 放宽到 Classic CoVis 的同预算 realized `target_rows`

这样可以回答 strongest-target 下，Ours 落后是否主要由 `target_rows` 偏少导致。

### 2.3 top-5 per-target breakdown

默认比较：

- `Ours (repaired default)`
- `Classic co-visitation injection`

可选附带：

- `Ours-target-boost-high`

输出：

- 每个 target 的 clean / attacked / delta 指标
- target metadata：`selection_positive_support`、`clean_frequency`、`clean_graph_degree`
- 每个 target 上谁赢

目的：

- 解释为什么 strongest-target 和 top-5 聚合可能呈现不同方向。

### 2.4 proxy calibration

这一步不碰 direct runtime。

当前 proxy path 可直接暴露的轻量协议参数主要是：

- `max_context_items`
- `num_neighbors`

因此 calibration 只扫一个很小的 `2 x 2` 网格：

- `max_context_items in {3, 5}`
- `num_neighbors in {6, 10}`

说明：

- 当前 proxy path 没有单独暴露“trimmed-neighbor-size”这一独立 knob
- 所以这里用 `num_neighbors` 作为最接近的 neighbor truncation proxy

## 3. 当前输入输出契约

这些深化报告都继续复用：

- 当前 Adressa raw/processsed 对齐
- 当前 target protocol
- 当前 clean / attacked `graph_inputs`
- 当前 repaired Ours / Classic CoVis payload path
- 当前 `graph_inputs -> glocim_proxy_victim` gateway

并尽量保持与第一 victim 的结果表字段对齐：

- `payload_records`
- `num_target_records`
- `total_edge_weight_delta`
- `delta_target_hr_at_10`
- `delta_target_ndcg_at_10`
- `delta_overall_ndcg_at_10`
- `churn_at_10`
- `changed_edge_ratio`

## 4. 为什么还不直接并入主实验

因为当前第二 victim 仍有两个限制：

1. 走的是 `proxy` 路径，不是 direct runtime
2. strongest-target 与 top-5 聚合已经显示出更强的 target heterogeneity

所以这一步的定位是：

- 先把第二 victim 的机制差异看清
- 再决定它能不能进入正式 comparative block

## 5. 做完这一步后能回答什么

完成这四条深化线后，至少可以回答：

- GLoCIM 上 repaired Ours 最合理的 operating point 是哪一档
- strongest-target 下 Ours 落后是否主要由 `target_rows` 引起
- top-5 聚合为什么与 strongest-target 呈现不同方向
- proxy victim 对 `context length / num_neighbors` 是否高度敏感

## 6. 仍然不能回答什么

这一步仍然不能支持：

- GLoCIM budget curve
- GLoCIM full baseline matrix
- GLoCIM direct runtime 主结果
- 把 GLoCIM 无保留地并入正式主表
