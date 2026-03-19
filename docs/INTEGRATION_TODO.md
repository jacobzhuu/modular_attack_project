# Integration TODO

本文档只记录“统一设计阶段”的接入待办，不代表已经开始整合实现。

当前约束：

- 不修改 `adapters/hia/*`
- 不修改 `adapters/ddsp/*`
- 不向主攻击流程写入实现代码
- 当前目标只是在文档和接口层把接入顺序、边界和依赖关系定清楚

当前进度：第一版低风险整合

- [x] 已开始 `MIND-small` 第一版接入，目标是让真实新闻数据进入 heuristic minimal pipeline
- [x] 已开始 `Adressa` 第一版接入，目标是验证真实 raw 新闻日志是否可复用当前 interaction schema / timing / graph builder 边界
- [x] 已固定 Adressa 第一版默认建议：`session_gap_seconds=1800`、`bucket_size=1800`、`time_bucket_mode=fixed_window`
- [x] 已新增 `docs/ADRESSA_ID_ALIGNMENT.md`，明确 raw article id -> processed numeric news id 的保守对齐策略
- [x] 已新增 `docs/ADRESSA_SENSITIVITY_NOTES.md`，固定 `session_gap_seconds × bucket_size` 的扫描结论
- [x] 已新增 `docs/MINIMAL_VICTIM_BASELINE.md`，固定 Adressa 第一版最小 victim baseline 的 scoring、target 规则与 clean/attacked 对比边界
- [x] 已新增 `wrappers/victim_baseline_wrapper.py`，把 Adressa 接成第一版最小 ranking-level victim baseline
- [x] 已新增 `docs/TARGET_AND_SEED_STABILITY.md`，固定 target set 与 seed stability 的报告边界
- [x] 已补 `top-N target` 与 `multi-seed` 稳定性报告，使当前 Adressa minimal victim baseline 足以支撑第一版小主表
- [x] 已新增 `docs/BUDGET_CURVE_NOTES.md`，固定第一版 budget axis、realized budget 统计与 budget–impact 解释口径
- [x] 已补第一版 Adressa budget curve，可支撑论文第一版主图
- [x] 已新增 `docs/STEALTH_AND_COLLATERAL_NOTES.md`，固定第一版 budget–effectiveness–stealth–collateral 解释口径，并把 operating region 收敛到 `budget=2~3`
- [x] 已固定 `MIND-small` 第一版时间近似策略，默认使用 `history_time_mode = fixed_backward_step`
- [x] 已固定 graph builder 默认 time bucket 为 `fixed_window + bucket_size=3600`，`placeholder_zero` 不再推荐为默认值
- [x] 已让 injected payload 默认按 `anchor_event_time` 对齐，不再默认使用 `0/1/2` 占位时间
- [x] 已新增 `docs/MIND_TIME_HEURISTICS.md`，明确 MIND 时间近似规则与 injected 时间对齐策略
- [x] 已新增 `wrappers/bridge_wrapper.py`，提供可调用的 HIA bridge 结构包装层
- [x] 已新增 `wrappers/timing_wrapper.py`，提供可调用的 HIA timing / budget 包装层
- [x] 已新增 `wrappers/ddsp_objective_wrapper.py`，提供当前 DDSP 最小 objective 入口
- [x] 已新增 `wrappers/ddsp_sequence_wrapper.py`，提供当前 DDSP 最小 sequence generation 入口
- [x] 已新增 `wrappers/ddsp_rerank_wrapper.py`，提供当前 DDSP 最小 rerank 入口
- [x] 已新增 `wrappers/ddsp_writer_wrapper.py`，提供当前 DDSP 最小 writer 入口
- [x] 已新增 `wrappers/log_write_wrapper.py`，提供当前 interaction-format 规范化入口
- [x] 已新增 `wrappers/graph_update_wrapper.py`，提供当前 graph-input 合并入口
- [x] 已新增 `wrappers/graph_builder_wrapper.py`，提供当前最小 graph builder 入口
- [x] 已新增 `docs/GRAPH_BUILDER_SPEC.md`，固定 graph builder 的默认模式、time bucket 与边聚合规则
- [x] 已新增 `configs/graph_builder_default.json`，固定第一版 graph builder 默认配置
- [x] 已新增 `wrappers/alignment_scorer_wrapper.py`，固定 scorer/alignment 的最小 wrapper 边界
- [x] 已新增 `docs/SCORER_ALIGNMENT_SPEC.md`，固定 scorer/alignment 的输入输出契约与 heuristic fallback 规则
- [x] 已新增 `pipelines/minimal_attack_pipeline.py`，提供第一版 heuristic mode 最小主流程
- [x] 已新增 `interfaces/pipeline_interface.py`，提供主流程 thin interface
- [x] 已新增 `configs/pipeline_default.json`，固定第一版主流程默认配置
- [x] 已新增 `data_prep/prepare_mind.py`，把 `MIND-small` 原始 `behaviors/news` 映射到 interaction schema
- [x] 已新增 `docs/MIND_INTEGRATION.md`，说明 MIND-small 的第一阶段接入方式
- [x] 已新增 `wrappers/payload_wrapper.py`，提供可调用的 DDSP placeholder payload 契约包装层
- [x] 已新增 `docs/INTERACTION_SCHEMA.md`，固定 interaction schema 与 graph builder 最小要求
- [x] `interfaces/bridge_interface.py` 和 `interfaces/timing_interface.py` 已改为 very thin wrapper
- [x] `interfaces/payload_interface.py` 已固定 placeholder payload 契约
- [x] 已新增最小 smoke tests 与 demo 脚本
- [ ] 下一步先决定是否把现有 heuristic pipeline 升级为真实 scorer_backed，再进入真正 global click graph builder、victim 重训与训练闭环接入
- [x] `Adressa` 已进入第一阶段真实数据接入，当前优先验证 raw time / session / fixed_window 是否可复用，不涉及 victim training
- [x] `Adressa` 已获得第一条 `clean vs attacked` ranking-level signal，但 victim 仍是最小 co-vis baseline，不是最终论文 victim
- [x] 当前 budget curve 已补 stealth / collateral 更细指标，`budget=2~3` 可作为第一版推荐 operating region
- [x] repaired baseline comparison 已完成，默认 Ours 已从 `Ours-current` 切换为 `Ours-target-boost-low`
- [x] repaired baseline 主结果表当前固定为：主点 `budget=2`，补充点 `budget=3`
- [x] 当前主方法定位已收敛为：`competitive structured attack with lower perturbation`
- [x] 已新增论文第一版骨架、图表规划、claim ledger，以及统一的 paper table / figure 导出脚本

