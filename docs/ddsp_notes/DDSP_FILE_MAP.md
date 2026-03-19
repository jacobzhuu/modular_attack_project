# DDSP File Map

扫描口径：
- 覆盖当前仓库整棵树，而不是只看源码目录。
- 仓库一共有 2881 个文件，但真正的源码只有 38 个 `.py` 文件。
- 大多数文件是实验产物：`log/`、`runs/`、`dataset/poison/`、`*.pt`、`*.log`。
- 同一个文件可能同时出现在多个功能分组里，因为 DDSP 把很多逻辑揉在同一个文件里，尤其是 `model/attack/SASRec_CleaR_BlackBox_Diversity_3.py`。

两个先验结论：
- 这个仓库没有“显式 bridge-structure modeling”模块；最接近的是 diversity reranking 和 `scripts/covisit_report.py` 的结构分析。
- 这个仓库没有“显式 timing / budget allocation”模块；只有 `SELFRec.py` 与 `conf/*.conf` 里的阶段调度和预算超参。

## a) data loading / sequence preprocessing

- `data/loader.py`
  - 文本序列读取入口。支持 `user:item1 item2 ...` 和空白分隔格式。
- `data/data.py`
  - 用户/物品 ID 规范化、`item2id/id2item` 建表、交互统计。
- `data/sequence.py`
  - 顺序推荐专用视图，构造 `original_seq`。
- `util/sampler.py`
  - 训练/测试 batch 构造，包含截断到 `max_len`、next-item label 对齐、负采样、black-box mini-sequence batch。
- `data/augmentor.py`
  - CL4SRec 用的 crop / reorder / mask 增强。
- `dataset/amazon-beauty/train.txt`
- `dataset/amazon-beauty/test.txt`
- `dataset/amazon-Sports_and_Outdoors/train.txt`
- `dataset/amazon-Sports_and_Outdoors/test.txt`
- `dataset/amazon-Toys_and_Games/train.txt`
- `dataset/amazon-Toys_and_Games/test.txt`
  - 当前主流程实际读取的 clean sequence 数据。
- `dataset/amazon-beauty/split.py`
- `dataset/amazon-Sports_and_Outdoors/split.py`
- `dataset/amazon-Toys_and_Games/split.py`
  - 辅助切分脚本，属于旧式/一次性预处理。

## b) surrogate / victim training

- `SELFRec.py`
  - 三阶段总控：clean victim 训练、poison 生成、poisoned victim 重训。
- `base/recommender.py`
  - 推荐器基类，负责通用配置、日志、执行约定。
- `base/seq_recommender.py`
  - 顺序推荐公共框架：测试、评测、best-epoch 选择。
- `model/sequential/SASRec.py`
  - 当前主流程默认 victim/surrogate backbone。
- `model/sequential/CL4SRec.py`
  - 另一条 victim 路径，加入对比学习增强。
- `model/sequential/BERT4Rec.py`
  - 额外 baseline，非当前 DDSP 主线。
- `conf/ddsp_beauty.conf`
- `conf/ddsp_sports.conf`
- `conf/ddsp_toys.conf`
  - 训练阶段和预算超参的配置入口。
- `util/structure.py`
  - Transformer block 里的 point-wise FFN。
- `util/loss_torch.py`
  - `l2_reg_loss` 和通用对比学习损失。

## c) attack objective / dual-promotion loss

- `model/attack/SASRec_CleaR_BlackBox_Diversity_3.py`
  - 当前仓库真正的 DDSP 攻击主实现。
  - DDSP 特有目标没有被拆成独立模块，而是内联在 `ProxySASRec.train(mode="attack")`。
  - 这里把 MSE 对齐、CL 拉近、rec loss、L2 正则揉在一起。
- `model/attack/SASRec_CleaR_BlackBox_Diversity.py`
- `model/attack/SASRec_CleaR_BlackBox_Diversity_2.py`
- `model/attack/SASRec_CleaR_BlackBox.py`
- `model/attack/SASRec_CleaR_seq.py`
  - 旧版本/变体攻击目标，用来追溯演化可以看，但不是当前配置的 source of truth。
- `util/loss_torch.py`
  - 只提供底层损失积木，不承载 DDSP 专属 dual-promotion 逻辑。

## d) sequence generation / autoregressive generation

- `model/attack/SASRec_CleaR_BlackBox_Diversity_3.py`
  - `sample_sequence_greedy`
  - `sample_sequence_beam`
  - `predict_CleaR`
  - DDSP 真正的 payload 序列自回归生成逻辑在这里。
- `model/attack/SASRec_CleaR_BlackBox_Diversity.py`
- `model/attack/SASRec_CleaR_BlackBox_Diversity_2.py`
- `model/attack/SASRec_CleaR_BlackBox.py`
- `model/attack/SASRec_CleaR_seq.py`
  - 旧版本也都把生成逻辑直接塞在攻击文件里。
