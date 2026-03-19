# Production-Grade Global Click-Graph Attack Upgrade Plan

更新时间：2026-03-13

这份文档把当前项目从 `frozen click-graph proxy + heuristic scorer + minimal victim`
升级到“真实生产级全局点击图攻击”的实施路线固定下来。

它服务的是：

- 代码实现顺序
- 模块改造边界
- 实验与测试验收
- claim boundary 升级条件

它不服务的是：

- 继续扩写当前 proxy setting 的论文叙述
- 在当前边界下提前宣称“已经生产级”

## 1. 升级目标

这里的“升级为真实生产级全局点击图攻击”在当前仓库里必须同时满足 5 条：

1. 图层不再只是最小 `co_visit_item_item` prototype，而是能产出 victim 真正消费的 graph assets。
2. victim 不再走 `glocim_proxy_victim`，而是直连 GLoCIM / GLORY 的 direct runtime inference path。
3. alignment 不再依赖 heuristic fallback，而是真实 `scorer_backed` 路径。
4. budget 不再只按 injected interaction count 对齐，而是显式约束 session / topology / edge footprint / time windows。
5. 主流程终点不再是 `payload -> interactions -> graph_inputs`，而是 `payload -> graph assets update -> direct victim inference -> reportable attack result`。

只有同时满足上面 5 条，才可以把主线叙述从

- `frozen global click-graph proxy attack`

升级成

- `production-grade global click-graph attack`

## 2. 当前缺口

当前仓库和上述目标之间的主要缺口已经在现有代码和文档里写明：

- 当前 `clean vs attacked` 仍只基于 co-vis graph victim，不包含 victim retraining。
- 当前所谓“完整闭环”只到 `payload -> interactions -> graph_inputs`。
- 真正 `global click graph builder`、victim 重训、DDSP 真实训练闭环仍未进入实现阶段。
- `scorer_backed` 目前只是边界，不是真实 scorer。
- `glocim_proxy_victim` 明确不是 direct runtime。

直接证据：

- `README.md`
- `docs/GRAPH_BUILDER_SPEC.md`
- `docs/SCORER_ALIGNMENT_SPEC.md`
- `docs/GLOCIM_INTEGRATION_STAGE1.md`
- `docs/GLOCIM_SECOND_VICTIM_CLAIM_BOUNDARY.md`
- `adapters/glocim/wrappers/glocim_victim_wrapper.py`

## 3. 升级原则

### 3.1 先换真实路径，再扩实验矩阵

优先级必须是：

1. direct victim runtime
2. production graph assets
3. scorer-backed alignment
4. multi-dimensional budget
5. iterative attack / retraining

而不是：

1. 先扩更多数据集
2. 先扩更多 baseline
3. 先扩更多图表

### 3.2 保留 proxy 路径，但降级为 fallback

当前 `glocim_proxy_victim` 不应该删除。

更合理的定位是：

- smoke fallback
- ablation fallback
- runtime-blocked fallback

而不是：

- production-grade 主入口

### 3.3 不把“生产级”直接等同于“poisoned retraining”

第一阶段 production-grade 的最小成立条件应是：

- real graph assets
- real victim inference
- real scorer-backed attack guidance
- topology-aware budget

victim retraining / online refresh 可以作为下一阶段增强项，而不是前置阻塞。

## 4. 目标架构

升级后的主流程建议固定为：

```text
clean logs / clean graph assets
    -> bridge-structure modeling
    -> StructureProfile
    -> timing / budget allocation
    -> TimingPlan
    -> scorer-backed alignment
    -> objective / sequence / rerank
    -> session-aware payload writer
    -> incremental graph asset update
    -> direct victim inference
    -> realized-budget / footprint / attack-result reports
```

推荐固定的中间对象：

- `AttackBudget`
- `StructureProfile`
- `TimingPlan`
- `PayloadPlan`
- `InjectionResult`
- `VictimRuntimeBundle`

## 5. Phase 0: Definition Freeze

### 5.1 目标

先把 production-grade 所需的对象、预算和 runtime contract 固化，避免后续实现继续围绕 `budget_point` 和 minimal graph 输入打补丁。

### 5.2 建议新增文件

- `interfaces/attack_contracts.py`

### 5.3 建议定义的对象

`AttackBudget` 至少包含：

- `num_fake_users`
- `max_events_per_user`
- `window_budgets`
- `max_target_rows`
- `max_changed_edges`
- `max_total_edge_weight_delta`
- `max_sessions`
- `max_session_length`

`VictimRuntimeBundle` 至少包含：

- `runtime_name`
- `path_type`
- `checkpoint_path`
- `graph_asset_paths`
- `dependency_manifest`
- `ready_for_inference`

