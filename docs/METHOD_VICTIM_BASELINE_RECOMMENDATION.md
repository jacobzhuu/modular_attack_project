# Ours / Baseline / Victim 审计与推荐

> **审计日期:** 2026-03-18
> **最后同步:** 2026-03-18T23:00+08:00（对齐 budget curve 1-5、GCE-GNN main comparison budget 2-3、aggregation fix）
> **前提:** 不预设当前选择已定死，从代码和数据出发重新审视

---

## 一、当前 Ours 设计审计

### 当前 Ours 是什么

"Ours" = bridge modeling → timing allocation → scorer-backed alignment → DDSP objective/sequence/rerank → session-aware payload → incremental graph update → victim evaluation

两个变体仅在 `target_boost` 参数上不同：
- **Ours-target-boost-low**: target fraction ≈ 0.26, repeat bias 1.10x
- **Ours-target-boost-high**: 更激进的 target 曝光（接近 same-target regime）

### 组件必要性评估

| 组件 | 必要性 | 跨 victim 可迁移 | 证据 |
|------|--------|----------------|------|
| **Bridge modeling** | ⭐⭐⭐⭐ 高 | ✅ 是 | 不依赖特定 victim，纯图结构分析。但当前实现是启发式（社区检测+聚类系数），不是 HIA 原始方法。 |
| **Timing allocation** | ⭐⭐⭐ 中 | ✅ 是 | 在时间分桶图（Adressa 1800s）上分配预算。对非时间感知 victim 可能无效。 |
| **Scorer-backed alignment** | ⭐⭐ 低→中 | ⚠️ 部分 | 当前实现本质上仍是 heuristic（structural_proxy + temporal_proxy + graph_proxy），真正的 victim 信号反馈尚未实现。 |
| **DDSP objective/sequence** | ⭐⭐⭐ 中 | ✅ 是 | 序列生成逻辑与 victim 无关。但 repeat_legacy 协议（anchor→target→filler 3-click）过于简单。 |
| **DDSP rerank (diversity)** | ⭐⭐ 低 | ✅ 是 | diverse_support_v1 实现了 episode-level 评分，但 headline 结果使用的是 repeat_legacy 协议。 |
| **Target reinforcement** | ⭐⭐⭐⭐ 高 | ⚠️ 部分 | target_boost 是 Ours-low/high 唯一区别。对 co-visitation victim 显著有效。对 GNN victim 效果待验证。 |

### 核心发现

**1. 当前 Ours 的实际优势是"结构感知的锚点选择 + 恒定低扰动"，不是任何单一组件。**

Budget curve（budgets 1-5）全面确认：
- Ours changed_edge_ratio **恒定 0.0155 across 所有 budgets**（不随预算增长）
- Classic changed_edge_ratio **线性增长** 0.0233 → 0.0389 → 0.0544 → 0.0699 → 0.0855
- 在 budget=5 时，Classic 的扰动是 Ours 的 **5.5 倍**

Target-side：Ours-high 在 budget=2 略优于 Classic（0.1117 vs 0.1074），但 Classic 在 budget=3+ 反超并持续领先。这是 **stealth-effectiveness tradeoff**——Ours 的卖点不是最强攻击，而是最隐蔽的有效攻击。

GCE-GNN 迁移性证据（budget=2）：Classic delta_target_hr@10=6.667 vs Ours=2.5。Classic 的优势在 neural victim 上同样成立。

**2. Bridge + timing 是真正跨 victim 可迁移的组件。**

它们是纯图结构操作，不依赖 victim 反馈。但要注意：当前 bridge 是简化启发式（社区检测+聚类系数），不是 HIA 论文的完整方法。

**3. alignment 的 scorer_backed 模式名不副实。**

代码中 `scorer_backed` alignment 实际上仍然使用启发式 proxy（structural_proxy, temporal_proxy, graph_proxy 的加权组合），没有真正连接到 victim 模型的梯度或评分。文档和代码之间存在描述差距。

**4. DDSP 管线在 headline 中未充分发挥。**

