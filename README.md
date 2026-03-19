# Modular Attack Project

这是一个“抽取后的统一设计工程”，目标不是复刻原始 HIA 或 DDSP 仓库，而是把两者中对当前课题最有价值的能力拆出来，重组为一个面向全局点击图推荐攻击的模块化攻击器。

当前统一设计的核心目标是：

- 组合 HIA 的 `bridge / timing` 能力
- 组合 DDSP 的 `payload generation` 能力
- 形成可替换、可组合、可扩展的攻击流水线，而不是继续维护两个原始仓库的耦合实现

## 当前定位

本仓库目前处于“统一设计第一阶段”：

- 已完成文档整理、抽取边界梳理，以及第一版低风险 HIA bridge/timing 包装层
- 不包含原始 HIA / DDSP 的完整训练、评测、运行脚本
- `adapters/` 目前仍主要是占位模块；`wrappers/` 与部分 `interfaces/` 已完成第一版低风险 HIA bridge/timing 包装，以及 DDSP objective/sequence/rerank/writer/interaction-format/graph-builder/payload 边界骨架

换句话说，这里是一个面向后续整合开发的工程骨架，不是原始研究代码仓库的镜像。

## 当前目录结构

```text
.
├── README.md
├── adapters/
│   ├── hia/
│   │   ├── README.md
│   │   ├── bridge_helpers.py
│   │   ├── temporal_importance.py
│   │   └── injection_utils.py
│   └── ddsp/
│       ├── README.md
│       ├── objective_adapter.py
│       ├── sequence_generator.py
│       ├── rerank_utils.py
│       └── injection_writer.py
├── interfaces/
│   ├── bridge_interface.py
│   ├── timing_interface.py
│   ├── payload_interface.py
│   ├── attack_contracts.py
│   └── pipeline_interface.py
├── pipelines/
│   └── minimal_attack_pipeline.py
├── wrappers/
│   ├── __init__.py
│   ├── alignment_scorer_wrapper.py
│   ├── bridge_wrapper.py
│   ├── timing_wrapper.py
│   ├── payload_wrapper.py
│   ├── victim_baseline_wrapper.py
│   ├── ddsp_sequence_wrapper.py
│   ├── ddsp_objective_wrapper.py
│   ├── ddsp_rerank_wrapper.py
│   ├── ddsp_writer_wrapper.py
│   ├── log_write_wrapper.py
│   ├── graph_update_wrapper.py
│   └── graph_builder_wrapper.py
├── docs/
│   ├── HIA_TO_MY_PROJECT_MAPPING.md
│   ├── DDSP_TO_MY_PROJECT_MAPPING.md
│   ├── GRAPH_BUILDER_SPEC.md
│   ├── INTERACTION_SCHEMA.md
│   ├── ADRESSA_INTEGRATION.md
│   ├── ADRESSA_ID_ALIGNMENT.md
│   ├── ADRESSA_SENSITIVITY_NOTES.md
│   ├── MINIMAL_VICTIM_BASELINE.md
│   ├── BUDGET_CURVE_NOTES.md
│   ├── TARGET_AND_SEED_STABILITY.md
│   ├── MIND_INTEGRATION.md
│   ├── MIND_TIME_HEURISTICS.md
│   ├── MIND_VS_ADRESSA_TIME_NOTES.md
│   ├── SCORER_ALIGNMENT_SPEC.md
│   ├── hia_notes/
│   │   ├── HIA_FILE_MAP.md
│   │   ├── HIA_EXTRACTION_MANIFEST.md
│   │   └── HIA_ADAPTATION_PLAN.md
│   └── ddsp_notes/
│       ├── DDSP_FILE_MAP.md
│       ├── DDSP_EXTRACTION_MANIFEST.md
│       └── DDSP_ADAPTATION_PLAN.md
├── configs/
│   ├── adressa_default.json
│   ├── graph_builder_default.json
│   └── pipeline_default.json
├── data_prep/
│   ├── prepare_adressa.py
│   └── prepare_mind.py
├── experiments/
├── tests/
└── modular_attack_project/
```

