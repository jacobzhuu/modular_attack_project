# HIA_EXTRACTION_MANIFEST

## 摘要
- 本文档目的：从 HIA 仓库中只挑出对当前项目最有价值的少量文件，并明确复用方式。
- 适用范围：面向三个目标模块，`bridge-structure modeling`、`timing / budget allocation`、`payload generation / injection`。
- 结论一句话概括：最值得抽取的是 `attacker_higa.py` 的结构/注入骨架和 `temporal_metrics.py` 的时间打分器，其余多数只适合作为思路参考而非直接搬运。

| 文件路径 | 关键类/函数 | 为什么重要 | 对应模块 | 结论 |
| --- | --- | --- | --- | --- |
| [hia/attacker_higa.py](/home/zhuzy/projects/hia/hia/attacker_higa.py#L31) | `TemporalAttack.attack`, `detect_communities_louvain`, `find_high_attraction_nodes`, `find_bridge_nodes`, `add_perturbations` | 唯一把“社区/bridge 找点 + surrogate 排 pair + KDE 采时间/特征 + 图写回”串起来的文件；证据见社区/bridge 逻辑 [L411](/home/zhuzy/projects/hia/hia/attacker_higa.py#L411)、surrogate pair 排序 [L198](/home/zhuzy/projects/hia/hia/attacker_higa.py#L198)、payload 注入 [L354](/home/zhuzy/projects/hia/hia/attacker_higa.py#L354)。但 `higa-static` 在筛完重要点后仍是随机注入 [L248](/home/zhuzy/projects/hia/hia/attacker_higa.py#L248)，所以 bridge payload 还没真正建模完成。 | `bridge-structure modeling` + `payload generation / injection` | `包一层复用` |
| [hia/temporal_metrics.py](/home/zhuzy/projects/hia/hia/temporal_metrics.py#L4) | `TemporalNodeTracker.update`, `compute_temporal_importance`, `get_important_nodes` | 这是最干净、最少依赖的时间重要性模块；核心分数由 interaction rate、unique neighbors、recency weight 组合而成 [L27](/home/zhuzy/projects/hia/hia/temporal_metrics.py#L27) [L35](/home/zhuzy/projects/hia/hia/temporal_metrics.py#L35)。 | `timing / budget allocation` | `直接复用` |
| [hia/ao.py](/home/zhuzy/projects/hia/hia/ao.py#L29) | `TemporalAttack.attack` 中 `higa` 分支 | 含有主线里没有并好的动态预算思想：初始化 tracker [L59](/home/zhuzy/projects/hia/hia/ao.py#L59)、importance-weighted 采样 [L298](/home/zhuzy/projects/hia/hia/ao.py#L298)、按 `src_score + dst_score` 给 edge 打分 [L405](/home/zhuzy/projects/hia/hia/ao.py#L405)。但它依赖未声明的 `top_percent_importance` [L286](/home/zhuzy/projects/hia/hia/ao.py#L286)，更像实验稿。 | `timing / budget allocation` | `只借思想重写` |
| [hia/utils.py](/home/zhuzy/projects/hia/hia/utils.py#L137) | `load_data`, `load_graph`, `parse_config`, `to_dgl_blocks`, `prepare_input`, `get_attacked_data_dir` | 如果你要复用 HIA 的攻击器或 surrogate scorer，这个文件定义了“图数据长什么样、怎么喂进模型”。证据是图加载 [L183](/home/zhuzy/projects/hia/hia/utils.py#L183)、attacked 数据目录约定 [L191](/home/zhuzy/projects/hia/hia/utils.py#L191)、DGL block 构造 [L273](/home/zhuzy/projects/hia/hia/utils.py#L273)。 | `bridge-structure modeling` 的输入适配层，兼顾 `payload generation / injection` | `包一层复用` |
| [hia/utils_train.py](/home/zhuzy/projects/hia/hia/utils_train.py#L26) | `create_model_mailbox_sampler`, `train_model_link_pred`, `link_pred_evaluation`, `robust_train_model_link_pred_v2` | 只有这里完整定义了 surrogate/victim 如何初始化、训练、评测，以及 edge score 如何被用于过滤/排序 [L26](/home/zhuzy/projects/hia/hia/utils_train.py#L26) [L443](/home/zhuzy/projects/hia/hia/utils_train.py#L443)。但它重度耦合 `modules.py`/`layers.py`/`memorys.py`/`sampler.py`/CUDA/DGL。 | `payload generation / injection` 的“候选排序器”备选实现 | `只借思想重写` |
| [hia/gen_graph.py](/home/zhuzy/projects/hia/hia/gen_graph.py#L13) | `ext_sort`, `tsort` | 这是 HIA 自己的“edge list -> 时序 CSR 图”规范化脚本；如果你想兼容 `add_perturbations` 或保留 HIA 图存储格式，这个文件最直接。 | `payload generation / injection` | `包一层复用` |

补充判断：
- `代码可复用` 的核心只有两个：`temporal_metrics.py`，以及 `attacker_higa.py` 里那几段相对独立的 community/bridge helper。
- `只有论文思想可借用` 的核心是两个：`ao.py` 的动态预算，`utils_train.py` 的 surrogate scorer 训练骨架。
- HIA 当前代码里没有一个现成文件，能直接给你“bridge-aware payload generator”。它只是把“bridge 节点筛选”和“payload 注入”放在了同一个仓库里，但没有完全融合成一个干净模块。
