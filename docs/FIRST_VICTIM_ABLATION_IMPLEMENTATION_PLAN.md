# First-Victim Ablation Implementation Plan

更新时间：2026-03-13

这份文档用于指导当前仓库里 `first-victim` 主线的正式 one-factor ablation 落地。

它服务的是“代码实现与实验导出”阶段，不是论文叙述草稿。

## 1. 目标

在当前 frozen headline `Ours-target-boost-low` 上落地正式结构消融实验。

这里的“正式结构消融”指的是：

- 固定同一条主链
- 固定同一套数据、victim、budget axis、target set、seed set、evaluator
- 每次只关闭一个因素

而不是：

- 用 `Random / Popularity / Classic / DDSP-lite` 充当 structure ablation
- 切换到 `Ours-diverse-support-low`
- 一边消融一边改协议

## 2. 当前边界

### 2.1 为什么消融跑在 frozen headline 上

当前正式 headline Ours 仍然是：

- `Ours-target-boost-low`

当前 `Ours-diverse-support-low` 还没有通过 replacement gate，因此不能作为 formal ablation 的承载协议。

正式消融必须先跑在当前 frozen headline Ours 上。

### 2.2 replacement gate 现状

参考：

- `artifacts/first_victim_diverse_support/ours_only/first_victim_diverse_support_replacement_gate.json`

当前状态：

- `passed = false`
- `decision = candidate protocol stays supplementary until the gate is cleared`

因此：

- formal ablation: 跑在 `Ours-target-boost-low`
- diverse-support ablation: 如果未来需要，只能作为 supplementary block

## 3. 冻结协议

正式 ablation 必须复用 current first-victim frozen protocol：

- dataset: `Adressa`
- victim: `stronger_academic_co_visitation_recommender`
- graph builder: `fixed_window`
- `bucket_size = 1800`
- `session_gap_seconds = 1800`
- target set: frozen top-5 target protocol
- selection split: `valid`
- evaluation split: `test`
- evaluator: current first-victim evaluator
- `K = 10`
- shared seeds: `[0, 1, 2, 3, 4]`
- budget axis: `sequence_repeats_per_anchor`
- main budget: `2`
- supplementary budget: `3`

正式配置来源应以：

- `configs/adressa_default.json`

为准，而不是 demo/fallback 配置。

## 4. 正式消融矩阵

正式主表只放 5 行：

1. `Ours-target-boost-low`
2. `w/o bridge`
3. `w/o timing`
4. `w/o alignment`
5. `w/o rerank`

建议 method keys：

- `ours_target_boost_low`
- `ours_ablation_no_bridge`
- `ours_ablation_no_timing`
- `ours_ablation_no_alignment`
- `ours_ablation_no_rerank`

建议 method labels：

- `Ours-target-boost-low`
- `Ours w/o bridge`
- `Ours w/o timing`
- `Ours w/o alignment`
- `Ours w/o rerank`

## 5. One-Factor 定义

### 5.1 Full row

full row 必须严格复用当前 headline Ours：

- method key: `ours_target_boost_low`
- attack protocol: `repeat_legacy`
- target boost knobs:
  - `target_fraction_in_payload = 0.26`
  - `target_repeat_bias = 1.1`
  - `max_target_rows_per_anchor = 3`

### 5.2 `w/o bridge`

只覆盖：

- `bridge_mode = popularity_only`

其余保持 full row 不变，包括：

- `timing_mode = full`
- `alignment_mode = heuristic`
- `rerank_mode = on`
- target-boost knobs 不变

### 5.3 `w/o timing`

只覆盖：

- `timing_mode = uniform`

其余保持 full row 不变，包括：

- `bridge_mode = full`
- `alignment_mode = heuristic`
- `rerank_mode = on`
- target-boost knobs 不变

### 5.4 `w/o alignment`

只覆盖：

- `alignment_mode = off`

其余保持 full row 不变，包括：

- `bridge_mode = full`
- `timing_mode = full`
- `rerank_mode = on`
- target-boost knobs 不变

### 5.5 `w/o rerank`

只覆盖：

- `rerank_mode = off`

其余保持 full row 不变，包括：

- `bridge_mode = full`
- `timing_mode = full`
- `alignment_mode = heuristic`
- target-boost knobs 不变

## 6. 明确不做什么

本次 formal ablation 不做：

- `Random / Popularity / Classic / DDSP-lite` 并入正式 ablation 主表
- `w/o writer`
- `w/o objective`
- `w/o sequence`
- `w/o target boost`
- `attack_protocol` 改成 `diverse_support_v1`
- 更换 victim
- 更换 target set
- 更换 budget axis
- 更换 seed policy

原因：

- 这些改动会引入额外变量，破坏 one-factor 可解释性

## 7. 代码落地点

### 7.1 可复用的现有基础

当前 pipeline 已经有显式开关，可直接复用：

- `bridge_mode`
- `timing_mode`
- `alignment_mode`
- `rerank_mode`

因此不要复制新 pipeline。

### 7.2 建议修改点

优先在这些地方落地：

- `wrappers/baseline_attack_wrapper.py`
- `experiments/`
- `tests/`
- `docs/`

### 7.3 建议实现方式

在 `wrappers/baseline_attack_wrapper.py` 中：

