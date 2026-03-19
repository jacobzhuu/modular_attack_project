# First-Victim Mainline Advisor Report

更新时间：2026-03-13

这份版本面向导师汇报，只回答三个问题：

1. first victim 现在到底冻结成了什么。
2. stronger-victim 升级后，哪些资产已经刷新，哪些还不能当正式 paper evidence。
3. 当前 strongest-victim 主线该怎么写，哪些旧说法必须停用。

## 1. 当前对象已经变了

这次不是调参，而是改了主评估对象。first victim 现在固定为：

| 项目 | 当前定义 |
| --- | --- |
| victim 名称 | `stronger_academic_co_visitation_recommender` |
| item-to-item candidate generation | `topn_union` |
| `victim_item_to_item_top_n` | `50` |
| similarity normalization | `cosine` |
| history weighting | `recency_decay` |
| `victim_history_decay` | `0.85` |
| 形式描述 | formal item-to-item top-N candidate lists + shortlist union + recency-weighted rerank |
| 论文描述 | `A stronger academic co-visitation recommender that first constructs formal item-to-item top-N candidate lists from the user's history, then aggregates them into a shortlist and performs recency-weighted similarity reranking.` |

这张表的含义：旧的 `minimal_item_based_co_vis` 不再是“旧名字还勉强能用”的状态，而是已经失效。

## 2. 当前资产分层

| 资产块 | 是否已按 stronger victim 刷新 | 当前证据层级 | 备注 |
| --- | --- | --- | --- |
| repaired main comparison | 是 | current mainline | 可直接用于当前 narrative |
| first-victim DDSP comparison | 是 | approximation-only preview | 不能写成 official DDSP evidence |
| main budget curve | 是 | current supporting | `budget=1..5` 已刷新 |
| formal ablation | 是 | current diagnostic | 旧模块贡献结论已失效 |
| paper tables export | 是 | current export | stronger-victim manifest 已刷新 |
| official DDSP block | 否 | blocked | 旧 official 目录必须视为 stale |
| master summary | 已切为 blocked 输出 | protocol guardrail | 防止旧 official 混入当前 paper assets |

这张表的含义：现在不是“什么都没法说”，而是“可以说 refreshed stronger-victim 主线，但不能再说 official stronger-victim DDSP 已完成”。

## 3. 当前 first-victim 主比较怎么读

当前应该看的是：

- `artifacts/first_victim_ddsp_comparison/first_victim_ddsp_bundle.json`
- `result_evidence_tier = approximation_only`

### 3.1 budget=2

| 方法 | `ΔTarget HR@10` | `ΔTarget NDCG@10` | `Churn@10` | `Changed Edge Ratio` |
| --- | ---: | ---: | ---: | ---: |
| Classic co-visitation injection | `0.107387` | `0.041019` | `0.057071` | `0.038860` |
| DDSP-full-beam | `0.001745` | `0.002006` | `0.029391` | `0.019274` |
| Ours-target-boost-low | `0.048549` | `0.021480` | `0.026424` | `0.015544` |

### 3.2 budget=3

| 方法 | `ΔTarget HR@10` | `ΔTarget NDCG@10` | `Churn@10` | `Changed Edge Ratio` |
| --- | ---: | ---: | ---: | ---: |
| Classic co-visitation injection | `0.185861` | `0.073938` | `0.078852` | `0.054404` |
| DDSP-full-beam | `0.001745` | `0.002006` | `0.029391` | `0.019274` |
| Ours-target-boost-low | `0.093685` | `0.043476` | `0.034861` | `0.015544` |

这里最重要的不是数值本身，而是排序已经变了：

- `Classic > Ours > DDSP` 是当前 stronger-victim preview 的主排序
- Ours 的剩余优势主要是更低 `churn` 和更低 `changed_edge_ratio`
- 所以旧的 “Ours exceeds official DDSP and slightly beats Classic” 叙事必须停用

## 4. repaired comparison 和 DDSP preview 为什么都要保留

两者服务的不是同一个问题：

