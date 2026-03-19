# Phase 4: Session-Aware Payload + Topology Budget

更新时间：2026-03-13

该文档对应 `docs/PRODUCTION_GRADE_UPGRADE_PLAN.md` 的 Phase 4 落地结果。

## 已落地模块

- `wrappers/session_payload_writer.py`
  - 把 payload 行标准化到 fake-user/session 级别
  - 支持 `attack_execution_mode=production` 下的 session-aware 生成
  - 导出 session 级 manifest（fake users、sessions、session 长度、window 计数）

- `wrappers/topology_budget_wrapper.py`
  - 统一导出 planned vs realized 预算字段：
    - `planned_num_fake_users` / `realized_num_fake_users`
    - `planned_num_sessions` / `realized_num_sessions`
    - `planned_num_interactions` / `realized_num_interactions`
    - `planned_changed_edges` / `realized_changed_edges`
    - `planned_total_edge_weight_delta` / `realized_total_edge_weight_delta`
    - `window_budget_table`

## 已改造链路

- `wrappers/ddsp_objective_wrapper.py`
  - 显式解析并消费 `AttackBudget`
  - objective 中写入 `attack_budget` 与 `budget_constraints`

- `wrappers/ddsp_sequence_wrapper.py`
  - 增加 session-aware generation（显式开启时生效）

- `wrappers/ddsp_writer_wrapper.py`
  - 输出 fake-user/session 级 payload manifest

- `wrappers/log_write_wrapper.py`
  - 支持 session-aware writeback 字段透传

- `wrappers/baseline_attack_wrapper.py`
  - 增加 `execution_mode`（`paper` / `production`）分流
  - `realized_budget_table` 补齐 Phase 4 预算列
  - formal ablation 行继续固定 frozen `repeat_legacy`

- `wrappers/victim_baseline_wrapper.py`
  - `summarize_realized_budget` 支持 Phase 4 预算聚合

## 实验脚本

- `experiments/report_budget_alignment_production.py`
  - 默认导出到：
    - `artifacts/first_victim_ablation/production_budget_alignment/`

运行：

```bash
python3 experiments/report_budget_alignment_production.py
```
