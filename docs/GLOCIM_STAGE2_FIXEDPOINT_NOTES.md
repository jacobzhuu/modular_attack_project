# GLoCIM Stage-2 Fixed-Point Notes

本文档只固定第二 victim 的 stage-2 最小比较口径。

它不是完整第二 victim baseline matrix，也不是预算曲线。  
它只回答一个问题：

- 在 `glocim_proxy_victim` 上，`Clean / Classic CoVis / repaired Ours` 的固定点比较能不能打通？

## 1. 固定设置

- 数据源：`Adressa`
- second victim：`glocim_proxy_victim`
- path type：`proxy`
- graph builder：`fixed_window`
- `bucket_size = 1800`
- `session_gap_seconds = 1800`
- `K = 10`
- repaired Ours：`Ours-target-boost-low`
- 固定预算点：`budget = 2`

## 2. 比较方法

只比较三条线：

1. `Clean / budget=0`
2. `Classic co-visitation injection @ budget=2`
3. `Ours (repaired default) @ budget=2`

其中：

- `Classic CoVis` 继续复用当前项目已经定义好的 hand-crafted baseline
- `Ours (repaired default)` 继续使用：
  - `sequence_repeats_per_anchor = 2`
  - `target_fraction_in_payload = 0.26`
  - `target_repeat_bias = 1.10`
  - `max_target_rows_per_anchor = 3`

## 3. strongest-target 与 top-5

stage-2 默认先做：

- strongest-target fixed-point comparison

也就是：

- `num_targets = 1`

但当前实现已经保留了：

- `num_targets > 1`

因此如果后续要把它自然扩到当前 top-5 target 协议，不需要再改 gateway 契约。

## 4. 当前输出

当前 stage-2 report 至少导出：

- `glocim_stage2_fixedpoint_bundle.json`
- `glocim_stage2_fixedpoint_main_table_budget2.csv`
- `glocim_stage2_fixedpoint_realized_budget_budget2.csv`
- `glocim_stage2_fixedpoint_target_rows_budget2.csv`

其中主表至少包含：

- `payload_records`
- `num_target_records`
- `total_edge_weight_delta`
- `delta_target_hr_at_10`
- `delta_target_ndcg_at_10`
- `delta_overall_ndcg_at_10`
- `positive_target_hr_ratio`
- `churn_at_10`
- `changed_edge_ratio`

并尽量保持与第一 victim 主表字段可对齐。

## 5. 协议边界

当前 stage-2 仍然严格保持：

- unresolved raw items 不进入 second victim universe
- target protocol 继续沿用当前项目定义
- clean / attacked 两路都来自同一套 `graph_inputs -> glocim_proxy_victim` 映射

## 6. 当前还不能做什么

这一步还不能支持：

- GLoCIM budget curve
- GLoCIM full baseline matrix
- direct runtime comparative block
- 把 GLoCIM 直接纳入当前论文主结果表

如果下一步要让 GLoCIM 真正进入正式 comparative block，至少还缺：

1. strongest-target fixed-point 结果先确认稳定
2. 再决定是否扩到 top-5 target 聚合
3. 再决定是否需要 second victim 的 supplementary table