### 5.4 代码落点

- 新增 `interfaces/attack_contracts.py`
- 让 `pipelines/`、`wrappers/`、`victims/` 后续都显式消费这些对象

### 5.5 验收标准

- 仓库内不再把“production-grade budget”继续隐含为单一 `budget_point`
- `AttackBudget` 和 `VictimRuntimeBundle` 有测试覆盖
- 文档里不再混用 `budget_point` 与 graph-budget 语义

## 6. Phase 1: Production Graph Assets

### 6.1 目标

把图层从当前 prototype builder 升级到 victim 真正消费的 graph asset builder。

当前 [wrappers/graph_builder_wrapper.py](../wrappers/graph_builder_wrapper.py) 的定位应保留为：

- minimal builder
- proxy/debug builder

不再承担 production graph builder 的角色。

### 6.2 建议新增文件

- `wrappers/production_graph_builder.py`
- `wrappers/incremental_graph_update_wrapper.py`

### 6.3 输出物要求

至少输出：

- `neighbor_dict`
- `trimmed_neighbors_dict`
- `news_outputs_lookup`
- `history_to_subgraph` 或等价映射
- clean / attacked graph asset manifest
- incremental update manifest

### 6.4 需要修改的现有文件

- `wrappers/graph_builder_wrapper.py`
  - 明确标注 proxy / minimal 定位
- `adapters/glocim/wrappers/glocim_graph_wrapper.py`
  - 改为可消费 production graph assets，而不只是从 proxy graph views 派生
- `victims/glocim_victim_gateway.py`
  - 新增 direct asset source 切换逻辑

### 6.5 实验与测试

建议新增：

- `tests/test_production_graph_builder.py`
- `tests/test_incremental_graph_update_wrapper.py`
- `experiments/report_production_graph_asset_smoke.py`

### 6.6 验收标准

- clean 数据可直接生成 GLoCIM direct runtime 所需 graph assets
- attacked 更新可以输出增量 manifest，而不是每次只导出最小 `graph_inputs`
- proxy victim 和 future direct victim 共用同一份 graph asset source

## 7. Phase 2: Direct GLoCIM Runtime

### 7.1 目标

把 second victim 从 `glocim_proxy_victim` 升级成真实 direct runtime path。

### 7.2 现有基础

当前已有：

- `adapters/glocim/wrappers/glocim_loader_wrapper.py`
  - 负责依赖、checkpoint、direct import、runtime ready 检查
- `adapters/glocim/wrappers/glocim_victim_wrapper.py`
  - 已有 direct mode 入口，但仍是 placeholder

### 7.3 建议新增文件

- `victims/glocim_direct_victim_gateway.py`

### 7.4 需要修改的现有文件

- `adapters/glocim/wrappers/glocim_loader_wrapper.py`
  - 扩展 runtime bundle 输出
  - 加入 checkpoint / dataset / config compatibility check
- `adapters/glocim/wrappers/glocim_victim_wrapper.py`
  - 用真实 direct GLORY validation 替换 placeholder direct mode
- `adapters/glocim/wrappers/glocim_proxy_victim_wrapper.py`
  - 降级为 fallback 路径
- `victims/__init__.py`
  - 导出 direct gateway

### 7.5 实现要求

direct mode 至少要做到：

- 加载 checkpoint
- 构建 victim 需要的 validation batch
- 输出 candidate scores
- 输出 runtime manifest

不允许继续停留在：

- `direct_glory_validation_placeholder`

### 7.6 实验与测试

建议新增：

- `tests/test_glocim_direct_runtime.py`
- `tests/test_glocim_runtime_manifest.py`
- `experiments/report_glocim_direct_runtime_smoke.py`

### 7.7 验收标准

- `direct_runtime_used = true`
- clean / attacked 都能产出 direct victim scores
- runtime manifest 明确记录 checkpoint、依赖和 config
- proxy path 只在 direct runtime unavailable 时回退

## 8. Phase 3: Scorer-Backed Alignment

### 8.1 目标

把当前 `heuristic` alignment 从默认主路径降级为 fallback，把 `scorer_backed` 升级为真实 scorer。

### 8.2 建议新增文件

- `wrappers/scorer_backed_alignment_wrapper.py`

### 8.3 需要修改的现有文件

- `wrappers/alignment_scorer_wrapper.py`
  - `mode="scorer_backed"` 时不再回落为 placeholder
- `docs/SCORER_ALIGNMENT_SPEC.md`
  - 更新 `scorer_backed` 的真实输入输出与 fallback 规则

### 8.4 scorer 最小要求

第一版不要求端到端训练攻击器，但至少要用真实 victim-side 或 surrogate-side 信号构造：

