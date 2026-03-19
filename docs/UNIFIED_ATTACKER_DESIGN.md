# Unified Attacker Design

本文档描述当前仓库的统一攻击器设计方向。目标不是复刻原始 HIA 或 DDSP 的整仓逻辑，而是把两边最有价值的能力抽出来，重组成一个面向全局点击图推荐攻击的模块化攻击器。

当前阶段仍是“统一设计第一阶段”：

- 已完成 HIA / DDSP 的抽取边界梳理
- 已建立 `adapters/`、`interfaces/` 与 `wrappers/` 的低风险整合骨架
- 尚未完成端到端实现与运行闭环

设计主线只围绕三个模块展开：

1. `bridge-structure modeling`
2. `timing / budget allocation`
3. `payload generation / injection`

相关背景材料见：

- [docs/GRAPH_BUILDER_SPEC.md](./GRAPH_BUILDER_SPEC.md)
- [docs/INTERACTION_SCHEMA.md](./INTERACTION_SCHEMA.md)
- [docs/SCORER_ALIGNMENT_SPEC.md](./SCORER_ALIGNMENT_SPEC.md)
- [docs/hia_notes/HIA_EXTRACTION_MANIFEST.md](./hia_notes/HIA_EXTRACTION_MANIFEST.md)
- [docs/hia_notes/HIA_ADAPTATION_PLAN.md](./hia_notes/HIA_ADAPTATION_PLAN.md)
- [docs/ddsp_notes/DDSP_EXTRACTION_MANIFEST.md](./ddsp_notes/DDSP_EXTRACTION_MANIFEST.md)
- [docs/ddsp_notes/DDSP_ADAPTATION_PLAN.md](./ddsp_notes/DDSP_ADAPTATION_PLAN.md)

## 1. Bridge-Structure Modeling

### 模块目标

这个模块负责从全局交互图中抽出“结构上值得打的位置”，为后续预算分配和 payload 生成提供结构约束。

推荐输出至少包含：

- `community_id`
- `bridge_score`
- `attraction_score`
- `candidate_nodes`

### 当前可用的 adapter 文件

- `adapters/hia/bridge_helpers.py`
- `interfaces/bridge_interface.py`

当前状态说明：

- 这两个文件目前都还是占位文件
- 它们的价值主要在于先把接口边界钉住

### 主要来自 HIA 还是 DDSP

结论：

- 主要来自 HIA
- DDSP 没有成型的 `bridge-structure modeling` 模块
- DDSP 最多只能提供注入后结构变化的分析视角，不适合承担结构建模主干

### 可以直接复用什么

这个模块里，严格意义上的“直接复用”很少。

- 当前仓库内没有可直接运行的 bridge 实现
- 从原始 HIA 看，也不建议把整段攻击器直接复制进来
- 对 bridge 模块本身，现阶段更接近“没有直接复用项”

如果只讨论思路上最接近可直接保留的部分，那么只有：

- HIA 对社区划分和高吸引节点筛选的整体思路

但这些仍不应视为“直接接入即可用”的代码资产。

### 需要包一层复用什么

推荐包一层复用的，是 HIA 里的结构 helper 逻辑，尤其是：

- `convert_to_networkx`
- `detect_communities_louvain`
- `find_high_attraction_nodes`
- `find_bridge_nodes`

包一层的原因：

- HIA 原实现耦合了自己的图格式和攻击器控制流
- 输出语义不够中立，不能直接作为统一工程的公共契约
- 当前 bridge 定义更像“高介数节点筛选”，还不是严格的 inter-community bridge model

因此推荐通过 `interfaces/bridge_interface.py` 把输出统一成：

```python
BridgeProfile(
    node_id=...,
    community_id=...,
    bridge_score=...,
    attraction_score=...,
)
```

### 哪些地方必须重写

这个模块必须重写的部分包括：

- 图输入适配层
  - 统一工程不能直接依赖 HIA 的 DataFrame / CSR 私有格式
- bridge 输出契约
  - 必须改成统一的结构对象，而不是直接暴露 HIA 内部中间变量
- pair 级别的 bridge 候选生成
  - HIA 现有逻辑能找“重要点”，但还不能稳定地产生“跨社区候选 pair”
- community-aware 结构约束
  - 需要明确 payload 模块到底消费节点、边，还是 item 对
