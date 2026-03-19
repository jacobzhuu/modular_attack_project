# Production Contracts (Phase 0)

更新时间：2026-03-13

本文件固定 `PRODUCTION_GRADE_UPGRADE_PLAN.md` 的 Phase 0 合同边界。

## 1. 冻结对象

Phase 0 新增统一合同文件：

- `interfaces/attack_contracts.py`

其中冻结两个对象：

- `AttackBudget`
  - `num_fake_users`
  - `max_events_per_user`
  - `window_budgets`
  - `max_target_rows`
  - `max_changed_edges`
  - `max_total_edge_weight_delta`
  - `max_sessions`
  - `max_session_length`
- `VictimRuntimeBundle`
  - `runtime_name`
  - `path_type`
  - `checkpoint_path`
  - `graph_asset_paths`
  - `dependency_manifest`
  - `ready_for_inference`

## 2. 语义冻结

从 Phase 0 开始，`production-grade budget` 的正式语义是 `AttackBudget`，不是单一 `budget_point`。

`budget_point` 仅保留为 first-victim 旧报表的 headline axis（legacy 兼容轴），并通过
`attack_budget_from_budget_point(...)` 显式映射到 `AttackBudget`。

也就是说：

- `budget_point`: 报表展示轴（legacy）
- `AttackBudget`: 生产级预算合同（source of truth）

两者不再混用为同一概念。

## 3. 当前接入点

Phase 0 的显式消费点：

- `pipelines/minimal_attack_pipeline.py`
  - 接受 `attack_budget` / `victim_runtime_bundle`
  - 输出 `attack_budget_manifest` / `victim_runtime_bundle_manifest`
- `wrappers/baseline_attack_wrapper.py`
  - 每个方法运行上下文都生成并记录 `attack_budget_contract`
  - method-level 输出包含 `attack_budget_manifest`
- `adapters/glocim/wrappers/glocim_loader_wrapper.py`
  - runtime manifest 同步导出 `victim_runtime_bundle`
- `victims/glocim_victim_gateway.py`
  - stage1 报告输出 `victim_runtime_bundle`

## 4. 测试覆盖

Phase 0 对象与接线覆盖在：

- `tests/test_attack_contracts.py`
- `tests/test_minimal_attack_pipeline.py`
- `adapters/glocim/tests/test_glocim_loader_wrapper.py`