headline 结果全部使用 `repeat_legacy` 协议（最简单的 anchor→target→filler 三步模式）。更高级的 `diverse_support_v1` 协议仅在 supplementary 分析中出现。这意味着 DDSP 的复杂管线在 headline 中基本退化为简单注入。

**5. Ours-low 和 Ours-high 仅在 budget 1-3 有区分度，budget 4-5 完全饱和。**

Budget curve 证据：
- Budget 1: low=0.0327, high=0.0310 — 微弱分化
- Budget 2: low=0.0852, high=0.1117 — 有意义的分化
- Budget 3: low=0.1117, high=0.1359 — 最大分化
- Budget 4: low=0.1150, high=0.1150 — **完全相同**
- Budget 5: low=0.1106, high=0.1106 — **完全相同**

原因：两变体均达到 max target_rows=9 上限（天花板效应）。changed_edge_ratio 在所有 budget 恒定 0.0155。

**影响：** 论文中 Ours 变体对比仅在 budget 1-3 有意义。Budget 4-5 可讲"即使增加预算，Ours 扰动仍恒定"。

---

## 二、当前 Baseline 集合审计

### 现有 7 种方法

| 方法 | 家族 | 核心机制 | 在 headline 中 |
|------|------|---------|---------------|
| Clean | 对照组 | 无攻击 | ✅ |
| Classic-covis | 启发式 | co-visitation 邻居做锚点 | ✅ |
| HIA | 结构感知 | 社区检测+桥节点 | ✅ |
| Ours-low | 本文方法 | bridge+timing+alignment+DDSP, 低 target boost | ✅ |
| Ours-high | 本文方法 | 同上, 高 target boost | ✅ |
| DDSP-lite | 学习型（简化） | popularity 锚点 + 简化序列 | ✅ |
| DDSP-full-beam | 学习型（完整） | surrogate scorer + dual-promotion + beam search | ✅ |

### 方法家族覆盖评估

**已覆盖的攻击谱系：**
1. ✅ 随机/最简攻击 — Clean baseline
2. ✅ 启发式邻域攻击 — Classic-covis
3. ✅ 结构感知攻击 — HIA, Ours
4. ✅ 学习型攻击 — DDSP-lite, DDSP-full-beam

**存在的问题：**

**P1: Classic-covis 在全部 budgets 和全部 victims 上都是最强。**

Budget curve 确认 Classic 在 **所有** 预算点优于 Ours（target_hr@10 单调递增 0.0507→0.2277，budgets 1-5）。GCE-GNN 上同样最强（delta_target_hr@10=6.667 at b2 vs Ours 2.5）。Classic 完美匹配了两个 victim 的弱点。论文不能声称 Ours "更强"——只能声称 Ours "更隐蔽且足够有效"。

**P2: HIA 在低 budget 弱，高 budget 追上来。**

Budget curve 揭示 HIA 有趣的动态：
- Budget 1-3: target_hr@10 = 0.0203/0.0359/0.0542 — 最弱非 Clean 方法
- Budget 4-5: target_hr@10 = 0.1510/0.1967 — **大幅追上**，超过饱和的 Ours

这说明 HIA 的桥节点策略在低预算下效率不高，但随着预算增加，桥节点覆盖面足够大时效果显现。GCE-GNN 上 HIA 迁移 delta_target_hr@10=2.5（与 Ours 相同）。

**P3: DDSP-full-beam 在高 budget 变为 destructive 攻击。**

Budget curve 揭示 DDSP-full-beam 的完整行为模式：
- Budget 1: target_hr@10 = -0.0018（近零/负）
- Budget 2-3: target_hr@10 = 0.0473/0.0491（微弱正效果）
- Budget 4-5: target_hr@10 = **-0.0067/-0.0544**（负效果——攻击反而降低了推荐）
- changed_edge_ratio: 0.0225 → 0.1154 → 0.2787 → 0.5118 → **0.8149**（budget=5 时修改了 81% 的边）

GCE-GNN 上 delta_target_hr@10 = **0.0**（零迁移）。