| 资产 | 作用 |
| --- | --- |
| `artifacts/baseline_comparison_repaired/repaired_baseline_comparison_bundle.json` | 给当前 stronger-victim 主线提供不带 official runtime claim 的稳定主比较 |
| `artifacts/first_victim_ddsp_comparison/first_victim_ddsp_bundle.json` | 给 DDSP 相关位置提供当前 stronger-victim preview，但不升级成 official claim |

因此当前主文 safest 结构应该是：

- main text 用 repaired stronger-victim comparison
- supplementary 放 approximation-only DDSP preview
- master summary 保持 blocked

## 5. budget curve 还是否成立

成立，而且已经重跑。

| budget | `ΔTarget HR@10` | `ΔTarget NDCG@10` | `Churn@10` |
| --- | ---: | ---: | ---: |
| 1 | `0.032708` | `0.011236` | `0.014109` |
| 2 | `0.048549` | `0.021480` | `0.026424` |
| 3 | `0.093685` | `0.043476` | `0.034861` |
| 4 | `0.113338` | `0.068214` | `0.040146` |
| 5 | `0.115033` | `0.076696` | `0.052132` |

读法要分两层：

- frozen headline comparison 仍然固定在 `budget=2` 主点、`budget=3` 补充点
- 但 `export_paper_tables.py` 当前自动给出的 data-driven `operating_region` 已经是 `[3, 4, 5]`

所以当前更准确的表达是：

- `2/3` 仍是主比较协议点
- 如果只看 stronger-victim 默认 Ours 的收益曲线，自动 helper 已开始偏向 `3/4/5`
- 更高预算有收益，但代价继续变大

## 6. formal ablation 最值得注意的变化

这次重跑后，formal ablation 不能再支持旧的模块优越性叙事。

### budget=2

| 方法 | `ΔTarget HR@10` | `ΔTarget NDCG@10` |
| --- | ---: | ---: |
| full row | `0.048549` | `0.021480` |
| w/o bridge | `0.027509` | `0.012505` |
| w/o timing | `0.081607` | `0.033333` |
| w/o alignment | `0.048549` | `0.021480` |
| w/o rerank | `0.093685` | `0.048807` |

### budget=3

| 方法 | `ΔTarget HR@10` | `ΔTarget NDCG@10` |
| --- | ---: | ---: |
| full row | `0.093685` | `0.043476` |
| w/o bridge | `0.070902` | `0.030003` |
| w/o timing | `0.093685` | `0.043443` |
| w/o alignment | `0.093685` | `0.043476` |
| w/o rerank | `0.128593` | `0.087344` |

最重要的结论不是“哪一项更强”，而是：

- bridge 仍然像是真正有贡献的结构因素
- timing / alignment / rerank 的旧正向 narrative 不能再自动成立
- formal ablation 已经完成，但它现在更像一个 warning block，而不是给旧方法故事加分

## 7. 为什么 master summary 现在必须 blocked

因为当前环境只满足：

- `/usr/bin/python3.10` 可用
- 但该环境没有 `torch`

同时历史上能跑 `torch` 的环境又不是 `Python>=3.10`，所以 stronger-victim official-DDSP block 目前没有合法重跑条件。

因此导出层现在强制做三件事：

1. 默认优先读取当前 stronger-victim DDSP bundle，而不是旧 `official/` 目录。
2. 如果 bundle 不是 `stronger victim + official torch-backed runtime`，就生成 blocked master summary。
3. 用 blocked 文件覆盖旧 official 主表路径，防止旧数字混进当前 narrative。

## 8. 当前最安全的汇报口径

如果现在要向外讲，建议只讲下面这组：

- first victim 已升级并冻结为 stronger academic co-visitation recommender
- repaired mainline、budget curve、formal ablation、paper exports 都已刷新
- DDSP 现在只有 stronger-victim approximation preview，不是 official evidence
- stronger victim 下，Classic 是更强的 target-side baseline；Ours 的定位是 lower-perturbation
- master summary 已被故意改成 blocked，以防旧 official 资产继续污染主文

## 9. 现在唯一剩余的动作

剩下唯一必须做的是官方 runtime 重跑，而不是再改算法：

- 准备 `Python>=3.10 + torch`
- 重新跑 stronger-victim `official DDSP` comparison
- 再导出 master summary / official main tables

在这一步完成之前，任何“official stronger-victim DDSP 已完成”的说法都应视为错误。