推荐执行顺序：

1. 先接 HIA 的 `bridge-structure modeling` 与 `timing / budget allocation`
2. 再接 DDSP 的 `payload generation / injection`
3. 最后定义三模块之间的串联方式和统一数据流

## 1. 先接 HIA 哪些内容

- [x] [低风险优先项] 明确 `bridge_interface.py` 的输入输出契约，至少固定图输入、节点表输入、候选桥接节点输出、评分表输出。
- [x] [低风险优先项] 明确 `timing_interface.py` 的输入输出契约，至少固定事件流输入、候选节点输入、总预算输入、预算结果输出。
- [x] [低风险优先项] 把 HIA 侧第一版只支持“静态图快照”的范围写入设计说明，暂时不承诺动态图在线重算。
- [ ] 梳理 HIA 中计划承接的 bridge 相关源逻辑边界，只保留 community detection、attraction scoring、bridge scoring 三类能力。
- [ ] 梳理 HIA 中计划承接的 timing 相关源逻辑边界，只保留 temporal importance scoring，不把 surrogate 训练链一起带入。
- [x] 定义 HIA 侧第一版中间产物格式，至少包括 `community_id`、`bridge_score`、`attraction_score`、`candidate_nodes`。
- [x] 定义 timing 侧第一版中间产物格式，至少包括 `temporal_importance`、`window_budgets`、`node_budgets`、`timestamp_priors`。
- [ ] 明确 HIA 第一版不做的内容，包括动态图重算、pair-level 自适应反馈、HIA surrogate sidecar。
- [x] 写清楚 HIA 第一版的验收标准，至少包括“能够输出候选桥接节点表”和“能够输出预算分配结果”。