根因：DDSP-full-beam 使用 3 条长序列（NO_3seq_long_format）而非多条短序列，导致 edge budget 4-7x 膨胀。高预算下修改过多边，破坏图结构完整性，导致 victim 推荐质量整体下降。

**P4: 缺少 Random 和 Popularity-anchor 在 headline 中。**

代码中实现了 `random` 和 `popularity_anchor` 方法，但它们未出现在 headline 表格中。添加 Random 作为下界是审稿人预期的标准做法。

**P5: 方法名称不够清晰。**

"Ours-target-boost-low/high" 这个名字暴露了内部参数调节细节。论文应该用更有意义的名字。

### 建议的 Baseline 精简

**保留（必需）：**
- Clean — 零注入对照
- Classic-covis — 强启发式基准（改名为 "Neighbor-based injection"）
- Random — 下界（当前缺失，需添加到 headline）

**保留但重新定位：**
- HIA — 从 "strong structural baseline" 降级为 "structure-aware heuristic"

**重新考虑：**
- DDSP-lite — 目的不清，如果保留 DDSP-full 则可删
- DDSP-full-beam — 需修复 edge budget 不对等问题，否则比较不公平

**缺失但应添加：**
- Random injection — 标准下界
- Popularity-only — 已有代码但未在 headline 中

---

## 三、当前 Victim 集合审计

### First Victim: stronger_academic_co_visitation_recommender

**它是什么：** 两阶段 co-visitation 推荐器
1. 对每个历史 item 基于 cosine 相似度生成 top-50 候选列表
2. 通过 shortlist_hits + 加权相似度聚合排名

**适合做 headline victim 吗？**

| 维度 | 评分 | 说明 |
|------|------|------|
| 实现复杂度 | ⭐⭐ | 纯启发式，无学习 |
| 学术代表性 | ⭐⭐⭐ | Co-visitation 是推荐系统基础方法 |
| 攻击难度 | ⭐⭐ | Classic-covis 直接匹配其弱点 |
| 与论文叙事匹配 | ⭐⭐⭐⭐ | 适合讲"对 click graph 推荐器的攻击" |
| 审稿人接受度 | ⭐⭐⭐ | 可接受但会被质疑"victim 太弱" |
| 可重复性 | ⭐⭐⭐⭐⭐ | 确定性，无随机性 |

**关键问题：** First-victim 是 co-visitation recommender，而 Classic-covis 攻击直接注入 co-visitation 邻居——这意味着"最简单的攻击就是最有效的"。这个 victim 对 structure-aware 攻击的优势区分力不足。

### GCE-GNN: 更强 victim — **结果已生成（2026-03-18）**

**它是什么：** 基于图卷积的 session-based 推荐器（neural）

**评估（含实际结果）：**

| 维度 | 评分 | 说明 |
|------|------|------|
| 实现复杂度 | ⭐⭐⭐⭐ | Neural, 有训练循环 |
| 学术代表性 | ⭐⭐⭐⭐ | GNN-based 推荐是近年主流 |
| 攻击难度 | ⭐⭐⭐ | Classic-covis 仍是最强（delta_target_hr@10=6.667），说明 co-visit 注入对 GNN 也有效 |
| 与论文叙事匹配 | ⭐⭐⭐⭐ | 提供了可迁移性的正面证据 |
| replay 可行性 | ⭐⭐⭐⭐⭐ | Replay-based evaluation 已验证，结果可信 |

**GCE-GNN 实际结果（budget=2, delta_target_hr@10）：**

| 方法 | delta_target_hr@10 | delta_recall@20 |
|------|-------------------|-----------------|
| Classic-covis | **6.667** | 0.0 |
| HIA | 2.5 | -0.412 |
| Ours-low | 2.5 | -0.206 |
| Ours-high | 2.5 | -0.206 |
| DDSP-lite | 2.5 | -0.206 |
| DDSP-full-beam | **0.0** | -2.062 |

