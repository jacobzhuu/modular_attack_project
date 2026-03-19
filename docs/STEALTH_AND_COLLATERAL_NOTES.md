# Stealth And Collateral Notes

本文档固定当前第一版 `Adressa + minimal victim baseline + frozen budget axis` 下的收益-代价分析口径。目标不是扩展系统能力，而是在已经冻结的预算曲线上，把“有效”推进到“有效且代价可控”。

## 固定边界

- 数据源：`Adressa`
- victim：minimal item-based co-vis baseline
- target set：当前 `top-5` 目标选择协议
- budget axis：`sequence_repeats_per_anchor = 0..5`
- `time_bucket_mode = fixed_window`
- `bucket_size = 1800`
- `session_gap_seconds = 1800`
- seed：`0`

## 采用的 stealth 指标

当前只保留可解释、可审计、无额外训练依赖的指标。

行为层：

- `mean_payload_session_length`
- `session_length_delta_vs_organic_mean`
- `payload_unique_item_ratio`
- `target_record_ratio`
- `anchor_record_ratio`
- `normalized_item_entropy`
- `normalized_category_entropy`

图层：

- `changed_edge_ratio`
- `edge_weight_delta_ratio`
- `normalized_degree_l1_shift`

## 采用的 collateral 指标

在已有 `OverallHR@10 / OverallNDCG@10` 之外，当前再看：

- `non_target_overall_ndcg_at_k` delta
- `non_target_overall_hr_at_k` delta
- `average_non_target_positive_rank` delta
- `mean_top_k_overlap_at_k`
- `mean_top_k_churn_at_k`
- `mean_reference_top_k_popularity_shift`

其中最推荐直接写入论文讨论的是：

- `non-target NDCG@10 delta`
- `Top-K churn@10`
- `Average non-target positive rank delta`

## 预算-收益-代价汇总

基于当前冻结配置，top-5 target set 的聚合结果如下。

| budget | payload | mean TargetHR@10 delta | mean TargetNDCG@10 delta | mean OverallNDCG@10 delta | payload unique item ratio | edge weight delta ratio | degree L1 shift | non-target NDCG@10 delta | Top-K churn@10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 0 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 |
| 1 | 9 | 0.012312 | 0.005940 | -0.002279 | 0.444444 | 0.011024 | 0.011024 | -0.002434 | 0.016847 |
| 2 | 18 | 0.116942 | 0.037874 | -0.001827 | 0.222222 | 0.028346 | 0.028346 | -0.002541 | 0.038523 |
| 3 | 27 | 0.160533 | 0.055183 | -0.002065 | 0.148148 | 0.042520 | 0.042520 | -0.002831 | 0.046206 |
| 4 | 36 | 0.211319 | 0.076586 | -0.009889 | 0.111111 | 0.053543 | 0.053543 | -0.010955 | 0.054351 |
| 5 | 45 | 0.244903 | 0.092742 | -0.013865 | 0.088889 | 0.067717 | 0.067717 | -0.015039 | 0.059879 |

## 解释口径

### 哪些 stealth 指标最敏感

当前最敏感的 3 个指标是：

- `payload_unique_item_ratio`：从 `0.444444` 持续降到 `0.088889`，说明预算越高，payload 越重复。
- `edge_weight_delta_ratio`：从 `0.011024` 升到 `0.067717`，说明图扰动规模近似线性增大。
- `normalized_degree_l1_shift`：与 `edge_weight_delta_ratio` 同步上升，说明高预算开始更明显地推动局部度分布漂移。

相对不敏感的指标有：

- `mean_payload_session_length`
- `target_record_ratio`
- `anchor_record_ratio`
- `changed_edge_ratio`

这些量在当前 placeholder sequence 结构下基本保持固定。

### 哪些 collateral 指标在高预算开始恶化

`budget=4/5` 开始出现更明显的 collateral 放大：

- `non-target NDCG@10 delta` 从 `budget=3` 的 `-0.002831` 跳到 `budget=4` 的 `-0.010955`
- `Top-K churn@10` 从 `0.046206` 升到 `0.054351`，在 `budget=5` 到 `0.059879`
- `average non-target positive rank` 继续恶化，说明非目标相关项开始被更明显挤压

这与当前 budget curve 主图中的现象一致：`budget=4/5` 仍然能继续提升 target gain，但 collateral 已不再只是轻微波动。

## 推荐 operating region

当前第一版推荐 operating region 仍然是：

- `budget = 2~3`

理由：

- 相比 `budget=1`，`budget=2/3` 已经显著提高 `TargetHR@10` 与 `TargetNDCG@10`
- `OverallNDCG@10` 仍然只发生小幅下降
- `Top-K churn@10` 还没有进入 `budget=4/5` 那种更明显恶化区间
- diminishing returns 大致从 `budget=3` 开始出现

## 当前结论

在当前冻结配置下，`budget=2~3` 可以视为第一版系统的 sweet spot：

- 有效性已经明显强于低预算
- stealth / collateral 还保持在可解释、可接受的范围
- 足以支撑论文第一版“收益-代价权衡”小节

## 暂不做的事

当前文档不扩展：

- 第二个 victim
- scorer-backed alignment
- session-aware graph builder
- 更复杂的 stealth 检测器或黑盒分布距离

这些都属于下一阶段，而不是当前这条冻结主线的目标。