## 2. 再接 DDSP 哪些内容

- [x] [低风险优先项] 明确 `payload_interface.py` 的输入输出契约，至少固定 `target_item`、`bridge_candidates`、`timing_allocations`、`待注入记录`。
- [x] [低风险优先项] 先把 DDSP 第一版 payload 内部输出限制为 dependency-free 内存记录表 `list[dict]`，暂不承诺复杂图事件回写。
- [x] [低风险优先项] 把 DDSP payload generation 再压缩一层，拆成：
  - `payload_wrapper`: 契约与调度层
  - DDSP 内核四层：`ddsp_objective_wrapper` / `ddsp_sequence_wrapper` / `ddsp_rerank_wrapper` / `ddsp_writer_wrapper`
- [x] [低风险优先项] 把 payload 输出继续接到后处理两层：
  - `log_write_wrapper`: `payload_records -> injected_interactions`
  - `graph_update_wrapper`: `base_interactions + injected_interactions -> merged_interactions + graph_inputs + graph_update_manifest`
- [x] [低风险优先项] 再把 graph-input 边界压成独立 builder：
  - `graph_builder_wrapper`: `interactions -> graph_edges + graph_nodes + graph_builder_manifest`
- [x] [低风险优先项] 把 DDSP objective 再压缩一层，拆成：
  - `ddsp_objective_wrapper`: 最小 objective 入口
  - `ddsp_sequence_wrapper`: 显式消费 objective 结果
- [x] [低风险优先项] 把 DDSP rerank 再压缩一层，拆成：
  - `ddsp_sequence_wrapper`: 先产出候选序列
  - `ddsp_rerank_wrapper`: 再执行多样性与重复控制
- [ ] [低风险优先项] 明确 DDSP 第一版只接 greedy sequence generation，不把 beam search 作为首批依赖。
- [ ] 梳理 DDSP 中计划承接的 payload 相关边界，只保留 objective、sequence generation、rerank、writer 四类能力。
- [ ] 写清楚 DDSP 中哪些部分只作为参考，不进入统一工程第一版，包括 `SELFRec.py` 总控、黑盒训练流程、历史攻击变体文件。
- [x] 定义 DDSP 第一版最小 payload 对象格式，至少包括 `sybil_id`、`item_id`、`event_time`、`role`、`source_anchor`。
- [x] 定义 DDSP 第一版最小 objective 对象格式，至少包括 `target_item`、`anchors`、`budget_limit`、`preferred_items`、`objective_terms`。
- [x] 让 objective_terms 至少显式承载 DDSP 语义键：
  - `target_promotion`
  - `preferred_preservation`
  - `diversity_term`