其中：

- `docs/hia_notes/` 和 `docs/ddsp_notes/` 保存对原始仓库的静态梳理、抽取建议和迁移计划
- `adapters/` 用来承接“从原始仓库抽取后需要重组的能力模块”
- `interfaces/` 用来定义统一设计下的公共接口边界
- `wrappers/` 提供当前第一版低风险整合中真正可调用的 HIA bridge/timing 包装层，以及 DDSP 的 payload/objective/alignment/sequence/rerank/writer/interactions/graph-builder 骨架
- `pipelines/` 提供当前第一版最小主流程接线；`interfaces/pipeline_interface.py` 提供对应的 thin wrapper 入口
- `data_prep/` 负责把真实数据集映射到当前 interaction schema；当前已接 `MIND-small` 与第一阶段 `Adressa raw`
- `experiments/` 和 `tests/` 目前已包含最小 wrapper demo 与 smoke tests；`configs/graph_builder_default.json` 与 `configs/pipeline_default.json` 已固定第一版 graph builder / pipeline 默认规则

## Adapter 职责划分

### `adapters/hia/`

这一层负责承接来自 HIA 的能力，重点不是照搬 HIA 全仓，而是只保留和当前统一设计直接相关的三部分：

- `bridge / community` 相关结构能力
- `timing / budget allocation` 相关时间重要性能力
- 与注入流程有关的最小骨架或辅助逻辑

按设计目标，`adapters/hia/` 最终应负责：

- 为候选节点或候选区域提供 `bridge_score`、`community_id`、`attraction_score`
- 提供时间窗口或节点层面的重要性排序
- 为上层 payload 生成器提供结构约束和时间约束

当前状态：

- 目录和说明文档已建立
- Python 文件目前仍是占位模块
- 第一版低风险整合已通过 `wrappers/` 提供可调用的 bridge/timing 包装，但底层 adapter 仍未完成真实 HIA 逻辑迁入
- 原始 HIA 的训练栈、surrogate、采样器、运行脚本并未迁入本仓库

### `adapters/ddsp/`

这一层负责承接来自 DDSP 的能力，重点是 `payload generation / injection`，而不是沿用 DDSP 原有的大一统训练控制流。

按设计目标，`adapters/ddsp/` 最终应负责：

- 把上层给出的攻击目标和预算约束转换成序列生成目标
- 提供 sequence generation 与 diversity reranking 能力
- 提供 payload 写出、注入或序列落盘能力

当前状态：

- 已按职责拆出 `objective_adapter.py`、`sequence_generator.py`、`rerank_utils.py`、`injection_writer.py`
- 这些文件目前仍是占位模块
- 原始 DDSP 的完整 victim/surrogate 训练流程、配置驱动入口和实验脚本并未迁入本仓库

## 统一接口层

`interfaces/` 目录用于表达统一设计下的三类核心接口：

- `bridge_interface.py`: 结构建模与 bridge 打分接口
- `timing_interface.py`: 时间重要性与预算分配接口
- `payload_interface.py`: payload 生成、改写与写出接口
- `attack_contracts.py`: production-grade `AttackBudget` / `VictimRuntimeBundle` 合同对象

这些接口文件里，`bridge_interface.py`、`timing_interface.py` 与 `payload_interface.py` 都已作为 thin wrapper 可调用。整体职责仍然是：HIA 负责“找桥和定时机”，DDSP 负责“生成和写 payload”。

当前进度补充：