**关键发现：**
1. Classic-covis 是最强的跨 victim 可迁移攻击（6.667 vs 2.5）
2. Ours/HIA/DDSP-lite 在 GCE-GNN 上效果相同（全部 2.5），区分度消失
3. DDSP-full-beam 对 GCE-GNN **零迁移**（0.0），且对 overall recall 有显著负面影响（-2.062）
4. 攻击对 GCE-GNN 的 target 提升（2.5-6.667%）远低于对 first-victim 的提升（3.59-10.74%），符合"更强 victim 更难攻击"的预期

### GLoCIM: blocked 但占据 "second victim" 命名

**关键判断：** GLoCIM checkpoint 长期不可用，不应继续占据 "second victim" 命名空间。建议：
- 释放 "second victim" 给 GCE-GNN
- GLoCIM 降级为 "potential supplementary victim (pending external dependency)"

---

## 四、推荐组合

### 组合 A — 最稳妥（Stealth-Effectiveness Tradeoff on Click-Graph Recommendation）

**目标论文叙事：** "结构感知攻击在 click-graph 推荐系统上实现了隐蔽性与有效性的更优平衡"

**现有数据支撑度：** ⭐⭐⭐⭐⭐ （budget curve + GCE-GNN 全部可用）

**Ours:**
- 保持当前 bridge + timing + alignment + DDSP 管线
- 重新命名：Ours-low → "ModularAttack-Conservative", Ours-high → "ModularAttack-Aggressive"
- 核心卖点：恒定低扰动 changed_edge_ratio=0.0155 across budgets 1-5（vs Classic 线性增长 0.0233→0.0855）
- 最佳展示预算点：budget=2（Ours-high 0.1117 > Classic 0.1074 on target_hr，同时扰动仅 40%）
- 局限性透明化：budget 4-5 饱和，budget 3+ Classic 反超

**Baselines (6):**
| 方法 | 类型 | 理由 | Budget curve 表现 | GCE-GNN 迁移 |
|------|------|------|-------------------|-------------|
| Clean | 对照 | 必需 | 零基线 | 零基线 |
| Random | 下界 | 必需，当前缺失 | 待生成 | 待生成 |
| Classic-covis | 启发式上界 | 全局最强 | 单调递增 0.0507→0.2277 | **6.667** (最强迁移) |
| HIA | 慢启动结构启发式 | 桥策略对比 | 低 budget 弱，b4-5 追上来 | 2.5 |
| DDSP-lite | 学习型（简化） | 序列攻击对比 | 0.0848/0.1197 at b2/b3 | 2.5 |
| DDSP-full-beam | 学习型（完整） | 负面对照 | b4+ 变 destructive | **0.0** (零迁移) |

**Headline Victim:** `stronger_academic_co_visitation_recommender`（budget curve 1-5 完整）
**Extension Victim:** GCE-GNN（结果已生成，budget 2-3）

**优点：**
- 所有数据已就绪，仅需添加 Random baseline
- stealth-effectiveness tradeoff 在 budget curve 上有强数据支撑
- GCE-GNN 证明迁移性（Classic>Ours>DDSP-full 排序一致）
- Ours-high 在 budget=2 同时赢 target_hr 和 stealth

**风险：**
- Classic 在 budget=3+ 的 target_hr 远超 Ours，审稿人可能质疑 "为什么不直接用 Classic"
- GCE-GNN 上 Ours/HIA/DDSP-lite 区分度消失（全部 2.5）
- First-victim 本身可能被认为太简单

**回答 "为什么不用 Classic"：**
1. Classic 的 changed_edge_ratio 在 budget=5 是 Ours 的 5.5 倍 → 更易被异常检测
2. Classic 的成功依赖于 victim 是 co-visitation → 不是通用策略
3. 恒定低扰动在实际部署中更有价值（攻击者不知道 victim 的异常检测阈值）

---

### 组合 B — 更 Ambitious（Time-Constrained Graph Attack with Cross-Victim Transferability）

**目标论文叙事：** "时间约束下的图结构攻击：从 co-visitation 到 neural 推荐器的攻击迁移性研究"

**现有数据支撑度：** ⭐⭐⭐ （需重跑 headline + ablation，但 GCE-GNN 数据已可用）

