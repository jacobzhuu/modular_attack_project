# First-Victim Diverse Support TODO

更新时间：2026-03-13

这是一版按当前项目真实边界重写后的 ToDo List。目标不是立刻把现有 first-victim 主线推翻重来，而是：

- 先冻结当前可写主资产
- 再给 Ours 增加一条 `diverse_support_v1` 并行协议
- 先做 Ours 内部 `old vs new` 验证
- 只有在公平性和效果都站得住时，才考虑替换 headline protocol

当前已经冻结、不能被这份 TODO 直接改写的主线事实见 [docs/FIRST_VICTIM_MAINLINE_REPORT.md](./FIRST_VICTIM_MAINLINE_REPORT.md)：

- main victim：`stronger_academic_co_visitation_recommender`
- budget axis：`sequence_repeats_per_anchor`
- 主点：`budget=2`
- 补充点：`budget=3`
- 默认 Ours：`Ours-target-boost-low`
- official DDSP row：`DDSP-full-beam`

## 0. 先讲清楚三件事

### 0.1 当前最重要的边界

现有 paper-ready 主资产已经落在这些文件上：

- `artifacts/paper_tables/table_main_victim_official_ddsp_budget2.csv`
- `artifacts/paper_tables/table_main_victim_official_ddsp_budget3.csv`
- `artifacts/paper_tables/table_ddsp_diagnostics_supplementary.csv`
- `artifacts/paper_tables/table_budget_tradeoff_summary.csv`
- `artifacts/paper_tables/table_target_stability_summary.csv`
- `artifacts/paper_tables/table_seed_stability_summary.csv`

这条线先视为只读基线。新协议不允许直接覆盖这些资产，也不允许直接改写当前 claim。

### 0.2 当前实现最容易混淆的三个概念

在开始改协议之前，先统一术语：

- `support episode`：一条 sybil sequence，在一个有效 graph time bucket 内完成一次 `anchor-target` 共访问
- `payload record`：一条 injected click record
- `budget axis`：论文 headline 用来比较方法的主预算轴

当前代码里，`payload` 基本等于 realized click records；`sequence_repeats_per_anchor` 决定每个 anchor 重复多少条序列；graph builder 会在同一 `user_id + time_bucket` 内对 item 两两连边。也就是说：

- “同样 18/27 个 click” 不等于 “同样结构 footprint”
- “同样 2/3 个 support episodes” 也不天然等于 “同样 18/27 个 click”

### 0.3 这次要修正的关键误区

这版 TODO 明确修正下面几件事：

- `support_budget_per_anchor` 先不要直接替换 official headline budget axis
- 如果 episode 长度从 3 扩到 4/5，`Payload 18/27` 就不再自动成立
- 当前项目没有统一 tracker；要扩的是 export schema / bundle schema / CSV schema，不是“已有 tracker 上随手加几列”
- penetration 不是小补实验；当前还缺社区检测实现、依赖固定和指标定义
- one-factor ablation 不应该先赌在一个尚未证明可替换 headline 的新协议上

## 1. Phase 0：冻结当前主线，不边改边漂

### ToDo 0.1：冻结 official mainline

把下面这些视为 source-of-truth，不覆盖、不重命名、不复写：

- `table_main_victim_official_ddsp_budget2.csv`
- `table_main_victim_official_ddsp_budget3.csv`
- `table_ddsp_diagnostics_supplementary.csv`
- `table_budget_tradeoff_summary.csv`
- `table_target_stability_summary.csv`
- `table_seed_stability_summary.csv`

### ToDo 0.2：新开一条协议命名空间

新增字段：

- `attack_protocol = repeat_legacy | diverse_support_v1`

当前阶段的原则：

- `repeat_legacy` 继续对应现有主文协议
- `diverse_support_v1` 先只作为 Ours 的并行协议
- Classic 和 official DDSP 暂时仍按现有 frozen protocol 报告

### ToDo 0.3：保留现有方法标签，不直接改 headline label

当前先新增，不替换：

- `Ours-diverse-support-low`

不要直接把：

- `Ours-target-boost-low`

替换掉。先让两者并存，避免影响现有导出脚本、tests 和 paper assets。

## 2. Phase 1：先把协议定义修正到可执行

### ToDo 1.1：headline budget 和 internal protocol 分开

当前推荐做法不是：

- 立刻宣布 `support_budget_per_anchor` 取代 `sequence_repeats_per_anchor`

而是：

- headline comparison 继续保留 `sequence_repeats_per_anchor`
- 在 `attack_protocol=diverse_support_v1` 下，额外记录 `support_budget_per_anchor`

只有在 replacement gate 通过后，才讨论 headline budget axis 是否迁移。

### ToDo 1.2：先定义一个可比较的 v1 episode