- `model/sequential/SASRec.py`
  - `SASRec_Model.forward` 提供 next-item 打分 backbone。
- `model/attack/SASRec_CleaR_BlackBox_Diversity_3.py` 里的 `SASRec_Model`
  - 在攻击文件内部又复制了一份 backbone。

## e) diversity-aware reranking / sequence post-processing

- `model/attack/SASRec_CleaR_BlackBox_Diversity_3.py`
  - `greedy_diversity`
  - `beam_diversity`
  - `diversity_score`
  - 评分公式是 `(1 - lambda_diversity) * relevance + lambda_diversity * diversity`。
- `model/attack/SASRec_CleaR_BlackBox_Diversity.py`
- `model/attack/SASRec_CleaR_BlackBox_Diversity_2.py`
- `model/attack/SASRec_CleaR_BlackBox.py`
  - 这些都是同一条思路的旧写法。
- 设计说明：
  - 这个仓库没有独立的 reranker/post-processor 模块。
  - diversity-aware reranking 被直接和自回归生成耦合在同一个攻击文件里。

## f) injection / poisoned data writing

- `model/attack/SASRec_CleaR_BlackBox_Diversity_3.py`
  - `fakeUserInject`
  - `poisonDataAttack`
  - 在内存里直接修改 `bb_recommender.data.original_seq`，并维护 best poison snapshot。
- `util/attack_tool.py`
  - `dataSave`: 把投毒序列写成 `user:item1 item2 ...` 文本。
  - `targetItemSelect`: 目标物品选择辅助。
  - `seedSet`: 随机种子固定。
- `SELFRec.py`
  - `poison.set` 复用已有 poison 文件。
  - `_resolve_poison_data_path` 自动选取最近的 poison 文本。
  - stage 3 加载 poison 后重训 victim。
- `dataset/poison/**/best.txt`
- `dataset/poison/**/epoch*.txt`
  - 已生成的 poison payload 快照。
- `dataset/amazon-beauty/Beauty_origin_poisonEpoch70_0.01.txt`
- `dataset/amazon-beauty/Beauty_BPR_poisonEpoch70_0.01.txt`
  - 仓库内遗留的 poison 数据文件。

## g) evaluation / metrics / reporting

- `util/evaluation.py`
  - Recall / NDCG / Attack Recall / Attack NDCG。
- `base/seq_recommender.py`
  - `test`、`evaluate`、`fast_evaluation` 和 best-epoch 选择逻辑。
- `scripts/summarize_paper_repro.py`
  - 批量日志解析，导出 `per_run_metrics.csv` 与 `mean_std_metrics.csv`。
- `scripts/export_ddsp_paper_tables.py`
  - 把运行结果整理成与论文 Table 2 对齐的比较表。
- `scripts/covisit_report.py`
  - 比较 clean vs poison 的 target 周围共现结构和注入开销。
- `scripts/run_paper_repro.sh`
- `scripts/run_ddsp_beam_repro.sh`
- `scripts/paper_repro_run.sh`
- `scripts/run_min_ddsp_matrix.sh`
  - 批量实验与结果生产脚本。
- `results/*.csv`
- `results/*.md`
- `results/*.xlsx`
  - 已导出的汇总表。
- `runs/*/results/*.csv`
- `runs/*/results/*.txt`
- `runs/*/results/run_manifest*.csv`
  - 每次批量复现实验的结果与 manifest。

## h) low-value boilerplate

- `base/graph_recommender.py`
- `data/ui_graph.py`
- `base/torch_interface.py`
- `base/tf_interface.py`
- `base/ssl_interface.py`
- `util/loss_tf.py`
  - 图推荐 / TensorFlow / 空壳接口；不在当前 DDSP 主流程里。
- `model/sequential/SASRec_GTA.py`
  - 旧的 GTA 攻击基线，和当前 DDSP 主实现割裂，完成度也不高。
- `base/__init__.py`
- `data/__init__.py`
- `__pycache__/**`
- `*.pyc`
  - 框架胶水和缓存。
- `.git/**`
- `.idea/**`
- `.DS_Store`
  - 仓库/IDE 噪音。
- `log/**/*.log`
- `log/model/**/*.pt`
- `log/recommender_cache/**/*.pt`
- `runs/**/cache/**/*.pt`
- `runs/**/logs/*.log`
- `runs/**/stdout/*.log`
  - 大量实验产物，不适合作为代码抽取源。
- `dataset/amazon-Sports_and_Outdoors/Sports_and_Outdoors.txt`
- `dataset/amazon-Toys_and_Games/Toys_and_Games.txt`
- `dataset/amazon-Toys_and_Games/Toys_and_Games2.txt`
  - 主流程之外的原始/中间文本。
- `README.md`
- `DDSP_paper.pdf`
- `logs_beauty_single.log`
  - 参考材料或一次性文件，不是高价值实现资产。