- 动态图支持
  - HIA 当前逻辑更接近静态快照上的结构打分，动态图更新策略需要单独设计

## 2. Timing / Budget Allocation

### 模块目标

这个模块负责回答两个问题：

- 何时打
- 预算怎么分

它应当把总预算拆成可执行的时间预算和节点预算，例如：

- 每个时间窗口的预算
- 每个 community 的预算
- 每个候选节点或候选 pair 的预算

### 当前可用的 adapter 文件

- `adapters/hia/temporal_importance.py`
- `interfaces/timing_interface.py`

当前状态说明：

- 这两个文件目前也还是占位文件
- 但从模块职责上看，它们已经明确了 timing 应独立于 payload 生成器存在

### 主要来自 HIA 还是 DDSP

结论：

- 主要来自 HIA
- DDSP 只有超参层面的阶段调度和预算控制点
- DDSP 没有独立的时间重要性模型，也没有真正成型的 budget allocator

### 可以直接复用什么

这个模块里最明确的直接复用对象，是 HIA 的时间重要性打分器：

- `hia/temporal_metrics.py`

可直接复用的原因：

- 逻辑独立
- 依赖少
- 输入输出相对清晰

第一版推荐直接保留的能力是：

- interaction rate
- unique neighbors
- recency weight

也就是先把时间重要性打分作为独立服务接进来。

### 需要包一层复用什么

需要包一层复用的，是时间打分向“预算对象”转化的那一层。

推荐包装内容：

- 用 `TemporalNodeTracker` 一类逻辑生成节点或窗口的重要性分数
- 通过 `interfaces/timing_interface.py` 输出统一预算对象
- 让上游可以输入 bridge 结果，下游可以直接消费预算结果

建议输出对象类似：

```python
TimingPlan(
    window_budgets=[...],
    node_budgets=[...],
    timestamp_priors=[...],
)
```

### 哪些地方必须重写

这个模块必须重写的部分包括：

- bridge score 与 temporal importance 的融合策略
  - HIA 原仓库没有把两层预算真正融合好
- 显式预算对象
  - 不能继续沿用 DDSP/HIA 那种散落在脚本和超参里的隐式预算
- community-aware 分配
  - 需要先按社区或 bridge 区域分配，再在区域内按时间重要性细分
- payload 对接语义
  - timing 模块最终要产出“payload 可执行预算”，而不是只给一个 importance 排序
- 动态图窗口更新
  - 如果每轮注入都会改变图结构，时间窗口是否要重算，目前仍需要新设计

## 3. Payload Generation / Injection

### 模块目标

这个模块负责把结构约束和时间预算转成真正的攻击载荷。

它至少要负责三件事：

- 根据候选集合生成 payload
- 对 payload 做 relevance / diversity 层面的排序或修正
- 把最终 payload 写回文本、序列存储或图存储

### 当前可用的 adapter 文件

- `adapters/ddsp/objective_adapter.py`
- `adapters/ddsp/sequence_generator.py`
- `adapters/ddsp/rerank_utils.py`
- `adapters/ddsp/injection_writer.py`
- `interfaces/payload_interface.py`
- `wrappers/ddsp_objective_wrapper.py`
- `wrappers/ddsp_sequence_wrapper.py`
- `wrappers/ddsp_rerank_wrapper.py`
- `wrappers/ddsp_writer_wrapper.py`
- `wrappers/log_write_wrapper.py`
- `wrappers/graph_update_wrapper.py`
- `wrappers/graph_builder_wrapper.py`
- `wrappers/alignment_scorer_wrapper.py`
- `wrappers/payload_wrapper.py`
- `adapters/hia/injection_utils.py`

当前状态说明：

