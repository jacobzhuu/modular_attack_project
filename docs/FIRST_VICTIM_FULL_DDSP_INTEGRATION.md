# First-Victim Full DDSP Integration

这份说明只服务当前项目里的 `first victim` DDSP comparison block。

关于 official torch-backed runtime gate、approximation/smoke 边界和 paper-ready 资产出口，见：

- `docs/FIRST_VICTIM_DDSP_RUNTIME_BOUNDARY.md`

运行时边界、official/approximation 标签和 preflight 命令见：

- `docs/FIRST_VICTIM_DDSP_RUNTIME_BOUNDARY.md`

## 当前项目里 full DDSP 的正式定义

当前仓库把 `full DDSP` 固定为两条方法：

- `DDSP-full-beam`
- `DDSP-full-greedy`

它们都必须同时包含这五层：

- surrogate-based attack path
- dual-promotion objective
- contrastive regularization
- diversity-aware sequence generation / reranking
- DDSP writer-style payload packaging

其中默认正式 DDSP baseline 是 `DDSP-full-beam`。

## 它和 DDSP-lite 的区别

`DDSP-lite` 只保留：

- wrapper-level objective slot
- wrapper-level sequence generation slot
- wrapper-level rerank slot
- popularity anchor + simple filler

`DDSP-lite` 不包含：

- public-interaction surrogate scorer
- extracted dual-promotion loss
- extracted contrastive pull loss
- real greedy / beam variant split
- DDSP-style candidate diversity ranking during generation

`DDSP-full-*` 则显式接通：

- public-interaction surrogate scorer
- DDSP dual-promotion objective extraction
- DDSP contrastive regularization extraction
- DDSP greedy / beam generation
- DDSP diversity-aware candidate reranking

## 忠实参考 `/home/zhuzy/projects/DDSP/` 的部分

直接映射的源码入口：

- `model/attack/SASRec_CleaR_BlackBox_Diversity_3.py`
  - `ProxySASRec.calculate_logits`
  - attack-mode objective branch
  - `sample_sequence_greedy`
  - `sample_sequence_beam`
  - `greedy_diversity`
  - `beam_diversity`
  - `diversity_score`
- `util/attack_tool.py`
  - `dataSave`
- `/home/zhuzy/projects/DDSP/attack_modules/ddsp_adapters/*`
  - objective / sequence / rerank / writer 抽取层

当前仓库里的对应落点：

- `adapters/ddsp/objective_adapter.py`
- `adapters/ddsp/sequence_generator.py`
- `adapters/ddsp/rerank_utils.py`
- `adapters/ddsp/injection_writer.py`
- `wrappers/baseline_attack_wrapper.py`

## faithful implementation vs approximation

Faithful implementation:

- dual-promotion 的 MSE alignment 目标
- contrastive pull / InfoNCE 目标
- greedy / beam 序列生成分支
- `(1 - lambda_diversity) * relevance + lambda_diversity * diversity` 的 diversity scoring
- DDSP-style fake-user sequence packaging

Approximation in the current framework:

- surrogate 不是原始 DDSP 里完整重训的 SASRec/CL4SRec proxy loop，而是 first-victim frozen protocol 下的 public-interaction surrogate
- payload 写回走的是当前项目的 interaction -> graph -> shared evaluator 路线，不是 DDSP 原始 poisoned sequence retraining stage
- 预算轴保持当前项目的 `budget_point` 协议；当 `max_sequence_length<=0` 时，自动映射为 `3 * budget_point`

## 当前 first-victim 公平性

DDSP comparison block 强制与 first-victim protocol 共用：

- same victim
- same data source
- same target set
- same clean baseline
- same seed list
- same budget axis
- same evaluator
- same target / overall / stealth / collateral metrics
- same realized budget summary rule

另外显式导出：

- planned vs realized budget
- target_rows / num_target_records
- DDSP-specific sequence stats
- deviation notes

## 手动命令

跑测试：

```bash
python -m unittest tests.test_ddsp_objective_wrapper tests.test_ddsp_sequence_wrapper tests.test_first_victim_ddsp_comparison
```

跑 first-victim DDSP comparison report：

```bash
python experiments/report_first_victim_ddsp_comparison.py
```

查看输出：

```bash
ls artifacts/first_victim_ddsp_comparison
python -m json.tool artifacts/first_victim_ddsp_comparison/first_victim_ddsp_manifest.json
```
