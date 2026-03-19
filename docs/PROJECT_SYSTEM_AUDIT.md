# Project System Audit

> **审计日期:** 2026-03-18
> **最后同步:** 2026-03-18T23:00+08:00（对齐 budget curve 1-5、GCE-GNN main comparison、aggregation fix）
> **审计范围:** 全项目代码架构、方法设计、资产状态、实验协议
> **项目规模:** 182 Python 文件, ~40,800 行代码, 57 测试文件, 55 文档文件, 28+ artifact 目录

---

## 一、项目总体架构概览

### 三层设计（adapters → interfaces → wrappers）

```
adapters/         低层模块提取（DDSP 4文件=真实, HIA 3文件=空壳, GLoCIM 7文件=真实）
  ├── ddsp/       1,167 LOC — 忠实的 DDSP 提取（objective, sequence, rerank, writer）
  ├── hia/        6 LOC — 纯占位符（bridge_helpers, temporal_importance, injection_utils）
  └── glocim/     2,048 LOC — 双模式 victim (direct + proxy)

interfaces/       合约层
  ├── attack_contracts.py    428 LOC — 冻结数据类（AttackBudget, VictimRuntimeBundle）✅ 生产级
  ├── pipeline_interface.py  130 LOC — 4模式调度器 ✅ 生产级
  ├── bridge_interface.py    19 LOC — 透传 stub ⚠️
  ├── timing_interface.py    19 LOC — 透传 stub ⚠️
  └── payload_interface.py   29 LOC — 透传 stub ⚠️

wrappers/         可调用包装层（22 文件）— 项目核心
  ├── 攻击流水线核心: bridge, timing, alignment, DDSP 四件套, graph, log_write
  ├── victim_baseline_wrapper.py   2,254 LOC — first-victim 完整实现（最大的 victim 文件）
  ├── baseline_attack_wrapper.py   5,019 LOC — **全项目最大文件** ⚠️ 耦合风险
  └── gce_gnn_victim_wrapper.py    395 LOC — GCE-GNN extension

pipelines/        编排层（4 文件）
  ├── minimal_attack_pipeline.py              647 LOC — 研究基础管线
  ├── first_victim_production_pipeline.py      421 LOC — headline 管线（9步）
  ├── production_attack_pipeline.py            427 LOC — GLoCIM production 管线
  └── iterative_attack_pipeline.py             ~300 LOC — 多轮攻击（实验性）

experiments/      63 文件 — 演示/报告/导出脚本
tests/            57 文件 — 以 smoke test 为主
configs/          3 JSON — pipeline_default, graph_builder_default, adressa_default
data_prep/        3 文件 — MIND + Adressa 数据摄入
docs/             55 文件 — 丰富但部分陈旧
artifacts/        28+ 目录 — 四级资产分类系统
```

### 数据流（headline 主线: first_victim_production_pipeline 9步）

```
Base Interactions
    │
    ├─ 1. Build clean production graph assets
    ├─ 2. Bridge structure modeling (社区检测 + 桥节点评分)
    ├─ 3. Timing allocation (时间预算分配)
    ├─ 4. Scorer-backed alignment (目标-锚点对齐评分)
    ├─ 5. DDSP objective → sequence → rerank (有效载荷生成)
    ├─ 6. Session-aware payload writing (有效载荷写入)
    ├─ 7. Incremental graph asset update (图增量更新)
    ├─ 8. First-victim inference (co-visitation 推荐器推断)
    └─ 9. Evaluation reporting + provenance (结果报告)
```

---

## 二、当前设计优点

### 1. 冻结合约 + 声明门控系统（高成熟度）

- `AttackBudget` 冻结 dataclass 8字段，`__post_init__` 强验证
- 6条件 claim gate 全部 PASS，每个 headline 结果携带 runtime provenance
- 四级资产分类系统（headline_valid / extension_valid / deprecated / archival_only）
- `MASTER_ASSET_MANIFEST.json` 336行，权威分类

**评估：** 这是项目最成熟的部分，在同类研究项目中罕见地规范。

### 2. 优雅的适配器降级策略

所有 wrapper 使用 `getattr(..., None)` 探测 adapter，adapter 不存在时回退到内建启发式逻辑。这意味着：
- HIA adapter 虽然是空壳，但 bridge/timing wrapper 仍然可用
- DDSP adapter 有完整 PyTorch 实现，但 CPU-only 环境也能运行
- 无硬依赖、无运行时崩溃

