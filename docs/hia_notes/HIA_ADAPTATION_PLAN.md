# HIA_ADAPTATION_PLAN

## 摘要
- 本文档目的：说明如何把已筛选的 HIA 代码和思想接入当前项目，只讨论迁移策略、依赖风险和替换建议。
- 适用范围：仅针对 `bridge-structure modeling`、`timing / budget allocation`、`payload generation / injection` 三个模块，不涉及实现代码。
- 结论一句话概括：应当把 HIA 当作“算法部件来源”而不是可整体移植的工程，优先拆出 bridge/community scoring、temporal scoring 和 payload 写回骨架，再用你自己的接口重组。

`1. bridge-structure modeling`
- 先抽 [hia/attacker_higa.py](/home/zhuzy/projects/hia/hia/attacker_higa.py#L411) 里的 `convert_to_networkx`、`detect_communities_louvain`、`find_high_attraction_nodes`、`find_bridge_nodes`，单独包成“结构打分器”。
- 不要照字面接受 “Louvain” 命名；当前实现实际用的是 Leiden modularity partition [hia/attacker_higa.py](/home/zhuzy/projects/hia/hia/attacker_higa.py#L421)。
- 不要直接沿用当前 “bridge” 定义；现在的做法是先做全图 betweenness，再在每个 community 内取 top-k [hia/attacker_higa.py](/home/zhuzy/projects/hia/hia/attacker_higa.py#L464)，这更像“高介数节点”而不是严格的 inter-community bridge model。
- 替换建议：你的项目里把输出改成 `community_id + bridge_score + attraction_score`，后续 payload 模块只消费这三个结果，不直接依赖 HIA 的 DataFrame/CSR 结构。

`2. timing / budget allocation`
- 直接拿 [hia/temporal_metrics.py](/home/zhuzy/projects/hia/hia/temporal_metrics.py#L15) 做第一版时间重要性打分器。
- 不要沿用主线攻击器里固定的 `num_ptb_batch = int(len(rows) * ptb_rate)` [hia/attacker_higa.py](/home/zhuzy/projects/hia/hia/attacker_higa.py#L126)；这只是均匀预算，不是策略性预算。
- 可以借 [hia/ao.py](/home/zhuzy/projects/hia/hia/ao.py#L298) 的 importance-weighted sampling 思路，但不要直接移植整段，因为它依赖未声明参数 `top_percent_importance` [hia/ao.py](/home/zhuzy/projects/hia/hia/ao.py#L286)。
- 替换建议：预算分成两层，先按 community/bridge score 分配窗口预算，再用 temporal importance 在窗口内分配节点预算。这样能把 static bridge 和 dynamic timing 接起来，而 HIA 原仓库没有做好这层融合。

`3. payload generation / injection`
- 把 [hia/attacker_higa.py](/home/zhuzy/projects/hia/hia/attacker_higa.py#L55) 的“重要节点筛选”和 [hia/attacker_higa.py](/home/zhuzy/projects/hia/hia/attacker_higa.py#L198) 的“surrogate pair 排序”拆开重组。
- 当前 `higa-static` 只是在重要节点集合上随机采样 `src/dst` [hia/attacker_higa.py](/home/zhuzy/projects/hia/hia/attacker_higa.py#L248)，这对你的 `bridge-structure modeling` 不够。你需要替换成“跨 community 候选 pair 生成器”，再选择性接 surrogate scorer。
- 时间戳注入可以借 [hia/attacker_higa.py](/home/zhuzy/projects/hia/hia/attacker_higa.py#L126) 的 KDE 采样思路；如果你的 payload 不是连续型 edge feature，就不要复用它的 edge-feature KDE [hia/attacker_higa.py](/home/zhuzy/projects/hia/hia/attacker_higa.py#L135)。
- [hia/attacker_higa.py](/home/zhuzy/projects/hia/hia/attacker_higa.py#L354) 的 `add_perturbations` 只适合当“数据回写策略参考”，不适合直接接入，因为它强依赖 `Unnamed: 0`、`ext_roll`、`adv`、`ext_full_indices/ts/eid` 这套 HIA 私有格式。

`4. surrogate 相关依赖`
- 如果你的项目不准备保留 HIA 的 TGNN surrogate，就不要迁移 [hia/utils_train.py](/home/zhuzy/projects/hia/hia/utils_train.py#L26)、[hia/modules.py](/home/zhuzy/projects/hia/hia/modules.py#L7)、[hia/layers.py](/home/zhuzy/projects/hia/hia/layers.py#L19)、[hia/memorys.py](/home/zhuzy/projects/hia/hia/memorys.py#L37)、[hia/sampler.py](/home/zhuzy/projects/hia/hia/sampler.py#L8)、`sampler_core.*`。
- 如果要保留 surrogate，只建议把它隔离成一个“pair scoring sidecar”，你的主项目只通过输入候选 pair、输出 score 与它交互。
- 替换建议：优先用你自己项目里的 scorer 替代 HIA surrogate；只有当你明确需要复现 HIA 的 black-box link-prediction ranking 行为时，才保留整套 DGL/CUDA 依赖链。

`5. 迁移风险`
- [train.py](/home/zhuzy/projects/hia/train.py#L9) 和 [test.py](/home/zhuzy/projects/hia/test.py#L13) 导入的是 `higa.*`，但仓库目录实际是 `hia/`；入口脚本不能直接当稳定基线。
- [hia/utils.py](/home/zhuzy/projects/hia/hia/utils.py#L101) 里引用了未声明参数 `mf`、`mf_window`、`epoch_adj`、`svd_threshold`。
- [test.py](/home/zhuzy/projects/hia/test.py#L89) 和 [test.py](/home/zhuzy/projects/hia/test.py#L120) 传入了未定义的 `threshold`。
- [hia/attacker_higa.py](/home/zhuzy/projects/hia/hia/attacker_higa.py#L92) 使用 `BITCOINs`，而 [hia/utils_train.py](/home/zhuzy/projects/hia/hia/utils_train.py#L58) 用的是 `BITCOIN`，数据集分支判断不一致。
- 结论上，HIA 仓库最适合你抽的是“bridge/community scoring 思路 + temporal scoring 小模块 + payload 注入骨架”，不适合整体移植。
