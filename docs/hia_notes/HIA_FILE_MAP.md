# HIA_FILE_MAP

## 摘要
- 本文档目的：按功能梳理 HIA 仓库文件，区分核心实现、辅助实现和低价值样板，便于后续定向抽取。
- 适用范围：`/home/zhuzy/projects/hia` 当前仓库的静态代码扫描结果，不包含运行时行为验证。
- 结论一句话概括：HIA 的高价值逻辑主要集中在 `hia/utils.py`、`hia/utils_train.py`、`hia/attacker_higa.py` 及其依赖层，其余大量内容属于实验残留或第三方/vendor 代码。

`a) temporal graph / data loading`
- [hia/utils.py](/home/zhuzy/projects/hia/hia/utils.py#L137): `load_data` / `load_graph` / `load_attacked_data` / `parse_config` / `to_dgl_blocks` / `prepare_input`，定义了 HIA 的数据入口、图加载格式和 DGL 输入拼装。
- [hia/gen_graph.py](/home/zhuzy/projects/hia/hia/gen_graph.py#L13): 从 `edges.csv` 生成 `ext_full.pkl` 的时序 CSR 图，是攻击后图重建的基础格式。
- [hia/sampler.py](/home/zhuzy/projects/hia/hia/sampler.py#L8): `ParallelSampler` 和 `NegLinkSamplerDST`，负责时序邻居采样和负采样。
- [hia/sampler_core.cpp](/home/zhuzy/projects/hia/hia/sampler_core.cpp#L1) + [hia/setup.py](/home/zhuzy/projects/hia/hia/setup.py#L1): 采样器 C++ 扩展和编译入口。

`b) surrogate model training`
- [train.py](/home/zhuzy/projects/hia/train.py#L21): `train_main` 负责主训练流程，`attack_and_save` 串联攻击生成和训练。
- [hia/utils_train.py](/home/zhuzy/projects/hia/hia/utils_train.py#L26): `create_model_mailbox_sampler` / `train_model_link_pred` / `robust_train_model_link_pred_v2`，是 surrogate/victim 训练主骨架。
- [hia/modules.py](/home/zhuzy/projects/hia/hia/modules.py#L7): `GeneralModel`，TGNN 主模型封装。
- [hia/layers.py](/home/zhuzy/projects/hia/hia/layers.py#L19): `EdgePredictor` / `TransfomerAttentionLayer` / `TimeEncode`，决定 edge score 和时序注意力。
- [hia/memorys.py](/home/zhuzy/projects/hia/hia/memorys.py#L37): `MailBox` 和多种 memory updater，支撑 TGN/JODIE/APAN 风格训练。
- [config/SURROGATE.yml](/home/zhuzy/projects/hia/config/SURROGATE.yml) 及其余 `config/*.yml`: 模型/采样/训练超参预设。

`c) node / edge importance scoring`
- [hia/attacker_higa.py](/home/zhuzy/projects/hia/hia/attacker_higa.py#L35): `attack` 里有两类核心打分，`higa-static` 走“重要节点筛选”，`tspear` 走 surrogate edge score 排序。
- [hia/temporal_metrics.py](/home/zhuzy/projects/hia/hia/temporal_metrics.py#L4): `TemporalNodeTracker.compute_temporal_importance`，是最独立的时间重要性打分器。
- [hia/ao.py](/home/zhuzy/projects/hia/hia/ao.py#L278): 实验性动态重要性分配，包含 importance-weighted sampling 和 edge score 组合逻辑，但未并入主线。

`d) community / bridge related logic`
- [hia/attacker_higa.py](/home/zhuzy/projects/hia/hia/attacker_higa.py#L411): `detect_communities_louvain` / `find_high_attraction_nodes` / `find_bridge_nodes` / `convert_to_networkx`，仓库里唯一成体系的 community/bridge 实现都在这里。
- [hia/attacker_higa.py](/home/zhuzy/projects/hia/hia/attacker_higa.py#L421): 名字写的是 Louvain，但实际实现调用的是 `leidenalg.find_partition(...ModularityVertexPartition)`，语义上更接近 Leiden modularity partition。

`e) perturbation / attack execution`
- [hia/attacker_higa.py](/home/zhuzy/projects/hia/hia/attacker_higa.py#L35): `TemporalAttack.attack` 负责批次预算、时间采样、候选 pair 选择和注入。
- [hia/attacker_higa.py](/home/zhuzy/projects/hia/hia/attacker_higa.py#L354): `add_perturbations` 负责把 payload 合并回 `df` 和 CSR 图。
- [train.py](/home/zhuzy/projects/hia/train.py#L117): `attack_and_save` 负责落攻击后的数据集。
- [hia/ao.py](/home/zhuzy/projects/hia/hia/ao.py#L29) 和 [hia/ao2.py](/home/zhuzy/projects/hia/hia/ao2.py#L28): 旧实验分支，`ao.py` 还有一点时间打分价值，`ao2.py` 基本是重复旧版 executor。

`f) evaluation / metrics / reporting`
- [hia/utils_train.py](/home/zhuzy/projects/hia/hia/utils_train.py#L443): `link_pred_evaluation`，负责 AP/AUC/Hit/MRR 评估。
- [hia/utils_train.py](/home/zhuzy/projects/hia/hia/utils_train.py#L546): `robust_link_pred_evaluation_v2` + [hia/utils_train.py](/home/zhuzy/projects/hia/hia/utils_train.py#L414) `remove_noise`，负责鲁棒过滤后的评测。
- [test.py](/home/zhuzy/projects/hia/test.py#L29): `evaluation` 负责 best epoch 选择。
- [test.py](/home/zhuzy/projects/hia/test.py#L159): `log_experiment_results` 负责 CSV 报表落盘。

`g) low-value boilerplate`
- `hia/deeprobust/**`: 235 个 vendor 文件，属于第三方图库，不是 HIA 独特逻辑。
- `hia/__pycache__/**`、`hia/build/**`、`hia/sampler_core.cpython-310-x86_64-linux-gnu.so`: 编译/缓存产物。
- [README.md](/home/zhuzy/projects/hia/README.md)、[agent.md](/home/zhuzy/projects/hia/agent.md)、[down.sh](/home/zhuzy/projects/hia/down.sh)、[config/readme.yml](/home/zhuzy/projects/hia/config/readme.yml): 文档或运维脚手架。
- [hia/ao2.py](/home/zhuzy/projects/hia/hia/ao2.py#L28): 从当前项目价值看偏低，基本是旧版 `proposed` 攻击分支的重复实现。
