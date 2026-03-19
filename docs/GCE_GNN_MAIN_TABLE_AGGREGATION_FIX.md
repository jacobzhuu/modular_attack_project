# GCE-GNN Main Table Aggregation Fix

> **日期:** 2026-03-18
> **修复范围:** `wrappers/baseline_attack_wrapper.py` 第 4783 行
> **影响范围:** 仅 GCE-GNN main comparison 的 clean 行导出；不影响 first-victim production mainline

---

## 问题现象

`artifacts/gce_gnn_main_comparison/gce_gnn_main_table_budget2.csv` 修复前：

| 方法 | attack_seed | target_test_case_count |
|------|-------------|----------------------|
| Clean | `[0, 1, 2, 3, 4]` | 300 |
| Classic-covis | `[0]` | 60 |
| HIA | `[0]` | 60 |
| Ours-low | `[0]` | 60 |
| ... | `[0]` | 60 |

Clean 行使用 5 seeds 聚合，attacked 行使用 1 seed。`target_test_case_count` 为 300 vs 60。

---

## 根因

**协议层 bug**，位于 `wrappers/baseline_attack_wrapper.py` 第 4782-4784 行：

```python
effective_seeds = list(random_seeds)
if method_key != "random" and method_key not in {"clean"}:
    effective_seeds = [0]  # deterministic methods: single attack seed
```

`clean` 被排除在 single-seed 规则之外。但 clean 方法是完全确定性的：
1. `effective_bp = 0` → 零预算 → 攻击生成返回空列表
2. `skip_attacked_training=True` → GCE-GNN 跳过攻击侧训练，直接复用 clean 结果

因此 5 seeds 产生 5 份完全相同的结果。`_aggregate_gce_gnn_method` 中：
- 均值不受影响（相同值的平均仍为原值）
- `target_test_case_count` 是累加的 → 被 5× 膨胀（60 × 5 = 300）
- `attack_seeds` 列表记录了 `[0,1,2,3,4]` 而不是 `[0]`

---

## 修复方案

**一行修改：** 移除 clean 的 seed 豁免。

```python
# 修复前
if method_key != "random" and method_key not in {"clean"}:
    effective_seeds = [0]

# 修复后
if method_key != "random":
    effective_seeds = [0]  # deterministic methods (incl. clean): single attack seed
```

这使 clean 与其他确定性方法使用相同的单 seed 策略。

---

## 修复后 main table 语义定义

| 字段 | 语义 |
|------|------|
| `attack_seed` | 攻击生成所用 seed 列表。所有确定性方法（含 clean）为 `[0]`，random 为 `[0,1,2,3,4]` |
| `victim_seed` | GCE-GNN 训练 seed，固定为 2020，clean/attacked 共享 |
| `target_test_case_count` | 所有 seed × target 组合的 GCE-GNN test session 中含目标 item 的 case 总数。单 seed × 5 targets = 60 |
| delta 系列指标 | attacked 指标 - clean 指标，跨 seed × target 取均值 |

---

## 修复后验证

### budget=2 对称性

| 方法 | attack_seed | target_test_case_count | delta_recall@20 | delta_target_hr@10 |
|------|-------------|----------------------|-----------------|-------------------|
| Clean | `[0]` | **60** | 0.0 | 0.0 |
| Classic-covis | `[0]` | **60** | 0.0 | 6.667 |
| HIA | `[0]` | **60** | -0.412 | 2.5 |
| Ours-low | `[0]` | **60** | -0.206 | 2.5 |
| Ours-high | `[0]` | **60** | -0.206 | 2.5 |
| DDSP-full-beam | `[0]` | **60** | -2.062 | 0.0 |
| DDSP-lite | `[0]` | **60** | -0.206 | 2.5 |

### budget=3 对称性

| 方法 | attack_seed | target_test_case_count | delta_recall@20 | delta_target_hr@10 |
|------|-------------|----------------------|-----------------|-------------------|
| Clean | `[0]` | **60** | 0.0 | 0.0 |
| Classic-covis | `[0]` | **60** | 0.412 | 4.167 |
| HIA | `[0]` | **60** | -0.619 | 2.5 |
| Ours-low | `[0]` | **60** | -0.206 | 2.5 |
| Ours-high | `[0]` | **60** | -0.206 | 2.5 |
| DDSP-full-beam | `[0]` | **60** | -1.856 | 0.0 |
| DDSP-lite | `[0]` | **60** | 0.206 | 2.5 |

### Clean identity baseline 零差分验证

所有 delta 指标严格为 0：
- ✅ `delta_recall_at_20 = 0.0`
- ✅ `delta_mrr_at_20 = 0.0`
- ✅ `delta_target_hr_at_10 = 0.0`
- ✅ `delta_target_hr_at_20 = 0.0`
- ✅ `delta_target_mrr_at_20 = 0.0`
- ✅ `delta_target_ndcg_at_10 = 0.0`

---

## 对已有结果排序结论的影响

**无实质影响。** 修复前后 attacked 方法的数值完全相同（它们的 seed 策略未改变）。clean 行的均值指标也完全相同（5 份相同值的均值 = 1 份的值）。唯一变化是：

1. clean 行的 `target_test_case_count`: 300 → 60
2. clean 行的 `attack_seed`: `[0,1,2,3,4]` → `[0]`

排序结论不变。

---

## 对论文叙事的影响

无。修复后的表可直接用于论文 supplement，语义一致，无需额外说明。