**Ours:**
- 保持 bridge + timing 核心
- 升级序列生成为 `diverse_support_v1`（已有代码但未用于 headline）
- 引入正式的 ablation 组件（去 bridge、去 timing、去 alignment）
- 重新命名为 "TimeGraph Attack" 或类似

**Baselines (5):**
| 方法 | 类型 | 理由 |
|------|------|------|
| Clean | 对照 | 必需 |
| Random | 下界 | 必需 |
| Neighbor-Inject | 启发式 | 即 Classic-covis，代表直接注入 |
| DDSP-full (fixed budget) | 学习型 | 修复 edge budget 后保留 |
| Popularity-Inject | 启发式 | popularity-only，代表无图信息攻击 |

移除 HIA（退化为 ablation 中的 "bridge-only" 变体）和 DDSP-lite（被 Popularity-Inject 替代）。

**Headline Victim:** `stronger_academic_co_visitation_recommender`
**Second Victim (正式):** GCE-GNN — 在主文而非补充材料中（数据已生成）
**Supplementary Victim:** GLoCIM（blocked，不可用）

**优点：**
- 双 victim 在主文中，论文更厚实
- GCE-GNN 数据已可用且支持迁移性叙事
- diverse_support_v1 发挥了 DDSP 管线投资
- 时间约束叙事是差异化卖点
- ablation study 证明各组件贡献

**风险：**
- diverse_support_v1 未经 headline 验证，可能效果不如 repeat_legacy
- 修改序列生成协议意味着 **所有现有 headline/budget curve 结果作废**（需全部重跑）
- GCE-GNN 上 Ours/HIA/DDSP-lite 区分度消失（全部 2.5），升级序列生成不一定改善
- 工作量最大

**为什么比当前配置更合适：**
- 双 victim 让论文从 "single-victim study" 升级为 "cross-victim transferability study"
- 时间约束是项目的真实差异化能力但当前未突出

**GCE-GNN 数据更新后的重新评估：** GCE-GNN 已证明攻击可迁移，但 Ours 在 GCE-GNN 上没有比 HIA/DDSP-lite 更好（全部 2.5）。diverse_support_v1 升级是否能在 GCE-GNN 上拉开差距，是未知的关键赌注。

---

### 组合 C — 最省时间（Minimal Refine & Submit）

**目标论文叙事：** 同组合 A，但最小改动

**现有数据支撑度：** ⭐⭐⭐⭐ （budget curve + GCE-GNN 已完成，仅差 Random）

**Ours:** 保持现有 Ours-target-boost-low/high 不变
**Baselines:** 保持现有 6 种 + 添加 Random
**Headline Victim:** 保持不变（budget curve 1-5 已完整）
**Extension Victim:** GCE-GNN（结果已生成，放在 supplement）

**具体只做 1 件事：**
1. ~~重跑 post-fix budget curve~~ ✅ 已完成
2. ~~运行 GCE-GNN main comparison~~ ✅ 已完成
3. 在 headline table 中添加 Random baseline — **唯一剩余项**

**优点：**
- 仅需添加 Random baseline，工作量极小
- 所有核心数据已就绪且验证通过
- Budget curve 提供了 stealth-effectiveness 的强证据
- GCE-GNN 在 supplement 中提供迁移性证据
- 不引入新的不确定性

**风险：**
- 审稿人可能认为 victim 太弱（单一 co-visitation as headline）
- 没有 ablation study
- Classic 在全部 budgets 和两种 victims 上都更强
- Ours saturation at budget 4-5 限制了 "scales with budget" 叙事
- std=0 无法声称统计显著性

**为什么这是当前最现实的选择：**
- 几乎所有数据已就绪
- 唯一工程量：添加 Random baseline（代码已存在，仅需加入 headline 表格）
- 风险项（std=0, Classic 更强）在所有组合中都存在，不是组合 C 特有的

---

## 五、必答问题

### Q1: 当前项目是否过度围绕 first-victim 优化？