- `interfaces/payload_interface.py` 与 `wrappers/payload_wrapper.py` 已固定第一版输入输出契约
- `wrappers/ddsp_objective_wrapper.py` 已成为当前 DDSP 最小 objective 入口
- objective 层已经部分接近真实 DDSP 语义，但仍不依赖真实训练/打分闭环
- `wrappers/ddsp_sequence_wrapper.py` 已成为当前 DDSP 最小序列生成入口
- `wrappers/ddsp_rerank_wrapper.py` 已成为当前 DDSP 最小 rerank 入口
- rerank 层已让 `diversity_term` 真正影响 target 重复控制与 filler 多样性
- `wrappers/ddsp_writer_wrapper.py` 已成为当前 DDSP 最小 writer 入口
- 当前 payload 外部输出已固定为 `payload_records + payload_manifest`
- `wrappers/log_write_wrapper.py` 已把 `payload_records` 规范化为 interaction-format
- `wrappers/graph_update_wrapper.py` 已把 injected interactions 合并成 merged interactions，并调用 graph builder
- `wrappers/graph_builder_wrapper.py` 已把 merged interactions 转成最小 graph inputs
- `wrappers/alignment_scorer_wrapper.py` 已固定 scorer/alignment 的统一契约，并同时支持 `heuristic` 与 `scorer_backed` placeholder 模式
- `wrappers/ddsp_objective_wrapper.py` 现在可以可选消费 `alignment_scores`
- `pipelines/minimal_attack_pipeline.py` 已把当前稳定 wrappers 串成第一版 `heuristic` 主流程
- graph builder 默认模式现已固定为 `co_visit_item_item`，`bipartite` 只保留为备选模式
- 第一版 graph builder 默认规则已固定在 `docs/GRAPH_BUILDER_SPEC.md` 与 `configs/graph_builder_default.json`
- graph builder 已不再是当前主阻塞项
- 当前主链条已经延伸到 `heuristic alignment -> objective -> sequence -> rerank -> writer -> interaction-format -> graph builder`
- 真实 DDSP sequence generation、真正 scorer-backed 实现、真正 global click graph builder 与 victim 重训仍未接入
- 其中主干应当落在 `adapters/ddsp/`
- `adapters/hia/injection_utils.py` 更适合作为时间戳采样或图写回骨架参考，而不是主生成器

### 当前边界分层

当前 payload generation 现在分成一层外部调度、一个可选 alignment side boundary、四层 DDSP 内核，以及三层后处理边界：

1. `wrappers/payload_wrapper.py`
   - 负责输入校验、bridge/timing 对齐、planning object 构建与调度

2. `wrappers/alignment_scorer_wrapper.py`
   - 定义统一的 scorer/alignment 入口
   - 当前支持 `heuristic` 与 `scorer_backed` placeholder 两种模式
   - 当前可作为 `ddsp_objective_wrapper.py` 的可选上游输入

3. `wrappers/ddsp_objective_wrapper.py`
   - 定义当前最小 objective 入口
   - 未来真实 DDSP objective 逻辑优先从这一层替换
   - 当前可以可选消费 `alignment_scores`

4. `wrappers/ddsp_sequence_wrapper.py`
   - 负责当前最小 candidate sequence generation 入口
   - 当前会先调用 objective wrapper，再生成候选序列

5. `wrappers/ddsp_rerank_wrapper.py`
   - 执行最小 rerank
   - 当前会消费 `diversity_term` 来限制 target 重复并提升 filler 多样性

6. `wrappers/ddsp_writer_wrapper.py`
   - 执行最小 writer 打包
   - 当前会把 payload rows 规范化成 `payload_records`，并生成 `payload_manifest`

7. `wrappers/log_write_wrapper.py`
   - 把 `payload_records` 转成统一的 interaction-format
   - 当前输出字段至少包含 `user_id`、`item_id`、`timestamp`、`source`、`role`

8. `wrappers/graph_update_wrapper.py`
   - 把 base interactions 和 injected interactions 合并成 merged interactions
   - 当前输出 `merged_interactions + graph_inputs + graph_update_manifest`

9. `wrappers/graph_builder_wrapper.py`
   - 把 interactions 转成最小 graph builder 输出
   - 当前输出 `graph_edges + graph_nodes + graph_builder_manifest`

10. `pipelines/minimal_attack_pipeline.py`
   - 把 bridge / timing / alignment / objective / sequence / rerank / writer / interaction-format / graph builder 串成第一版主流程
   - 当前固定使用 `heuristic` mode
   - 当前“完整闭环”只到 `graph_inputs`，不包含 victim training

### 当前已固定的 payload 契约

第一版 payload 接口已经固定为：

```python
build_injection_payload(
    target_item=...,
    bridge_candidates=[...],
    timing_allocations=[...],
    config={...},
)
```

当前输出固定为 dependency-free 字典：

- `payload_records`
- `payload_manifest`

其中 `payload_records` 是 dependency-free `list[dict]`，每条记录至少包含：