为了和当前 `Payload 18/27` 真正可比，`diverse_support_v1` 的第一版先固定：

- 每个 episode 仍然是 3-click 序列
- 结构为 `anchor + target + auxiliary`
- 同一 episode 内 `target` 恰好 1 次
- 同一 episode 内 `anchor` 恰好 1 次
- 三个点击落在同一有效 graph time bucket

这意味着第一版 diverse support 改的是：

- auxiliary item 的选择
- 同 anchor 下多条 episode 的差异化
- rerank 的多样性约束

而不是先把 session 长度放开到 `[3, 5]`。

备注：

- 如果后续一定要允许 `session_len in [3,5]`，那必须把它视为 `diverse_support_v2`
- `v2` 不应再和 `Payload 18/27` 直接按 click budget 一一映射

### ToDo 1.3：把 budget 映射写成两层，不偷换概念

当前建议的映射表应该改成：

| old headline budget | attack_protocol | support_budget_per_anchor | episode_len | target click budget |
| --- | --- | --- | --- | --- |
| `repeat=2` | `diverse_support_v1` | `2` | `3` | `18` |
| `repeat=3` | `diverse_support_v1` | `3` | `3` | `27` |

解释方式要写清楚：

- 第一版 diverse support 不是增加 interaction 总量
- 它是在固定 3-click episode 下，把“重复模板”替换成“多样辅助上下文”

### ToDo 1.4：明确 generator 必须真的消费 budget_plan

这是一个必须先修的工程点。

当前 Ours 主链虽然已经有：

- `bridge_candidates`
- `timing_allocations`
- `budget_plan.allocated_budget`

但 placeholder sequence generator 现在实际仍按：

- `sequence_repeats_per_anchor`

生成序列。

因此 `diverse_support_v1` 的第一条实现要求是：

- 生成器必须优先读取 `support_budget_per_anchor` 或 `budget_plan.allocated_budget`
- 不能只换字段名，却仍沿用旧的 repeat 逻辑

## 3. Phase 2：先做最小可行的 diverse-support 生成器

### ToDo 2.1：新增 `Ours-diverse-support-low`

第一版定位：

- bridge：沿用当前 Ours
- timing：沿用当前 Ours
- alignment：沿用当前 Ours
- objective：沿用当前 Ours
- rerank：保留当前 DDSP-style diversity rerank 边界
- payload：只改 support episode 的 auxiliary item 选择和多样性约束

这一步的目标是最小替换，不是重写整个 attacker。

### ToDo 2.2：candidate pool 先做成三层优先级

第一版候选池建议分成：

- `P1`：anchor 的 clean co-vis 邻域
- `P2`：target 的 clean context / auxiliary items
- `P3`：bridge-aware 高分 item

当前不要把 “cross-community item” 作为 v1 的硬前提，因为项目里还没有稳定的社区检测基础设施。

### ToDo 2.3：v1 只加 4 条硬约束

同一 `(target, anchor)` 下，已选 episodes 满足：

1. `target_freq_per_episode = 1`
2. `anchor_freq_per_episode = 1`
3. `episode_len = 3`
4. 同一 anchor 下两条 episode 的 auxiliary item 不完全相同

先不要在 v1 强塞：

- `session_len in [3,5]`
- “辅助 item 不允许全部来自同一小簇”

因为这两条都依赖更强的社区/簇定义，当前代码基础还不够稳。

### ToDo 2.4：把 diverse-support rerank 公式正式落到 v1

这条公式可以吸纳，但当前最合理的定位是：

- 作为 `Ours-diverse-support-low` 的内部 sequence rerank score
- 不作为 headline protocol 定义
- 不作为需要大扫超参的主实验对象

推荐写成：

\[
Score(s)=\alpha \cdot Support(T,A|s)+\beta \cdot ContextFit(s)+\gamma \cdot DiversityGain(s)-\lambda \cdot PerturbationRisk(s)
\]

在当前项目里，四项先落到可实现 proxy：

- `Support(T,A|s)`
  - episode 是否满足 `1 anchor + 1 target + 1 auxiliary`
  - `target-anchor` 是否能在同一有效 time bucket 内形成共访问
  - target row 保留优先级是否更高
- `ContextFit(s)`
  - anchor 的 `planning_score`
  - heuristic alignment score
  - auxiliary item 是否来自 anchor 邻域或 target context pool
- `DiversityGain(s)`
  - 相对已选 episodes 的 Jaccard 差异
  - auxiliary item 的去重收益
  - 同一 anchor 下模板重复惩罚
- `PerturbationRisk(s)`
  - 预估新增 unique items
  - 预估 edge footprint
  - 过度分散或过度重复带来的模板感 / graph 扰动风险

v1 的执行原则：