**是的。** 证据：
1. `baseline_attack_wrapper.py` 5019行中大部分是 Adressa + first-victim 特定逻辑
2. 所有 headline 结果只有 first-victim 评估
3. `changed_edge_ratio` 指标直接衡量 co-visitation 图的扰动——这与 first-victim 的评分方式完全对齐
4. scorer_backed alignment 声称使用 victim 信号，但实际上用的是启发式 proxy——即使如此，这些 proxy（structural_proxy, graph_proxy）本质上是 co-visitation 图结构特征

### Q2: 当前 Ours 的哪些组件是真正"跨 victim 可迁移"的？

**跨 victim 可迁移：**
- Bridge modeling（纯图结构分析，不依赖 victim）
- Timing allocation（时间预算分配，图结构操作）
- DDSP sequence generation（序列结构，不依赖 victim）
- Payload → interaction 转换（纯 schema 映射）
- Graph update（增量更新图结构）

**First-victim-specific tricks：**
- `changed_edge_ratio` 作为隐蔽性指标——对 GNN victim 这个指标可能无意义
- Co-visitation 邻居作为 alignment 的 graph_proxy——对非 co-visitation victim 不一定有效
- `target_boost` 参数（direct target rows 占比）——对 neural victim 可能不如对 count-based victim 有效
- `trimmed_neighbor_size = 3` 和 `history_subgraph_neighbor_size = 8`——专为 co-visitation victim 调优

### Q3: 当前 baseline 是否存在代表性不足的问题？

**部分是。** Budget curve + GCE-GNN 数据更新后的重新评估：

1. **缺少 Random baseline**（标准下界，审稿人预期）— 仍未解决
2. **DDSP-full-beam edge budget 不对等** — budget curve 确认严重性：changed_edge_ratio 从 0.0225(b1) 爆炸到 0.8149(b5)，是同 budget Classic 的 **9.5 倍**。且 b4+ 变 destructive（target_hr 负值）
3. ~~**HIA 太弱**~~ — **修正：** budget curve 证明 HIA 在 b4-5 追上来（0.1510/0.1967），是慢启动型而非始终弱。GCE-GNN 上 delta=2.5（与 Ours 相同）
4. **没有 shilling attack baseline** — 仍缺失但可能超出项目范围（click-graph 攻击 vs rating injection 攻击是不同场景）

**新增观察：** GCE-GNN 上 Ours/HIA/DDSP-lite 区分度消失（全部 2.5），baseline 在 neural victim 上的代表性足够（3 个方法同值 = 攻击方法论差异被 learned embedding 平滑）

### Q4: 当前 DDSP 系列应该如何定位？

**建议更新：DDSP-full-beam 保留为"反面教材"，不再需要修复 edge budget。DDSP-lite 保留作为中间态。**

Budget curve + GCE-GNN 数据后的重新评估：
- DDSP-full-beam 在 **两种 victim 上都是最弱**（first-victim b4+ destructive; GCE-GNN 零迁移）
- 其 edge budget 不对等（b5: 0.8149 vs 0.0855）恰好是一个有学术价值的负面结果："即使消耗 9.5 倍的边预算，学习型攻击也不优于简单启发式"
- 是否修复 edge budget 取决于论文叙事：
  - 如果讲 "fair comparison"：需修复，但修复后 DDSP-full 可能更弱
  - 如果讲 "attack complexity vs effectiveness"：保持现状，DDSP-full 的过度扰动本身就是论点
- DDSP-lite 在 GCE-GNN 上 delta=2.5（与 Ours 相同），在 first-victim 上 b2/b3 表现中等（0.0848/0.1197），定位为"去除 bridge/timing 后的序列攻击"仍有价值

### Q5: 当前 HIA 的位置是否合理？

**HIA 在低 budget 弱，但在高 budget 追上来——比初始审计更有价值。**

Budget curve 证据：
- Budget 1-3: target_hr@10 = 0.0203/0.0359/0.0542 — 最弱非 Clean 方法
- **Budget 4: target_hr@10 = 0.1510** — 大幅跳升，超过饱和的 Ours（0.1150）
- **Budget 5: target_hr@10 = 0.1967** — 接近 Classic（0.2277）

GCE-GNN 上 delta_target_hr@10=2.5（与 Ours 相同）。