### 3. Victim 隔离设计干净

- 攻击生成管线（bridge → timing → DDSP）与 victim 评估完全分离
- victim 通过 `evaluate_minimal_victim_baseline()` 接口调用
- GCE-GNN 通过 subprocess 隔离，不污染主进程；replay-based 评估已验证（2026-03-18 生成 budget 2-3 结果）
- GLoCIM 通过 loader manifest 检查，不导入未安装的依赖

### 3.5. 完整 budget curve + footprint diagnostics（新增）

- 2026-03-18 post-fix budget curve 已生成（official_torch_backed runtime, budgets 1-5）
- Footprint diagnostics 提供 changed_edge_ratio + edge_weight_delta per method per budget
- 这是 stealth-effectiveness tradeoff 的核心数据基础
- GCE-GNN extension 提供 budget 2-3 的 neural victim 可迁移性证据

### 4. 数据准备 + 交互 schema 统一

- MIND 和 Adressa 都输出统一 `list[dict]` 格式
- 必选字段 `user_id, item_id, timestamp, source, role` 明确定义
- Adressa boundary analysis 提供保守的 ID 对齐策略
- 无 pandas 依赖、dependency-free

### 5. 配置系统简洁

- 3 个 JSON 文件覆盖全部配置
- dataset-specific override（adressa_default 扩展 pipeline_default）
- 所有参数有文档交叉引用

---

## 三、当前设计缺点

### 1. `baseline_attack_wrapper.py` — 5,019行的上帝文件 🔴

**这是全项目最严重的架构问题。** 一个 wrapper 文件包含：
- 7种攻击方法的调度逻辑
- Adressa ID 对齐映射
- First-victim 构建与评估
- 多种锚点/填充选择策略
- 结果聚合与统计
- Production graph asset 路由

**风险：**
- 任何方法的改动都可能影响其他方法
- 单元测试无法隔离单个方法的行为
- 新增 baseline 需要在同一文件中添加大量分支
- 调试时需要阅读 5000+ 行来定位问题

### 2. HIA adapter 层名不副实 🟡

3 个 HIA adapter 文件总共 6 行代码，全部为空壳。但：
- CLAUDE.md 描述它们为 "extracted modules from HIA"
- 项目名义上从 HIA 提取了 bridge/timing 能力
- 实际上 bridge/timing 逻辑完全在 wrapper 中用启发式实现
- 这造成了"文档说一套、代码做另一套"的误导

**影响：** 论文如果声称"从 HIA 提取了 X 能力"，需要非常小心措辞。

### 3. Ours-low/high 在 budget 4-5 饱和（天花板效应）🟡

Budget curve 证据：
- Budget 1-3: Ours-low/high 正常分化（target_hr@10 分别 0.0327/0.0310, 0.0852/0.1117, 0.1117/0.1359）
- Budget 4-5: 完全相同（0.1150/0.1150, 0.1106/0.1106）
- 原因：两变体均达到 max target_rows=9 上限
- changed_edge_ratio 在所有 budget 恒定 0.0155

**影响：** 论文 budget curve 叙事仅在 budget 1-3 有 Ours 变体区分度。Budget 4-5 可以讲"即使增加预算，Ours 仍保持低扰动"。

### 4. bridge/timing/payload interface 层冗余 🟡

3 个 interface 文件（67 行）只是 import + forward，没有任何合约验证逻辑。与 `attack_contracts.py` 的严格验证形成鲜明对比。应该：
- 要么添加真实验证（如 `glocim_contracts.py`）
- 要么移除，减少认知负担

### 5. 测试覆盖偏 smoke 型 🟡

57 个测试文件主要验证：
- 可调用性（函数不报错）
- 输出结构（dict 有正确的 key）
- 极少量数值正确性断言

**缺失：**
- 边界条件测试（空输入、畸形数据）
- 跨组件集成测试
- 方法正确性回归测试（给定输入应产生特定输出）
- 参数敏感性测试

### 6. 废弃资产积累 🟡

`artifacts/` 中有：
- 11 个 deprecated 目录/文件（明确标记 MUST_NOT_CITE）
- 8 个 archival_only 资产
- 仅 5 个 headline_valid 资产

虽然有完善的分类系统，但废弃资产的物理存在仍然是混淆源。新的合作者可能不知道先看 `MASTER_ASSET_MANIFEST.json`。

---

## 四、关键耦合点分析

### 耦合矩阵