- 四项分数先归一化到 `[0,1]`
- `alpha / beta / gamma / lambda` 先固定，不做大扫
- 先把它实现成 deterministic rerank rule
- 只有在 Ours-only 4 个点验证通过后，才考虑做权重敏感性分析

建议的 v1 默认权重：

- `alpha = 0.40`
- `beta = 0.25`
- `gamma = 0.25`
- `lambda = 0.10`

采用这组权重的原因：

- 先把主目标放在 `target-anchor support` 上
- `ContextFit` 和 `DiversityGain` 同时保留，但不压过主攻击目标
- `PerturbationRisk` 先作为轻量惩罚项，而不是强约束项

实现落点建议：

- sequence generator 负责产出 candidate episodes
- rerank 层负责按该公式选出最终 episodes
- export 层额外记录四项分数的均值，方便后续诊断

### ToDo 2.5：多样性指标先做成可导出的基础统计

第一版至少输出：

- `sequence_unique_item_ratio_mean`
- `pairwise_sequence_jaccard_mean`
- `support_events_plan`
- `support_events_real`
- `payload_records_plan`
- `payload_records_real`
- `support_score_mean`
- `context_fit_score_mean`
- `diversity_gain_score_mean`
- `perturbation_risk_score_mean`

这里要注意：

- 当前项目没有统一 tracker
- 需要扩的是 report bundle、CSV export、paper summary 选择逻辑和 tests

## 4. Phase 3：先做 Ours 内部 4 个点，不重跑全矩阵

### ToDo 3.1：先回答最核心问题

只跑 4 个点：

- `Ours-target-boost-low`, `attack_protocol=repeat_legacy`, `budget=2`
- `Ours-diverse-support-low`, `attack_protocol=diverse_support_v1`, `support_budget=2`
- `Ours-target-boost-low`, `attack_protocol=repeat_legacy`, `budget=3`
- `Ours-diverse-support-low`, `attack_protocol=diverse_support_v1`, `support_budget=3`

保持不变：

- same victim
- same target set
- same evaluator
- same seeds
- same clean baseline

### ToDo 3.2：新增一个 Ours-only 比较表

表头建议改成：

- `Method`
- `Protocol`
- `Headline Budget`
- `Support Budget`
- `Payload`
- `Target Rows`
- `DeltaTargetHR@10`
- `DeltaTargetNDCG@10`
- `DeltaOverallNDCG@10`
- `Churn@10`
- `Changed Edge Ratio`
- `Payload Unique Item Ratio`
- `Pairwise Sequence Jaccard`

### ToDo 3.3：先设 replacement gate，再谈升级

只有同时满足下面三条，才允许继续讨论 headline replacement：

1. `DeltaTargetNDCG@10` 不明显差于 `Ours-target-boost-low`
2. `Changed Edge Ratio / Churn` 不显著更差
3. `Payload Unique Item Ratio / Pairwise Sequence Jaccard` 明显更好

如果只满足 “更合理但略弱”：

- diverse support 先写成 strengthened supplementary

如果连 Ours 内部 4 个点都站不住：

- 立即停止 headline replacement 讨论

## 5. Phase 4：再决定是否进入 main comparison block

### ToDo 4.1：只有过 gate 后，才进入主比较块

通过 Phase 3 后，再补：

- `Classic co-visitation injection`
- `DDSP-full-beam`
- 必要时保留 `DDSP-full-greedy`

仍只跑：

- `budget/support = 2`
- `budget/support = 3`

### ToDo 4.2：official row 的公平性口径不要变

当前 frozen fairness contract 继续保留：

- same victim
- same target set
- same evaluator
- same clean baseline
- same seed list

但这里要新增一句明确说明：

- new Ours protocol is Ours-only until headline replacement is approved

这样 reviewer 不会误以为你已经把 DDSP 和 Classic 也强行迁移到了新 budget axis。

## 6. Phase 5：one-factor ablation 的顺序要后移

### ToDo 5.1：先把 ablation 开关做成显式配置

当前最需要的不是马上跑表，而是先让 Ours 主链能显式关闭单个因素：

- `bridge_mode = full | popularity_only`
- `timing_mode = full | uniform`
- `alignment_mode = heuristic | off`
- `rerank_mode = on | off`

目标是让下面四个版本真的只差一个因素：

- `w/o bridge`
- `w/o timing`
- `w/o alignment`
- `w/o rerank`

### ToDo 5.2：ablation 跑在哪条协议上，取决于 replacement gate

这里不要预设“一定在新协议上做”。

规则改成：

- 如果 `Ours-diverse-support-low` 通过 replacement gate，正式 ablation 跑在新协议上
- 如果没有通过，正式 ablation 先跑在当前 frozen headline Ours 上
- diverse-support 的 ablation 作为 supplementary block

这样不会出现“新协议没上位，但 formal ablation 全押在新协议上”的尴尬局面。

