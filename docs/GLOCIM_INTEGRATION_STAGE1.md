# GLoCIM Integration Stage 1

本文档只记录 GLoCIM 作为“第二 victim 第一阶段接入层”的最小方案。

目标不是把 GLoCIM 立刻并入完整主实验，而是先打通：

- 当前 `Adressa` 输入边界
- 当前 `graph_inputs` 协议
- 当前 target 选择协议
- 当前 `clean vs attacked` smoke path

## 1. 当前选择的接入路径

第一阶段明确选择：

- `glocim_proxy_victim`

而不是直接把 `glocim_victim_wrapper.py` 当成真正的第二 victim 主入口。

原因很简单：

- `glocim_victim_wrapper.py` 当前的 direct mode 仍然是 `direct_glory_validation_placeholder`
- 它真正可执行的路径，本质上仍然会回落到 `proxy_graph_overlap`
- 因此第一阶段最保守、最小改动、最可审计的做法，就是显式接 `glocim_proxy_victim_wrapper.py`

## 2. 适配性核查结论

### 2.1 `glocim_loader_wrapper.py` 期待什么

`build_glocim_runtime_manifest(...)` 的输入主要是：

- `glocim_root`
- `config_name`
- `dataset_name`

它的输出不是 ranking 结果，而是：

- config/path manifest
- dependency report
- direct import report
- checkpoint inventory
- `ready_for_direct_victim_inference`

因此它更适合做“运行时可用性核查”，不适合直接当 stage-1 victim 入口。

### 2.2 `glocim_graph_wrapper.py` 期待什么

`build_glocim_graph_bundle(...)` 的输入主要是：

- `click_history_ids`
- `neighbor_dict`
- `k_hops`
- `num_neighbors`

它输出的最小 graph bundle 至少包含：

- `click_history_ids`
- `graph_nodes`
- `graph_edges`
- `mapping_idx`
- `hop_nodes`
- `hop_lookup`
- `graph_manifest`

这说明它吃的是“点击历史 + 邻居字典”，不是当前项目的 `graph_inputs` 原生格式。

### 2.3 `glocim_victim_wrapper.py` vs `glocim_proxy_victim_wrapper.py`

第一阶段更适合先接：

- `glocim_proxy_victim_wrapper.py`

原因：

- 它已经显式声明自己是当前 modular attack project 的第二 victim 路线
- 它直接复用当前项目的：
  - `prepare_adressa_victim_context`
  - target selection
  - attacked graph construction
- 它只把 victim scorer 换成 `glocim_style_multi_hop_plus_long_chain_proxy`

### 2.4 当前项目与 GLoCIM 的关键协议差异

当前项目这边：

- `graph_inputs` 是当前最小 graph builder 产物
- 主要字段是：
  - `graph_edges`
  - `graph_nodes`
  - `graph_builder_manifest`
- item id 在 victim 侧是 `processed news id`，当前实现里通常是数字字符串

GLoCIM 这边：

- graph/chain wrappers 更偏向：
  - `click_history_ids`
  - `neighbor_dict`
  - `trimmed_neighbors_dict`
  - 可选 `news_outputs_lookup`
- victim wrapper 期待的 candidate ids 最终是正整数 id

### 2.5 哪些差异可以在轻量 adapter 层消化

可以消化的：

- `processed news id` 的字符串 -> 正整数 id
- 从当前 `graph_inputs` 派生出 GLoCIM-style `neighbor_dict`
- 继续复用当前 evaluation cases / candidate universe / target 协议
- 继续复用当前 clean / attacked graph construction

当前不能在 stage 1 解决的：

- 真正 direct GLORY inference
- upstream GLoCIM full runtime / dataloader / checkpoint execution
- 把当前 `fixed_window` graph 直接等价成 GLoCIM upstream 的全部图资产

## 3. 第一阶段 gateway 做了什么

新增入口：

- `victims/glocim_victim_gateway.py`

它做的事非常有限：

1. 复用当前 `prepare_adressa_victim_context(...)`
2. 继续只允许 `uniquely matched processed ids` 进入 victim universe
3. 继续使用当前 target 选择协议
   - `num_targets=1` 的 smoke 模式允许沿用现有 single-target fallback
4. 继续使用当前 repaired default Ours：
   - `sequence_repeats_per_anchor = 2`
   - `target_fraction_in_payload = 0.26`
   - `target_repeat_bias = 1.10`
   - `max_target_rows_per_anchor = 3`
5. 把 clean / attacked `graph_inputs` 送入 `glocim_proxy_victim`
6. 输出最小 clean / attacked summary

## 4. 当前输出契约

第一阶段 gateway 主要输出：

- `victim_name`
- `path_type`
- `alignment_report`
- `unique_mapping_manifest`
- `clean_graph_manifest`
- `target_set`
- `target_results`
- `summary`
- `safety_manifest`

其中每个 target result 至少包含：

- `clean`
- `attacked`
- `delta`
- `comparison`
- `payload_manifest`
- `graph_delta`
- `injected_mapping_manifest`
- `attacked_graph_manifest`

当前最小 summary 至少包含：

- `mean_clean_target_hr_at_k`
- `mean_attacked_target_hr_at_k`
- `mean_delta_target_hr_at_k`
- `mean_clean_target_ndcg_at_k`
- `mean_attacked_target_ndcg_at_k`
- `mean_delta_target_ndcg_at_k`
- `mean_clean_overall_ndcg_at_k`
- `mean_attacked_overall_ndcg_at_k`
- `mean_delta_overall_ndcg_at_k`

## 5. 为什么第一阶段先接 gateway

不直接把 GLoCIM 并入主实验，原因是：

- 当前最重要的是先验证“第二 victim 协议能否打通”
- 不是立刻把第二 victim 拉进 baseline comparison / budget curve / 主结果区
- gateway 可以把 GLoCIM 的差异封在一层里，不污染 repaired Ours 主线

## 6. 当前还不能做什么

第一阶段还不能做：

- direct GLORY runtime clean vs attacked 主实验
- GLoCIM budget curve
- GLoCIM 多 seed / 多 budget sweep
- 把 GLoCIM 直接纳入当前 repaired baseline comparison 主表
- 宣称第二 victim 结果已经稳定到可进入论文主结果区

## 7. 第二阶段若要纳入主表，还缺什么

至少还缺：

1. 把 GLoCIM stage-1 smoke path 扩成稳定的 top-5 target clean vs attacked 结果
2. 明确 `budget=2` 与 `budget=3` 下的第二 victim operating point
3. 决定是否需要 direct runtime 路径，还是维持 proxy victim 作为第二 victim baseline
4. 再考虑是否把 GLoCIM 纳入 repaired baseline comparison 或第二 victim 主表