| 源 → 目标 | 耦合度 | 风险 | 说明 |
|-----------|--------|------|------|
| baseline_attack_wrapper → Adressa 数据集 | 🔴 很紧 | 高 | 硬编码 raw→processed ID 映射、Adressa 特定逻辑 |
| baseline_attack_wrapper → victim_baseline_wrapper | 🔴 很紧 | 高 | 同文件调度 7 方法 + victim 评估 |
| production_graph_builder → victim 资产格式 | 🟡 中等 | 中 | neighbor_dict, trimmed_neighbors 等 victim 特定格式 |
| first_victim_production_pipeline → minimal_attack_pipeline | 🟢 设计内 | 低 | 导入 8 个私有辅助函数（有意的代码复用） |
| DDSP wrapper → DDSP adapter | 🟢 松耦合 | 低 | getattr 探测 + 优雅降级 |
| GLoCIM loader → interfaces.attack_contracts | 🟢 松耦合 | 低 | 仅导入 VictimRuntimeBundle |

### 最易出问题的耦合点

1. **baseline_attack_wrapper.py 中的方法调度** — 改一个 method 的 anchor 选择逻辑可能无意影响其他 method 的公共路径
2. **Adressa ID 对齐** — raw item ID → processed item ID 映射散布在 baseline_attack_wrapper 和 data_prep/adressa_boundary 中
3. **DDSP-full-beam 的 edge_weight_delta** — budget=3 时 DDSP-full-beam 产生 108 edge weight delta（vs 其他方法 27），因为它生成了更多序列行

---

## 五、当前技术债

| 编号 | 技术债 | 严重度 | 影响 |
|------|--------|--------|------|
| TD-1 | baseline_attack_wrapper 5019行上帝文件 | 🔴 高 | 可维护性、可测试性 |
| TD-2 | HIA adapter 空壳但文档声称"提取" | 🟡 中 | 论文措辞合规性 |
| TD-3 | interface 透传 stub 无验证逻辑 | 🟢 低 | 架构一致性 |
| TD-4 | 测试只覆盖 smoke 不覆盖行为 | 🟡 中 | 回归风险 |
| TD-5 | ~~production_budget_curve 需要 post-fix 重跑~~ **已解决** | ✅ 已关闭 | budget curve 已生成（2026-03-18, budgets 1-5, official_torch_backed） |
| TD-6 | HIA_TO_MY_PROJECT_MAPPING.md / DDSP_TO_... 空内容 | 🟢 低 | 文档完整性 |
| TD-7 | GLoCIM 作为"second victim"但长期 blocked | 🟡 中 | 命名空间占用 |
| TD-8 | experiments/ 63 个脚本命名无统一前缀约定 | 🟢 低 | 导航效率 |
| TD-9 | 全部 headline 结果 std=0 — **确认为 deterministic-by-design** | 🔴 高 | seed 仅控制 target 选择，不影响攻击生成。需引入真正随机性（锚点子集采样、timing 噪声等）才能声称统计显著性 |
| TD-10 | diverse_support_v1 协议在 headline 中未启用 | 🟡 中 | 投资回报率 |
| TD-11 | Ours-low/high 在 budget 4-5 饱和（天花板效应） | 🟡 中 | max target_rows=9 上限导致两变体在高预算完全相同，budget curve 叙事受限于 1-3 |
| TD-12 | DDSP-full-beam 在 budget 4+ 变为负面攻击 | 🔴 高 | target_hr@10 变负值（b4:-0.0067, b5:-0.0544），changed_edge_ratio 0.51-0.81，实际是 destructive |

---

## 六、风险等级评估

### 论文可行性风险