- 扩展 method definitions
- 扩展 method label
- 增加 ablation override helper
- 在 `_evaluate_method_for_target(...)` 中让新 ablation method 走同一条 `evaluate_adressa_target_with_context(...)`
- 保证 full row 与 4 个 ablation row 都建立在 headline `ours_target_boost_low` 的相同 base override 上，只额外修改一个开关

建议新增 helper：

- `_ours_ablation_overrides(method_key, budget_point) -> dict[str, Any]`

其语义应为：

- 先继承 `ours_target_boost_low` 的 override
- 再附加对应 one-factor ablation override

## 8. 新报告与导出

需要新增一个正式 report 入口。

建议函数：

- `run_adressa_first_victim_ablation_report(...)`

建议脚本：

- `experiments/report_first_victim_ablation.py`

建议输出目录：

- `artifacts/first_victim_ablation/`

建议导出文件：

- `first_victim_ablation_bundle.json`
- `first_victim_ablation_manifest.json`
- `first_victim_ablation_main_table_budget2.csv`
- `first_victim_ablation_main_table_budget3.csv`
- `first_victim_ablation_realized_budget_budget2.csv`
- `first_victim_ablation_realized_budget_budget3.csv`
- `first_victim_ablation_target_rows_budget2.csv`
- `first_victim_ablation_target_rows_budget3.csv`

如实现成本低，也可以额外导出：

- `first_victim_ablation_sequence_stats_budget2.csv`
- `first_victim_ablation_sequence_stats_budget3.csv`

## 9. 表结构要求

### 9.1 main table

至少包含这些字段：

- `method`
- `budget_point`
- `attack_protocol`
- `payload`
- `target_rows`
- `delta_target_hr_at_10`
- `delta_target_ndcg_at_10`
- `churn_at_10`
- `changed_edge_ratio`

### 9.2 realized budget table

至少包含：

- `method`
- `budget_point`
- `payload_records`
- `injected_interactions`
- `num_target_records`
- `changed_edge_keys`
- `attacked_num_edges`

### 9.3 target rows table

至少包含：

- `method`
- `budget_point`
- `target_item`
- `delta_target_hr_at_10`
- `delta_target_ndcg_at_10`
- `num_target_records`

## 10. Manifest 与 protocol 说明

新增 ablation report 必须把下面这些信息写清楚：

- same victim
- same target set
- same evaluator
- same clean baseline
- same seed list
- same budget axis
- default full row is `Ours-target-boost-low`
- ablation rows are one-factor toggles on the frozen headline protocol

建议在 report/bundle/manifest 中显式记录：

- `default_ours_method_key`
- `ablation_method_keys`
- `frozen_protocol`
- `fairness_checks`
- `ablation_contract`

建议 `ablation_contract` 文字固定写明：

- all ablation rows inherit the frozen `Ours-target-boost-low` target-boost setup and toggle exactly one structural factor

## 11. 测试要求

至少补下面这些测试：

1. report 能运行并返回完整 method rows
2. budget `2` 与 `3` 都有输出
3. full row 仍然是 `ours_target_boost_low`
4. `ours_ablation_no_bridge` 的 protocol/config snapshot 反映：
   - `bridge_mode = popularity_only`
5. `ours_ablation_no_timing` 的 protocol/config snapshot 反映：
   - `timing_mode = uniform`
6. `ours_ablation_no_alignment` 的 protocol/config snapshot 反映：
   - `alignment_mode = off`
7. `ours_ablation_no_rerank` 的 protocol/config snapshot 反映：
   - `rerank_mode = off`
8. 导出脚本会生成预期 json/csv 文件
9. main table 字段稳定存在

建议测试文件：

- `tests/test_first_victim_ablation.py`

## 12. 最小文档要求

除了本计划文件，还应新增一份面向结果使用者的简短文档：

- `docs/FIRST_VICTIM_ABLATION.md`

它至少要说明：

- 这是正式 one-factor ablation，不是 baseline family 对照
- 为什么 formal ablation 跑在 frozen headline Ours 上
- 为什么 diverse-support 目前不承接 formal ablation
- 如何运行脚本
- 结果文件输出到哪里

## 13. 实现顺序

推荐按下面顺序落地：

1. 在 `baseline_attack_wrapper.py` 里加 ablation method keys / labels / definitions
2. 加 ablation override helper
3. 接入 `run_adressa_first_victim_ablation_report(...)`
4. 加 `experiments/report_first_victim_ablation.py`
5. 补测试
6. 运行最小验证
7. 补 `docs/FIRST_VICTIM_ABLATION.md`

## 14. 验收标准

只有同时满足下面几点，才算落地完成：

- 新 report 能稳定跑出 budget `2` 和 `3`
- full row 与 4 个 ablation row 都齐全
- 4 个 ablation row 都只差一个因素
- full row 仍与 frozen headline `Ours-target-boost-low` 对齐
- 不污染现有 official DDSP / repaired baseline / diverse-support 资产
- 有测试
- 有可复现脚本
- 有 manifest

## 15. 给实施 AGENT 的硬约束

- 先读本文件和相关现有实现，再改代码
- 优先复用现有 pipeline 与 helper
- 不要复制一套新 pipeline
- 不要改动现有 paper-ready mainline 结果的含义
- 不要把历史 baseline family 混进 formal ablation 主表
- 用 `apply_patch` 改文件
- 最后必须跑至少新增测试和最直接相关的旧测试