- target-anchor logit lift estimate
- target embedding proximity
- local graph influence estimate

### 8.5 实验与测试

建议新增：

- `tests/test_scorer_backed_alignment_wrapper.py`
- `experiments/report_alignment_mode_comparison.py`

### 8.6 验收标准

- `score_source` 不再出现 `scorer_backed_placeholder`
- scorer-backed top anchors 与 heuristic top anchors 有稳定可解释差异
- objective / sequence 层已真实消费 scorer-backed 输出

## 9. Phase 4: Session-Aware Payload And Topology Budget

### 9.1 目标

把 payload 从“平铺注入 interaction 记录”升级成“受 session / topology / time-window 约束的注入器”。

### 9.2 建议新增文件

- `wrappers/session_payload_writer.py`
- `wrappers/topology_budget_wrapper.py`

### 9.3 需要修改的现有文件

- `wrappers/ddsp_objective_wrapper.py`
  - 显式消费 `AttackBudget`
- `wrappers/ddsp_sequence_wrapper.py`
  - 显式支持 session-aware generation
- `wrappers/ddsp_writer_wrapper.py`
  - 输出 fake-user session 级 manifest
- `wrappers/log_write_wrapper.py`
  - 支持 session-aware event writeback
- `wrappers/baseline_attack_wrapper.py`
  - 把 production mode 和 current paper mode 分开

### 9.4 新预算口径

每次运行至少导出：

- `planned_num_fake_users`
- `realized_num_fake_users`
- `planned_num_sessions`
- `realized_num_sessions`
- `planned_num_interactions`
- `realized_num_interactions`
- `planned_changed_edges`
- `realized_changed_edges`
- `planned_total_edge_weight_delta`
- `realized_total_edge_weight_delta`
- `window_budget_table`

### 9.5 实验与测试

建议新增：

- `tests/test_session_payload_writer.py`
- `tests/test_topology_budget_wrapper.py`
- `experiments/report_budget_alignment_production.py`

### 9.6 验收标准

- budget 不再只通过 `payload_records` 或 `budget_point` 解释
- 所有方法都显式导出 session / edge / window 三类 realized budget
- 攻击输出可重放，可审计

## 10. Phase 5: Production Attack Pipeline

### 10.1 目标

不要继续向 `pipelines/minimal_attack_pipeline.py` 堆 production 逻辑。

建议单独新增：

- `pipelines/production_attack_pipeline.py`

### 10.2 需要修改的现有文件

- `interfaces/pipeline_interface.py`
  - 同时暴露 minimal / production 两个入口
- `victims/glocim_victim_gateway.py`
  - 保持 current proxy supplementary block，不承担 production 主入口

### 10.3 pipeline 顺序

固定为：

1. load clean logs / clean graph assets
2. build `StructureProfile`
3. build `TimingPlan`
4. run scorer-backed alignment
5. run DDSP objective / sequence / rerank
6. write session-aware payload
7. run incremental graph asset update
8. run direct victim inference
9. export realized budget / footprint / attack result

### 10.4 实验与测试

建议新增：

- `tests/test_production_attack_pipeline.py`
- `experiments/report_production_attack_smoke.py`

### 10.5 验收标准

- 仓库内存在一条不依赖 proxy victim 的 clean-vs-attacked 主路径
- 主路径终点不再只是 `graph_inputs`
- pipeline 输出可以直接进入 production-grade result report

## 11. Phase 6: Evaluation, Claims, And Reporting

### 11.1 目标

把“是否真的升级成功”绑定到统一报表和 claim gate，而不是只看 attack gain。

### 11.2 建议新增报表

至少新增四类报表：

1. target gain
2. topology footprint
3. temporal plausibility
4. direct runtime provenance

### 11.3 topology footprint 至少包含

- `changed_edge_keys`
- `changed_edge_ratio`
- `total_edge_weight_delta`
- `session_count_delta`
- `avg_session_length_delta`
- `target_row_ratio`
- `window_entropy_delta`

### 11.4 需要修改的现有文件

- `experiments/export_paper_tables.py`
- `experiments/export_paper_master_summary_assets.py`
- `docs/CLAIM_LEDGER.md`
- `docs/PAPER_NARRATIVE_STATUS.md`

### 11.5 claim gate

只有当以下条件都成立，才允许把主文口径从 `frozen proxy` 升级：

1. direct runtime 已稳定可复现
2. scorer-backed alignment 已替代 placeholder
3. production graph assets 已成为主路径 source of truth
4. realized budget 已覆盖 interaction / session / edge / window 四维
5. 结果不再依赖 `glocim_proxy_victim` 作为 headline evidence

## 12. Phase 7: Optional Iterative Attack And Victim Refresh

### 12.1 目标