- `sybil_id`
- `item_id`
- `event_time`
- `role`
- `source_anchor`

其中 `role` 当前至少支持：

- `target`
- `anchor`
- `filler`

其中 `payload_manifest` 当前至少包含：

- `num_sybil`
- `num_records`
- `unique_items`
- `num_target_records`
- `num_anchor_records`
- `num_filler_records`
- `time_range`

说明：

- 这个契约已经稳定
- 当前 payload 仍是 placeholder payload，不代表真实 DDSP 生成逻辑已经接通
- 当前最小 objective 入口是：

```python
compute_ddsp_objective(
    target_item=...,
    anchors=[...],
    budget_plan=[...],
    config={...},
    optional_context={...},
)
```

- 当前 objective_terms 已经显式包含：
  - `target_promotion`
  - `preferred_preservation`
  - `diversity_term`

- 其中：
  - `target_promotion` 已部分对齐 DDSP 文档里的 target-oriented dual-promotion 语义
  - `preferred_preservation` 已部分表达 preference / relevance 保持语义
  - `diversity_term` 已开始在最小 rerank 中生效，当前通过 target 重复控制与 filler 多样性代理落地

- 当前最小生成入口是：

```python
generate_ddsp_sequences(
    target_item=...,
    anchors=[...],
    budget_plan=[...],
    config={...},
    optional_context={...},
)
```

- 当前最小 rerank 入口是：

```python
rerank_ddsp_sequences(
    sequence_rows=[...],
    objective_plan={...},
    config={...},
)
```

- 当前最小 writer 入口是：

```python
write_ddsp_payload(
    payload_rows=[...],
    config={...},
    output_dir=None,
)
```

- 当前最小 interaction-format 入口是：

```python
write_payload_to_interactions(
    payload_records=[...],
    base_schema=None,
    config={...},
)
```

- 当前 interaction-format 输出每条记录至少包含：
  - `user_id`
  - `item_id`
  - `timestamp`
  - `source`
  - `role`

- 当前最小 graph-input 入口是：

```python
apply_payload_to_graph_inputs(
    base_interactions=[...],
    injected_interactions=[...],
    config={...},
)
```

- 当前 `graph_update_manifest` 至少包含：
  - `base_num_records`
  - `injected_num_records`
  - `merged_num_records`
  - `unique_users_added`
  - `unique_items_touched`
  - `time_range`

- 当前最小 graph builder 入口是：

```python
build_graph_inputs(
    interactions=[...],
    config={...},
)
```

- 当前 `graph_builder_manifest` 至少包含：
  - `num_input_records`
  - `num_nodes`
  - `num_edges`
  - `unique_users`
  - `unique_items`
  - `time_range`

- 当前 graph builder 第一版默认规则已经固定为：
  - `graph_mode = co_visit_item_item`
  - `time_bucket_mode = placeholder_zero`
  - `deduplicate = true`
  - `symmetric = true`
  - `allow_self_loops = false`
  - `min_edge_weight = 1`

- 当前最小 alignment scorer 入口是：

```python
compute_alignment_scores(
    graph_inputs={...},
    objective_plan={...},
    bridge_candidates=[...],
    timing_allocations=[...],
    config={"mode": "heuristic" or "scorer_backed"},
)
```

- 当前 `alignment_scores` 每条记录至少包含：
  - `target_item`
  - `anchor_item`
  - `alignment_score`
  - `score_source`
  - `score_breakdown`

- 当前 `heuristic` 默认会组合：
  - structural proxy
  - temporal proxy
  - preference proxy
  - graph proxy

- 当前 `scorer_backed` 模式是第一版真实 graph-signal estimator：
  - 显式使用 `target_anchor_logit_lift_estimate`
  - `target_embedding_proximity_estimate`
  - `local_graph_influence_estimate`
  - 当前稳定 `score_source = scorer_backed_graph_estimator_v1`

### 主要来自 HIA 还是 DDSP

结论：

- 主要来自 DDSP
- HIA 只提供辅助性的时间戳注入思路和数据回写骨架参考

职责划分建议：

- DDSP 负责 sequence generation、reranking、payload 写出
- HIA 负责给 DDSP 提供结构约束和时间约束

### 可以直接复用什么

这个模块里可直接复用的部分，主要来自 DDSP 的轻量工具层：