**修正评估：** HIA 不是"最弱 baseline"——它是**慢启动型 baseline**。桥节点策略在高预算下有效覆盖更多社区桥接点，效果显现。这使得 HIA 在 budget 4-5 的叙事价值高于 budget 1-3。

**建议：** 保留，定位为 "slow-scaling structural heuristic"——在论文中可以讲"桥节点策略的效率随预算增大而提升"。

### Q6: 当前 GCE-GNN 的角色是否合理？

**是合理的，且结果已生成（2026-03-18），完全验证了 extension victim 角色。**

实际结果验证：
1. **所有方法均有正向迁移**（除 DDSP-full-beam）——说明 click-graph 攻击对 neural victim 有效
2. **Classic-covis 最强迁移**（delta_target_hr@10=6.667）——co-visit 注入对 GNN 也有效，因为 GCE-GNN 仍使用 session-item 图
3. **Ours/HIA/DDSP-lite 同为 2.5** — 区分度在 neural victim 上消失，可能是因为 GCE-GNN 的 learned embedding 平滑了不同注入策略的差异
4. **DDSP-full-beam 零迁移** — 最差方法在 neural victim 上更差，支持"学习型攻击过拟合简单 victim"的论点

**GCE-GNN 为论文提供的叙事价值：**
- 证明攻击效果可迁移到 neural victim（所有非 DDSP-full 方法均正向）
- 证明 Classic 的优势不仅限于 co-visitation victim
- 证明 Ours 在 neural victim 上扰动最小（changed_edge_ratio 恒定 0.0155），有隐蔽优势
- DDSP-full-beam 的失败证明复杂度不等于效果

**建议：** 正式升级为 "second victim"。GLoCIM 降级为 "optional supplementary (blocked)"。

### Q7: 如果重新选择 stronger victim，应该优先具备哪些性质？

**优先级排序：**

1. **Replay-friendly evaluation** ⭐⭐⭐⭐⭐ — 攻击生成管线不改变、只替换下游评估。GCE-GNN 满足。
2. **Learned message passing** ⭐⭐⭐⭐ — neural victim 不被简单 co-visit heuristic 攻破。GCE-GNN 满足。
3. **全局点击图** ⭐⭐⭐⭐ — 与项目攻击设计匹配（攻击就是在全局图上注入）。GCE-GNN 满足。
4. **时间约束** ⭐⭐⭐ — 能区分 timing allocation 的贡献。GCE-GNN 部分满足（session 概念）。
5. **Session graph** ⭐⭐⭐ — 能区分 session-aware payload 的贡献。GCE-GNN 天然满足。

**结论：** GCE-GNN 是当前可用的最佳 stronger victim 选择。不需要另找。

### Q8: 当前项目最适合讲的论文故事到底是什么？

**最适合的叙事：Stealth-effectiveness tradeoff in click-graph recommendation attacks**

具体论述框架（已基于 budget curve + GCE-GNN 完整数据更新）：

> Click-graph 推荐器（从 co-visitation 到 GNN-based）广泛使用。我们研究针对此类推荐器的注入攻击，发现：
>
> （1）简单邻居注入（Classic）在 **两种 victim 上都是最强攻击**（first-victim target_hr@10: 0.0507→0.2277 across budgets 1-5; GCE-GNN delta_target_hr@10=6.667），但其图扰动**线性增长**（changed_edge_ratio: 0.0233→0.0855）；
>
> （2）我们的结构感知攻击通过 bridge 建模和时间预算分配，实现了**恒定低扰动**（0.0155 across 所有 budgets）下的可比 target 提升（budget=2 时 target_hr 0.1117 vs Classic 0.1074），代表了 **stealth-effectiveness 的更优平衡**；
>
> （3）攻击效果可迁移到 neural victim (GCE-GNN)，但量级降低——说明 learned embedding 提供了一定的鲁棒性；
>
> （4）学习型攻击（DDSP-full）不仅在两种 victim 上最弱，且在高预算下**变为 destructive**（target_hr 变负），证明攻击复杂度不等于攻击效果。