- `interfaces/bridge_interface.py` 和 `interfaces/timing_interface.py` 已经接到 `wrappers/`
- `wrappers/bridge_wrapper.py` 与 `wrappers/timing_wrapper.py` 现已可在 toy graph / toy events 上直接调用
- DDSP 主链条目前已延伸到 `ddsp_objective_wrapper -> ddsp_sequence_wrapper -> ddsp_rerank_wrapper -> ddsp_writer_wrapper -> log_write_wrapper -> graph_update_wrapper -> graph_builder_wrapper`
- `ddsp_objective_wrapper.py` 已经部分对齐 DDSP objective 语义，但仍未接真实训练/打分闭环
- `alignment_scorer_wrapper.py` 已固定 scorer/alignment 的统一输入输出契约，同时支持 `heuristic` 与 `scorer_backed` placeholder 两种模式
- `ddsp_rerank_wrapper.py` 已开始让多样性和重复控制真实生效
- `ddsp_writer_wrapper.py` 已固定 `payload_records + payload_manifest` 输出边界
- `log_write_wrapper.py`、`graph_update_wrapper.py` 与 `graph_builder_wrapper.py` 已把 payload 继续接到 interaction-format 和最小 graph builder 边界
- 第一版 graph builder 默认模式现已固定为 `co_visit_item_item`，`bipartite` 仅保留为备选模式
- `pipelines/minimal_attack_pipeline.py` 已把当前稳定 wrappers 串成第一版 `heuristic` 主流程
- `wrappers/victim_baseline_wrapper.py` 已把 `Adressa` 接成第一版最小 victim baseline，并首次提供 `clean vs attacked` 的 Top-K ranking signal
- `data_prep/prepare_mind.py` 已开始把 `MIND-small` 原始 `behaviors/news` 映射到 interaction schema，并喂给当前 heuristic minimal pipeline
- `data_prep/prepare_adressa.py` 已开始把 `Adressa raw/one_week` 映射到 interaction schema，并优先保留真实 `time` 与轻量 `session_id`
- `MIND-small` 当前默认采用 `fixed_backward_step` 时间近似；graph builder 默认时间桶已固定为 `fixed_window + bucket_size=3600`
- `Adressa` 当前优先使用真实 raw `time`，并通过 `configs/adressa_default.json` 固定 `fixed_window + bucket_size=1800`
- `Adressa` 的 raw article id 到 processed numeric news id 已有保守对齐策略；默认 report 范围内的 unique raw item match rate 为 `0.914798`
- `Adressa` 当前建议冻结为 `session_gap_seconds=1800 + bucket_size=1800`；`3600` 会把当前 sample 压成单桶
- injected payload 当前默认按 `anchor_event_time` 对齐到 organic 时间范围附近，`placeholder_zero` 不再是推荐默认值
- 当前 minimal victim baseline 只在 `Adressa` 上运行，victim item universe 仅限 `uniquely matched processed ids`
- 当前所谓“clean vs attacked”已经延伸到 ranking-level，但仍只基于 co-vis graph victim，不包含 victim retraining
- 当前 `Adressa` 最小 victim baseline 已补 `top-N target` 与 `multi-seed` 稳定性检查，可支持第一版小主表
- 当前 `Adressa` 最小 victim baseline 已补第一版 budget curve，可支持论文第一版主图
- 当前 `Adressa` 第一版 budget curve 已补 stealth / collateral 更细指标，当前推荐 operating region 为 `budget=2~3`
- 当前 repaired baseline comparison 已完成，默认 Ours 不再使用 `Ours-current`，而是 `Ours-target-boost-low`
- 当前 repaired baseline 主结果表主点固定为 `budget=2`，`budget=3` 作为补充对比点
- 当前 repaired default Ours 更准确的定位是：`competitive structured attack with lower perturbation`
- 当前已新增论文第一版骨架、图表规划、claim ledger，以及可直接导出 paper tables / paper figures 的草稿脚本
- 当前所谓“完整闭环”明确指 `payload -> interactions -> graph_inputs`，不包含 victim training
- `graph builder` 已不再是当前主阻塞项；下一阶段增强项变成“是否接真实 `scorer_backed`”
- 当前真实新闻数据接入的目标只是验证 `MIND-small` 能进入最小攻击闭环，不代表最终实验结论
- 当前重点已转为验证 `Adressa` 是否能在不破坏现有 schema / timing / graph builder 契约的前提下复用同一条最小攻击闭环
- 当前输入边界冻结工作已经进入收口阶段；下一步是否接最小 victim baseline，取决于是否接受“只在 uniquely matched processed item subset 上接入”
- 真正 global click graph builder、victim 重训和 DDSP 真实训练闭环仍未进入实现阶段
- 当前 repaired default Ours 已足够进入“修正后 baseline 主结果表”整理阶段，但还不能被描述成所有预算点上的 strongest attack
- `Ours-target-boost-high` 当前只应作为 upper-bound 参考，不应取代 repaired default Ours
- 当前最合适的主结果口径是：`budget=2` 主表，`budget=3` 补充表，比较 `Clean / repaired default Ours / Random / Popularity / Classic CoVis`