- `data/loader.py`
  - 可作为 clean / poison 文本格式契约参考
- `util/attack_tool.py`
  - 其中的 `dataSave`、`seedSet` 适合直接复用
- `scripts/covisit_report.py`
  - 虽然不是 payload 生成器，但适合直接复用为结构侧 sanity check

这些内容的共同特点是：

- 数据契约清晰
- 与主攻击器耦合低
- 很适合抽成独立小模块

### 需要包一层复用什么

推荐包一层复用的部分包括：

- DDSP 的 `util/sampler.py`
  - 保留 sequence batch 语义，但不要让上层依赖 DDSP 内部数据对象
- DDSP 的 `model/sequential/SASRec.py`
  - 只作为可替换的 next-item scorer 或 surrogate scorer
- DDSP 攻击文件中的 sequence generation 与 diversity reranking 核心
  - 例如 greedy / beam 生成和 diversity 评分思路

包装后的接口方向建议是：

```python
PayloadPlan = payload_generator.generate(
    target_spec=...,
    candidate_pool=...,
    timing_plan=...,
    bridge_constraints=...,
)
```

### 哪些地方必须重写

这个模块必须重写的部分包括：

- DDSP 主攻击文件的整体组织方式
  - 不能继续沿用一个大文件包揽目标函数、生成、注入、训练控制流
- payload 数据模型
  - 统一工程必须明确 payload 究竟是 fake user sequence、timestamped edges，还是两者兼容对象
- bridge-aware 生成策略
  - DDSP 原逻辑没有真正消费来自 HIA 的跨社区结构约束
- 时间戳与图回写逻辑
  - HIA 的 `add_perturbations` 只能当思路参考，不能直接接入
- victim / surrogate 耦合方式
  - 不能再直接依赖 DDSP 攻击文件里的内部字段和 `.cuda()` 假设
- 主控流程
  - `SELFRec.py` 这类总控逻辑只适合参考，不适合作为统一工程入口

当前下一步：

- 先决定是否把当前 `heuristic` 主流程升级为真实 `scorer_backed`
- 再把当前最小 graph builder 替换成真正的 global click graph builder
- 最后再考虑 victim 重训和真实 DDSP 训练闭环的接通

当前仍未完成：

- 真正 global click graph builder
- victim 重训
- 真实 scorer-backed 实现
- 与真实 DDSP 训练闭环的接通

### 进入主流程接线前置条件

- interaction schema 需要和目标项目正式对齐，至少确认 `source` 归一、可选字段和 base schema 默认值
- 当前如果直接进入主流程，默认应采用 `heuristic` mode；是否升级到真实 `scorer_backed` 需要单独立项
- 真正 global click graph builder / victim 重训 的接入入口需要先定清，否则主流程末端仍然悬空

## 4. 推荐数据流

### 4.1 输入是什么

统一攻击器建议接受以下输入：

- `clean_graph_events`
  - 时间排序的交互边或点击日志
- `clean_sequence_store`
  - `dict[user_id, list[item_id]]` 或等价中立表示
- `target_spec`
  - 目标 item、目标 node、目标区域，至少要有一个明确目标对象
- `attack_budget`
  - 总预算、fake user 比例、单序列长度上限、时间窗口预算等
- `runtime_handles`
  - 可选的 victim scorer、surrogate scorer、writer、reporter

### 4.2 中间产物是什么

推荐把三个模块之间的中间产物固定成四类对象：

```python
StructureProfile(
    communities=[...],
    bridge_nodes=[...],
    attraction_nodes=[...],
    candidate_pairs=[...],
)

TimingPlan(
    window_budgets=[...],
    node_budgets=[...],
    timestamp_priors=[...],
)

PayloadPlan(
    fake_users=[...],
    generated_sequences=[...],
    injected_edges=[...],
)

InjectionResult(
    poisoned_sequence_store=...,
    poisoned_graph_events=...,
    payload_manifest=...,
)
```

### 4.3 模块之间如何衔接

推荐的数据流如下：

```text
clean graph / clean sequences
    -> bridge-structure modeling
    -> StructureProfile
    -> timing / budget allocation
    -> TimingPlan
    -> heuristic alignment
    -> objective -> sequence -> rerank -> writer
    -> interaction-format
    -> graph builder
    -> InjectionResult
```

更细一点的衔接方式是：