| 风险 | 等级 | 说明 |
|------|------|------|
| Headline 结果 std=0 | 🔴 高 | **已确认为 deterministic-by-design。** seed 仅控制 target 选择，bridge/timing/alignment/DDSP-sequence 全部确定性。审稿人可能质疑统计显著性。需引入真正随机性来解决。 |
| ~~Budget curve 缺失~~ | ✅ 已解决 | Post-fix budget curve 已生成（budgets 1-5, official_torch_backed）。Ours 恒定 0.0155 扰动 vs Classic 线性增长 0.0233→0.0855。 |
| Classic-covis 全 budget 优于 Ours | 🟡→🔴 中高 | Budget curve 确认：Classic 在**所有**预算点 target_hr@10 都高于 Ours（b3: 0.1859 vs 0.1359）。GCE-GNN 同样：Classic delta=6.667 vs Ours=2.5。必须定位为 stealth-effectiveness tradeoff。 |
| Ours 在 budget 4-5 饱和 | 🟡 中 | Ours-low/high 在 budget 4-5 完全相同（天花板效应 target_rows=9）。论文 budget curve 对 Ours 变体区分仅在 1-3 有效。 |
| ~~GCE-GNN 无结果~~ | ✅ 已解决 | GCE-GNN main comparison 已生成（budget 2-3），aggregation fix 已应用。Classic 最强可迁移攻击（delta_target_hr@10=6.667），Ours/HIA/DDSP-lite 同为 2.5，DDSP-full 为 0.0。 |
| DDSP-full-beam 在高 budget 变 destructive | 🔴 高 | Budget 4-5: target_hr@10 变负值（-0.0067/-0.0544），changed_edge_ratio 暴涨（0.5118/0.8149）。GCE-GNN 上 delta=0.0（零迁移）。在所有 victim 上均为最弱。 |

### 工程可维护性风险

| 风险 | 等级 | 说明 |
|------|------|------|
| 上帝文件 baseline_attack_wrapper | 🔴 高 | 5019 行，添加新 baseline 难度大 |
| 废弃资产混淆 | 🟡 中 | deprecated 资产仍物理存在 |
| 管线变体过多 | 🟡 中 | 4 个 pipeline 文件，其中 production_attack_pipeline（GLoCIM 路径）与当前 headline 路径不同 |

---

## 七、模块职责边界总结

### 真正可复用的基础设施

| 模块 | 职责 | 可复用性 |
|------|------|---------|
| `interfaces/attack_contracts.py` | 预算+运行时合约 | ⭐⭐⭐⭐⭐ 跨项目可用 |
| `wrappers/bridge_wrapper.py` | 桥结构建模 | ⭐⭐⭐⭐ 跨 victim 可用 |
| `wrappers/timing_wrapper.py` | 时间预算分配 | ⭐⭐⭐⭐ 跨 victim 可用 |
| `wrappers/graph_builder_wrapper.py` | 图构建 | ⭐⭐⭐⭐ 跨数据集可用 |
| `wrappers/log_write_wrapper.py` | payload→交互转换 | ⭐⭐⭐⭐⭐ 纯 schema 映射 |
| `data_prep/prepare_*.py` | 数据摄入 | ⭐⭐⭐ 数据集特定但设计干净 |

### 只对特定 victim 有效的特例逻辑

| 模块 | 绑定的 victim | 说明 |
|------|-------------|------|
| `wrappers/victim_baseline_wrapper.py` | first-victim (co-visitation) | 2254行，紧耦合 co-visitation 推荐器逻辑 |
| `wrappers/production_graph_builder.py` | first-victim + GLoCIM | 输出 neighbor_dict 格式专为 victim 设计 |
| `adapters/glocim/wrappers/*` | GLoCIM | 7文件、2048行，全部绑定 GLoCIM |
| `wrappers/gce_gnn_victim_wrapper.py` | GCE-GNN | subprocess 调用 GCE-GNN 代码库 |

### 堆积出的特例逻辑（可能冗余）

| 模块 | 问题 |
|------|------|
| `baseline_attack_wrapper.py` | 5019行混合了方法调度、ID映射、victim评估、结果聚合 |
| `wrappers/scorer_backed_alignment_wrapper.py` | skeleton，未连接到真实 victim 信号 |
| `pipelines/production_attack_pipeline.py` | GLoCIM 专用管线，当前 blocked |
| `pipelines/iterative_attack_pipeline.py` | 多轮攻击，实验性，无 headline 结果 |

---

## 八、旧路径遗留 / 命名污染检查

| 遗留项 | 状态 | 建议 |
|--------|------|------|
| `production_attack_pipeline.py` 名称暗示"production"但实际是 GLoCIM 路径 | ⚠️ 混淆 | 重命名为 `glocim_production_pipeline.py` |
| "second victim" 术语被 GLoCIM 占据但 GLoCIM blocked | ⚠️ 占位 | 考虑释放术语或接受 GCE-GNN 永远不叫 "second victim" |
| `first_victim_main_budget_curve/` 物理存在但 MUST_NOT_CITE | ⚠️ 混淆 | 移至 `_deprecated/` 子目录 |
| `hia_notes/`, `ddsp_notes/` 存在但 mapping docs 为空 | ⚠️ 不完整 | 要么填充要么删除 |