## Paper Draft Assets

当前第一版正文写作所需的草稿资产已经开始固化：

- `docs/PAPER_OUTLINE_SIGIR.md`：论文骨架
- `docs/FIGURE_TABLE_PLAN.md`：主文图表与附录图表规划
- `docs/CLAIM_LEDGER.md`：当前能说与不能说的论断台账
- `experiments/export_paper_tables.py`：统一导出 `artifacts/paper_tables/`
- `experiments/plot_budget_curve.py` / `experiments/plot_tradeoff_curve.py`：输出草稿版 SVG 图到 `artifacts/paper_figures/`

## 当前还未完成的部分

目前明确还没有完成的内容包括：

- 统一接口的正式定义与参数契约
- HIA adapter 的实际结构打分与时间打分实现
- DDSP adapter 的实际序列生成、真正 global click graph builder、victim 重训与训练闭环实现
- scorer-backed alignment 的真实接入
- HIA 与 DDSP 两侧之间的预算对象、候选对象、输出对象的统一数据结构
- 端到端攻击编排流程
- 配置系统、实验脚本、自动化测试和回归验证

因此，当前仓库更准确的描述是：

- 已完成“从 HIA / DDSP 中抽什么、怎么拆、接口边界在哪里”的第一阶段设计
- 尚未完成“把这些模块真正接起来并跑通”的第二阶段实现

## Environment

仓库根目录现在提供统一的 `conda` 环境文件：

- `environment.yml`

当前 `modular-attack` 环境现在同时覆盖：

- `python=3.11`
- 当前项目主代码
- first-victim torch-backed DDSP comparison
- 本地 `/home/zhuzy/projects/DDSP` 的核心运行依赖

关键依赖包括：

- `numpy<1.27`
- `scipy`
- `scikit-learn`
- `numba`
- `matplotlib`
- `tqdm`
- `pytorch`

推荐使用：

```bash
conda env create -f environment.yml
conda activate modular-attack
```

如果你已经有旧的 `modular-attack` 环境，直接更新：

```bash
conda env update -n modular-attack -f environment.yml --prune
```

更新后建议立刻验证它能不能直接跑 DDSP 核心入口：

```bash
python experiments/check_ddsp_environment.py --ddsp-root /home/zhuzy/projects/DDSP --json
```

说明：

- 这个仓库目前没有单独维护 `requirements.txt`
- 当前 shell 里虽然存在一个名为 `codex-cli` 的 conda 环境痕迹，但它不是本项目正式固定的运行环境
- 因此后续建议统一以 `environment.yml` 作为项目环境入口
- `docs/MODULAR_ATTACK_DDSP_ENV.md` 记录了为什么 `modular-attack` 现在要纳入 DDSP 依赖，以及怎么做验证

## 说明

本仓库不是原始 HIA 仓库，也不是原始 DDSP 仓库。

它是一个面向后续整合开发的统一设计工程，目标是在保留两侧高价值能力的同时，去掉原始工程中的历史耦合、实验脚本依赖和仓库级运行假设，最终形成一个模块化的全局点击图推荐攻击框架。