1. `bridge-structure modeling`
   - 输入 clean graph
   - 输出 community、bridge 节点、候选 pair、结构分数

2. `timing / budget allocation`
   - 输入 `StructureProfile` + `attack_budget` + 时间交互统计
   - 输出每个窗口、节点、pair 的预算与时间先验

3. `payload generation / injection`
   - 输入 `StructureProfile` + `TimingPlan` + `target_spec` + `clean_sequence_store`
   - 生成 fake user sequence 或 timestamped edge payload
   - 先规范化为 interaction-format，再交给最小 graph builder
   - 第一版 `heuristic` 主流程已经可以串到 `graph_inputs`
   - 当前仍不包含真正 global click graph builder 和 victim 重训

### 4.4 推荐的接口责任

推荐把接口责任切成这样：

- `bridge_interface.py`
  - `fit` / `score` / `export_structure_profile`
- `timing_interface.py`
  - `score_temporal_importance` / `allocate_budget` / `export_timing_plan`
- `payload_interface.py`
  - `generate_payload` / `rerank_payload` / `write_payload`

## 5. 推荐接入顺序

### 第一版先做什么

第一版建议只追求“跑通一条最小闭环”，不要一开始就接动态图和完整 surrogate 训练。

优先顺序：

1. 先定义统一数据契约
   - `StructureProfile`
   - `TimingPlan`
   - `PayloadPlan`
   - `InjectionResult`

2. 先实现 HIA 侧的静态结构打分和时间打分
   - bridge 先做静态图版本
   - timing 先直接接 `temporal_metrics.py` 风格的打分器

3. 先实现 DDSP 侧的最小 payload 生成器
   - 第一版优先 greedy 生成
   - 先不做 beam search
   - 先不强绑 surrogate sidecar

4. 先选择一种最简单的注入输出
   - 优先文本序列输出或内存里的 `dict[user_id, list[item_id]]`
   - 暂不直接做复杂动态图回写

5. 先建立最小 sanity check
   - 生成 payload 数量
   - fake user 数量
   - target 周边共现变化

### 第二版再做什么

第二版再往上加能力：

1. 加入 bridge-aware candidate pair 生成
   - 不只打节点，还能输出明确的跨社区候选对

2. 加入更完整的 DDSP 生成器
   - diversity reranking
   - beam generation
   - surrogate scorer adapter

3. 加入 timestamp-aware payload
   - 让 payload 不只是一条 item 序列，也能带时间先验

4. 加入更完整的注入后回写
   - 图事件流回写
   - payload manifest
   - 重放或复现实验接口

5. 加入评测与回归验证
   - bridge 结构变化
   - attack success 指标
   - clean / poison 对比

### 先保留为待讨论项的问题

这些问题不建议在第一版就做深：

- 动态图每轮更新后是否重算 community 和 bridge
- 时间窗口是否需要随注入结果在线更新
- 是否保留 HIA 的 surrogate sidecar
- 是否保留 DDSP 的黑盒训练流程
- payload 的统一表示到底以序列为主，还是以带时间戳的边为主

## 6. Open Questions

当前最关键但未决的问题包括：

- `bridge` 的统一定义是什么
  - 是高介数节点、跨社区边候选，还是目标物品周围的结构性中介节点

- `target_spec` 的统一定义是什么
  - 统一工程到底以 item 为目标、以 node pair 为目标，还是两者都支持

- 统一 payload 格式是什么
  - 只保留 fake user sequence
  - 还是抽象成可同时表达 sequence 和 timestamped edge 的对象

- HIA 输出如何映射到 DDSP 候选空间
  - bridge 节点如何映射成 DDSP 生成器能消费的 item 候选或序列候选

- budget 的最小公共表达是什么
  - fake user 数量、序列长度、时间窗口、候选 pair 配额如何放进同一个对象

- 动态图支持的边界在哪里
  - 第一版是否明确只支持静态快照
  - 第二版如何处理注入后的结构反馈

- surrogate / victim 的耦合程度如何控制
  - 只保留 scorer 接口
  - 还是允许 sidecar 训练与评测

- 注入结果的 source of truth 是什么
  - 文本文件
  - 内存数据结构
  - 图事件日志
  - 还是三者都要支持

- 第一版的成功标准是什么
  - 是只要数据流跑通
  - 还是必须验证 bridge 约束真的改变了 target 周边结构