- [x] 定义 DDSP 第一版 rerank 输入输出格式，明确 `sequence_rows + objective_plan -> reranked rows`，并让 `diversity_term` 真实影响 target/filler 结果。
- [x] 定义 DDSP 第一版 writer 输出格式，明确 `payload_rows -> payload_records + payload_manifest`，并固定最小 manifest 字段。
- [x] 定义 interaction-format 输出格式，明确每条 injected interaction 至少包含 `user_id`、`item_id`、`timestamp`、`source`、`role`。
- [x] 定义 graph-input 输出格式，明确 `merged_interactions + graph_inputs + graph_update_manifest` 的最小字段集合。
- [x] 定义 graph builder 输出格式，明确 `graph_edges + graph_nodes + graph_builder_manifest` 的最小字段集合。
- [x] [低风险优先项] 固定 graph builder 默认模式为 `co_visit_item_item`，并把 `bipartite` 保留为备选模式。
- [x] [低风险优先项] 固定 graph builder 的 source 枚举、time bucket 与边聚合规则，并用默认 JSON 配置固化。
- [x] [低风险优先项] 固定 scorer/alignment 的统一输入输出契约，并明确同时支持 `heuristic` 与 `scorer_backed` placeholder。
- [x] [低风险优先项] 让 `ddsp_objective_wrapper.py` 可以可选消费 `alignment_scores`，但保持接口向后兼容。
- [x] [低风险优先项] 固定第一版 heuristic mode 主流程，明确闭环终点是 `payload -> interactions -> graph_inputs`，不是 victim training。
- [x] [低风险优先项] 让 MIND 的 `history` 时间近似与 graph builder 时间桶规则先收敛，再讨论 `Adressa` 扩展。
- [x] [低风险优先项] 已把 `Adressa` 接到现有 heuristic minimal pipeline，并优先使用真实 raw 时间而不是 placeholder 近似。
- [x] [低风险优先项] 已把 Adressa 的 raw->processed id 对齐策略与 unresolved 边界固定为可审计规则，不使用模糊匹配黑盒。
- [x] [低风险优先项] 已把 Adressa 的默认值冻结为 `1800/1800`，并明确 `3600` 会过度压缩当前 sample 的时间结构。
- [ ] 明确 DDSP 第一版是否需要 victim scorer adapter，如果不需要，则在设计文档中写明“先用无 scorer 或外部 scorer 占位”。
- [ ] 写清楚 DDSP 第一版不做的内容，包括 beam generation、完整 surrogate 训练闭环、复杂设备与路径管理。
- [x] 写清楚 DDSP 第一版的验收标准，至少包括“能够输出待注入记录”。
- [x] 明确 objective 当前哪些部分已经部分接近真实 DDSP，哪些部分仍是 placeholder。
- [x] 下一步接入顺序明确为：
  - 先统一 repaired baseline 的主结果表口径
  - 再决定是否把 heuristic pipeline 升级为真实 scorer-backed
  - 最后再进入第二个 victim family、真正 global click graph builder / victim 重训 与真实 DDSP 训练闭环

## 3. 最后如何把三模块串起来

- [ ] [低风险优先项] 统一三模块之间的四类核心中间对象名称和字段：`StructureProfile`、`TimingPlan`、`PayloadPlan`、`InjectionResult`。
- [x] [低风险优先项] 固定当前最小主链条顺序：`heuristic alignment -> objective -> sequence -> rerank -> writer -> interaction-format -> graph builder`。
- [ ] [低风险优先项] 固定第一版 source of truth，明确注入结果优先以“内存对象 + manifest 描述”表达，文本落盘作为可选输出。
- [ ] 定义 `target_spec` 的统一语义，明确第一版到底以 target item 为主，还是同时支持 node / pair。
- [ ] 定义 `anchors` 的统一语义，明确它来自桥接节点、候选 pair，还是 target 周边高吸引节点。
- [ ] 定义 budget 的统一表达，明确 fake user 数量、序列长度、窗口预算、节点预算如何放进同一个对象。
- [ ] 定义 bridge 输出到 payload 输入的映射规则，明确 bridge node 如何转换成 DDSP 可消费的 anchors 或 candidate pool。
- [ ] 定义 timing 输出到 payload 输入的映射规则，明确时间预算如何约束生成长度、时间戳先验或注入批次。
- [ ] 明确第一版端到端闭环的成功标准，至少包括“数据流能串通”和“输出对象字段完整可检查”。
- [ ] 明确第二版以后再讨论的问题，包括动态图反馈、在线重算、bridge-aware pair generation、timestamp-aware payload。
- [x] 明确进入主流程接线前置条件：
  - interaction schema 与 source 枚举需要和目标项目正式对齐
  - 如果要超出当前 heuristic pipeline，需要先决定是否引入真实 scorer-backed
  - 真正 global click graph builder / victim 重训 的接入入口需要提前定清

## 建议的最小执行顺序

- [ ] 先完成 HIA 与 DDSP 两侧接口契约文档对齐。
- [ ] 再完成四类中间对象字段表。
- [ ] 再完成第一版端到端数据流说明。
- [ ] 最后再决定哪些 TODO 进入实现阶段。