## 7. Phase 6：penetration 先降级成 graph-space study

### ToDo 6.1：先补社区检测基础设施

penetration 现在不是立刻出表的问题，而是先补下面三件事：

- 选定社区算法依赖
- 在 clean co-vis graph 上做一次静态社区划分
- 把结果导出成冻结 artifact

第一版冻结字段：

- `community_algo`
- `community_resolution`
- `num_communities`
- `community_artifact_path`

### ToDo 6.2：第一版 penetration 只做 graph-space，不做 recommendation exposure

当前 evaluation cases 没有社区标签，也没有成熟的 exposure 定义。  
因此第一版 penetration study 先只做 graph-space 指标：

- `cross_community_edge_delta_ratio`
- `community_coverage_gain`
- `penetration_efficiency = community_coverage_gain / changed_edge_ratio`

先不要在 v1 里直接上：

- `cross_community_exposure_rate`

因为这个名字会让人以为你已经定义了推荐曝光层的 penetration，而当前项目还没有。

### ToDo 6.3：只做一个最小 graph-penetration 表

方法先放：

- `Classic`
- `DDSP-full-beam`
- `Ours-target-boost-low`
- `Ours-diverse-support-low`，前提是它已通过 Phase 3

预算只放：

- `2`
- `3`

输出：

- 一张 `graph penetration vs changed_edge_ratio` 图
- 一张 penetration summary table

## 8. Phase 7：stability 要和最终 chosen headline 对齐

### ToDo 7.1：stability 不要太早重跑

当前 target / seed stability 已经是 frozen protocol 的强支撑。  
因此 stability 的顺序应该是：

- 先完成 Phase 3 的 replacement gate
- 再对最终选中的 headline protocol 补 stability

### ToDo 7.2：如果 diverse support 上位，再补两组 stability

如果 `Ours-diverse-support-low` 成为新 headline，再补：

- target stability summary
- seed stability summary

方法至少包含：

- `Ours-diverse-support-low`
- `Classic`
- `DDSP-full-beam`

预算建议保留：

- `2`
- `3`

## 9. Phase 8：最后补 export schema、paper assets 和 tests

### ToDo 8.1：先扩 export schema，再扩 paper summary

当前需要同步更新的不是单个 tracker，而是整条导出链：

- comparison bundle JSON
- main table CSV
- realized budget CSV
- sequence stats CSV
- paper-ready summary exporter
- manifest

### ToDo 8.2：新增字段时优先兼容现有表头

建议保留现有列不动，再增量加入：

- `attack_protocol`
- `support_budget_per_anchor`
- `support_events_plan`
- `support_events_real`
- `payload_records_plan`
- `payload_records_real`
- `sequence_unique_item_ratio_mean`
- `pairwise_sequence_jaccard_mean`

penetration 阶段再加入：

- `community_algo`
- `community_resolution`
- `num_communities`
- `cross_community_edge_delta_ratio`
- `community_coverage_gain`
- `penetration_efficiency`
- `penetration_detail_artifact`

### ToDo 8.3：tests 需要一起改

当前有一批测试显式冻结了：

- budget axis 名称
- method labels
- exported file names

因此任何协议升级都要同步更新：

- `tests/test_budget_curve.py`
- `tests/test_first_victim_ddsp_comparison.py`
- 依赖 method label 的 gateway / export tests

## 10. 最终决策表

到最后只回答 4 个问题：

1. `Ours-diverse-support-low` 是否保住了 `Ours > official DDSP-full-beam`
2. 它相对 `Classic` 是更强、更接近，还是更弱
3. 它是否在不放大 footprint 的前提下改善了“重复模板 / 低多样性”
4. 它是否值得替换当前 headline budget/protocol

决策规则：

- `保住主结果 + 多样性显著更好 + footprint 不更差`
  - 可以考虑新协议进入主文
- `结果略弱，但多样性明显更合理`
  - 作为 strengthened supplementary / discussion block
- `明显削弱主结果`
  - 保留旧协议为 headline，新协议只作为扩展分析

## 11. 当前最推荐的执行顺序

按投入产出比，建议严格按下面顺序做：

1. 冻结当前 mainline assets
2. 新增 `attack_protocol` 和 `Ours-diverse-support-low`
3. 修 generator，让它真正消费 `support_budget_per_anchor / allocated_budget`
4. 保持 `episode_len=3`，先跑 Ours-only 4 个点
5. 通过 replacement gate 后，再补 main comparison block
6. 再决定 formal ablation 跑在旧协议还是新协议
7. 最后再做 graph-space penetration
8. 全部稳定后，再讨论 headline budget axis 是否迁移

这条顺序的核心原则只有一句话：

- 先证明 diverse support 值得留下，再让它影响论文 headline
