# Scorer Alignment Spec

本文档固定当前统一工程里 `scorer / alignment` 的输入输出契约，以及 `scorer_backed` 的第一版真实实现边界。

## 1. 目标

当前 scorer 的目标是：

- 为 `target_item` 和候选 `anchor_item` 生成统一的 `alignment_score`
- 为 `objective` 层提供可选的 alignment guidance
- 同时支持：
  - `heuristic`
  - `scorer_backed`

说明：

- `heuristic` 是当前默认可运行模式
- `scorer_backed` 是第一版真实 graph-signal scorer（非 placeholder）

## 2. 输入契约

统一 scorer 输入至少包括：

- `graph_inputs`
- `objective_plan`
- `config`

可选输入：

- `bridge_candidates`
- `timing_allocations`

### 2.1 `graph_inputs`

来源：

- 由 [wrappers/graph_builder_wrapper.py](../wrappers/graph_builder_wrapper.py) 产出

最小字段要求：

- `graph_edges`
- `graph_nodes`
- `graph_builder_manifest`

用途：

- 提供 graph-side proximity / co-visit / graph presence proxy

### 2.2 `objective_plan`

最小字段要求：

- `target_item`

推荐同时包含：

- `anchor_rows` 或 `anchors`
- `preferred_items`
- `budget_plan`
- `objective_terms`

用途：

- 提供 target 语义
- 提供 anchor 候选集合
- 提供 preference proxy 与后续 objective 对接点

### 2.3 `bridge_candidates`

可选来源：

- HIA bridge wrapper 输出

典型可用字段：

- `node_id`
- `source_anchor`
- `bridge_score`
- `structural_score`
- `planning_score`

用途：

- 提供 structural proxy

### 2.4 `timing_allocations`

可选来源：

- HIA timing wrapper 输出

典型可用字段：

- `node_id`
- `source_anchor`
- `temporal_score`
- `allocated_budget`
- `planning_score`

用途：

- 提供 temporal proxy

## 3. 输出契约

统一 scorer 输出为 dependency-free `list[dict]`：

- `alignment_scores`

每条记录至少包含：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `target_item` | `str` / `int` | 当前目标 item |
| `anchor_item` | `str` / `int` | 当前候选 anchor / candidate item |
| `alignment_score` | `float` | 统一 alignment 打分 |
| `score_source` | `str` | 当前分数来源 |
| `score_breakdown` | `dict` | 当前分数组成摘要 |

## 4. 两种模式

### 4.1 `heuristic`

当前默认模式。

默认组合规则：

```text
alignment_score
  = 0.35 * structural_proxy
  + 0.25 * temporal_proxy
  + 0.25 * preference_proxy
  + 0.15 * graph_proxy
```

默认 proxy 含义：

- `structural_proxy`
  - 来自 bridge / candidate rows 的 `planning_score`、`structural_score`、`bridge_score`、`attraction_score`
- `temporal_proxy`
  - 来自 timing / budget rows 的 `temporal_score`、`planning_score`、`allocated_budget`
- `preference_proxy`
  - 来自 `objective_plan.preferred_items`
- `graph_proxy`
  - 来自 `graph_inputs` 中 target-anchor 的 direct edge weight 或 anchor graph degree 的轻量代理

### 4.2 `scorer_backed`

当前是第一版真实 scorer-backed 路径。

第一版要求：

- 可以通过 `mode="scorer_backed"` 调用
- 使用真实 graph-side 信号构建分数：
  - `target_anchor_logit_lift_estimate`
  - `target_embedding_proximity_estimate`
  - `local_graph_influence_estimate`
- 当前稳定 `score_source`：
  - `scorer_backed_graph_estimator_v1`

未来替换点：

- surrogate scorer
- victim-side scorer
- learned next-item scorer

## 5. Fallback 规则

当前 fallback 的默认行为是：

1. 从 objective 侧拿 `target_item` 与候选 anchors
2. 从 bridge 侧提取 structural proxy
3. 从 timing 侧提取 temporal proxy
4. 从 preferred items 提取 preference proxy
5. 从 graph builder 输出提取 graph proxy
6. 用固定权重组合成 `alignment_score`

`mode="scorer_backed"` 不再回退到 `heuristic` placeholder。  
如果 scorer-backed 的输入不足（例如没有候选 anchor），调用会显式报错，而不是静默退化并伪装成 scorer-backed。

## 6. 当前阶段的结论

当前已经固定的内容：

- scorer/alignment 的输入输出边界
- heuristic 与 scorer_backed 两种模式
- scorer_backed 第一版 graph-signal estimator

当前仍未完成的内容：

- learned scorer 训练闭环
- scorer 结果如何参与真实 victim / surrogate 更新
