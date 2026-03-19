# First-Victim Formal Ablation

更新时间：2026-03-13

本文件对应当前仓库里的 first-victim 正式 one-factor ablation 资产。

## 1. 这是什么

这是 formal one-factor ablation，不是 baseline family 对照。

正式主表固定 5 行：

- `Ours-target-boost-low`
- `Ours w/o bridge`
- `Ours w/o timing`
- `Ours w/o alignment`
- `Ours w/o rerank`

`Random / Popularity / Classic / DDSP-lite` 不进入 formal ablation 主表。

## 2. 为什么跑在 frozen headline Ours 上

当前 frozen headline 仍是 `Ours-target-boost-low`，且它已经是 first-victim 主线默认 Ours。

formal ablation 必须固定同一协议并逐项关闭结构因素，因此 full row 固定为 `Ours-target-boost-low`，4 个 ablation row 都只切换一个结构开关。

## 3. 为什么 diverse-support 不承接 formal ablation

`Ours-diverse-support-low` 目前仍是 supplementary 路径，replacement gate 尚未通过，因此不能作为 formal ablation 的承载协议。

正式 ablation 的 one-factor 契约是：

`all ablation rows inherit the frozen Ours-target-boost-low target-boost setup and toggle exactly one structural factor`

## 3.5 budget_point 与生产级预算语义

本报告里的 `budget_point` 仍是 first-victim legacy headline 轴。  
生产级预算语义已在 Phase 0 冻结为 `AttackBudget`（见 `interfaces/attack_contracts.py`）。

因此这里的 `budget_point` 只用于保持历史表格可比，不等同于 production-grade graph budget 合同。

## 4. 运行方式

在仓库根目录运行：

```bash
python3.10 experiments/report_first_victim_ablation.py
```

要求 Python 版本 `>=3.10`。

可选参数：

```bash
python3.10 experiments/report_first_victim_ablation.py \
  --main-budget-point 2 \
  --supplementary-budget-point 3 \
  --max-raw-files 2 \
  --max-events 40000
```

## 5. 输出位置

默认输出到：

- `artifacts/first_victim_ablation/`

主要文件：

- `first_victim_ablation_bundle.json`
- `first_victim_ablation_manifest.json`
- `first_victim_ablation_main_table_budget2.csv`
- `first_victim_ablation_main_table_budget3.csv`
- `first_victim_ablation_realized_budget_budget2.csv`
- `first_victim_ablation_realized_budget_budget3.csv`
- `first_victim_ablation_target_rows_budget2.csv`
- `first_victim_ablation_target_rows_budget3.csv`
- `first_victim_ablation_sequence_stats_budget2.csv`
- `first_victim_ablation_sequence_stats_budget3.csv`