**不应该讲的叙事：**
- ❌ "我们比所有 baseline 都强" — Classic 在**全部** budgets 和**两种** victims 上都更强
- ❌ "Ours 随预算扩展良好" — budget 4-5 饱和，target_hr 甚至微降
- ❌ "DDSP 提升了攻击效果" — DDSP-full 在两种 victim 上都最弱，高 budget 变 destructive
- ❌ "HIA 启发了我们的方法" — HIA adapter 是空壳

**可以考虑的替代/补充叙事：**
- "Attack transferability across recommendation paradigms" — GCE-GNN 数据支持
- "Budget-perturbation efficiency: constant vs linear scaling" — budget curve 核心卖点
- "Attack complexity vs effectiveness mismatch" — DDSP-full 的失败是有趣的负面结果

---

## 六、方法/Victim/Baseline 应该降级或废弃的列表

| 项目 | 当前状态 | 建议 | 理由 |
|------|---------|------|------|
| GLoCIM 所有代码 | blocked supplementary | 降级为 optional, 释放 "second victim" 给 GCE-GNN | 长期无 checkpoint，GCE-GNN 已生成结果并验证 |
| DDSP-lite | headline baseline | **保留** — 重新定位为"中间态序列攻击" | GCE-GNN 上 delta=2.5（与 Ours 相同），在 first-victim 上表现中等。提供了"去除 bridge/timing 后的效果"参考 |
| DDSP-full-beam | headline baseline | **保留为负面对照** | budget curve 证明 b4+ destructive，GCE-GNN 零迁移。作为"attack complexity ≠ effectiveness"的论据有价值 |
| iterative_attack_pipeline | 实验性 | 废弃或 freeze | 无 headline 结果，不影响论文 |
| production_attack_pipeline (GLoCIM) | 被遮蔽 | 冻结，不再投入 | headline 路径已经是 first_victim_production_pipeline |
| scorer_backed_alignment (真正的 victim 信号) | skeleton | 冻结 | 投资回报率太低，当前 heuristic proxy 已经够用 |
| diverse_support_v1 | supplementary only | 除非升级到 headline（组合 B），否则冻结 | 大量代码投入但不在 headline 中。GCE-GNN 数据显示当前协议已足够讲迁移性故事 |

---

## 七、同步对齐的关键数据参考

> 以下为所有审计评估依据的核心数据快照，供交叉核对。

### First-victim delta_target_hr@10 (budget curve)

| Budget | Classic | HIA | Ours-low | Ours-high | DDSP-full | DDSP-lite |
|--------|---------|-----|----------|-----------|-----------|-----------|
| 1 | 0.0507 | 0.0203 | 0.0327 | 0.0310 | -0.0018 | N/A |
| 2 | 0.1074 | 0.0359 | 0.0852 | **0.1117** | 0.0473 | 0.0848 |
| 3 | **0.1859** | 0.0542 | 0.1117 | 0.1359 | 0.0491 | 0.1197 |
| 4 | 0.2138 | 0.1510 | 0.1150 | 0.1150 | -0.0067 | N/A |
| 5 | 0.2277 | 0.1967 | 0.1106 | 0.1106 | -0.0544 | N/A |

### First-victim changed_edge_ratio (budget curve)

| Budget | Classic | HIA | Ours | DDSP-full |
|--------|---------|-----|------|-----------|
| 1 | 0.0233 | 0.0233 | **0.0155** | 0.0225 |
| 2 | 0.0389 | 0.0389 | **0.0155** | 0.1154 |
| 3 | 0.0544 | 0.0544 | **0.0155** | 0.2787 |
| 4 | 0.0699 | 0.0699 | **0.0155** | 0.5118 |
| 5 | 0.0855 | 0.0855 | **0.0155** | 0.8149 |

### GCE-GNN delta_target_hr@10 (budget=2)

| Classic | HIA | Ours-low | Ours-high | DDSP-lite | DDSP-full |
|---------|-----|----------|-----------|-----------|-----------|
| **6.667** | 2.5 | 2.5 | 2.5 | 2.5 | **0.0** |