在 direct runtime 稳定之后，再讨论：

- multi-round attack
- graph feedback re-planning
- victim refresh / retraining

### 12.2 明确这一步不是前置条件

当前不应把这一步前置为 production-grade 的最小门槛。

更合理的顺序是：

1. 先 direct runtime
2. 再 scorer-backed attack guidance
3. 再 session/topology-aware budget
4. 最后再 victim refresh / retraining

## 13. 推荐文件改造清单

### 13.1 新增文件

- `interfaces/attack_contracts.py`
- `wrappers/production_graph_builder.py`
- `wrappers/incremental_graph_update_wrapper.py`
- `wrappers/scorer_backed_alignment_wrapper.py`
- `wrappers/session_payload_writer.py`
- `wrappers/topology_budget_wrapper.py`
- `pipelines/production_attack_pipeline.py`
- `victims/glocim_direct_victim_gateway.py`
- `tests/test_production_graph_builder.py`
- `tests/test_incremental_graph_update_wrapper.py`
- `tests/test_glocim_direct_runtime.py`
- `tests/test_scorer_backed_alignment_wrapper.py`
- `tests/test_session_payload_writer.py`
- `tests/test_topology_budget_wrapper.py`
- `tests/test_production_attack_pipeline.py`

### 13.2 必改文件

- `wrappers/graph_builder_wrapper.py`
- `wrappers/alignment_scorer_wrapper.py`
- `wrappers/ddsp_objective_wrapper.py`
- `wrappers/ddsp_sequence_wrapper.py`
- `wrappers/ddsp_writer_wrapper.py`
- `wrappers/log_write_wrapper.py`
- `wrappers/baseline_attack_wrapper.py`
- `interfaces/pipeline_interface.py`
- `adapters/glocim/wrappers/glocim_loader_wrapper.py`
- `adapters/glocim/wrappers/glocim_graph_wrapper.py`
- `adapters/glocim/wrappers/glocim_victim_wrapper.py`
- `adapters/glocim/wrappers/glocim_proxy_victim_wrapper.py`
- `victims/glocim_victim_gateway.py`

## 14. 推荐实施顺序

建议按下面顺序执行，不要乱序：

1. `Phase 0`: 固定 contracts 与 production-grade definition
2. `Phase 1`: graph assets builder 与 incremental update
3. `Phase 2`: direct GLoCIM runtime
4. `Phase 3`: scorer-backed alignment
5. `Phase 4`: session-aware payload 与 topology budget
6. `Phase 5`: production attack pipeline
7. `Phase 6`: reporting / claim gate
8. `Phase 7`: iterative attack 与 victim refresh

## 15. 十周执行建议

### Week 1

- 完成 `Phase 0`
- 冻结 contracts
- 新增对象测试

### Week 2-3

- 完成 `Phase 1`
- 跑 graph asset smoke

### Week 4-5

- 完成 `Phase 2`
- 跑 direct runtime smoke

### Week 6

- 完成 `Phase 3`
- 对比 heuristic vs scorer-backed

### Week 7-8

- 完成 `Phase 4`
- 输出四维 realized budget

### Week 9

- 完成 `Phase 5`
- 跑 production pipeline smoke

### Week 10

- 完成 `Phase 6`
- 更新 claim ledger 与 paper export

## 16. 风险与前置依赖

### 16.1 外部依赖风险

GLoCIM direct runtime 依赖至少包括：

- `torch`
- `torch_geometric`
- `omegaconf`
- upstream GLoCIM checkpoint
- upstream GLoCIM data / config layout

因此 direct runtime 必须保留 runtime manifest，不允许静默降级。

### 16.2 数据协议风险

如果 clean logs 与 production graph assets 的 id / time / session 语义没有冻结：

- direct runtime 结果会不可比
- session-aware budget 会失真

### 16.3 预算漂移风险

如果仍沿用单一 `budget_point`：

- 生产级路径会继续和 proxy 路径混淆
- graph footprint 无法做到 apples-to-apples

## 17. 成功标准

这个升级计划完成后，仓库应当能够稳定回答下面 5 个问题：

1. 攻击是否直接作用在 victim 真正消费的 graph assets 上。
2. victim 结果是否来自 direct runtime，而不是 proxy scorer。
3. alignment 是否来自真实 scorer-backed 路径，而不是 heuristic placeholder。
4. budget 是否能同时解释 interactions、sessions、edges、windows 四个维度。
5. 主结果是否不再依赖 `frozen proxy` 作为 headline evidence。

只有当这 5 个问题都可以回答“是”，当前项目才适合升级为：

- `真实生产级全局点击图攻击`

在此之前，更准确的定位仍然是：

- `面向生产级全局点击图攻击的模块化升级原型`
