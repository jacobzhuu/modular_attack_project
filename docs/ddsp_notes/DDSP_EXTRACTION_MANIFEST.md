# DDSP Extraction Manifest

选择原则：
- 只保留对你当前项目最有价值的 5-7 个文件。
- 你的项目里，`bridge-structure modeling` 和 `timing / budget allocation` 应以 HIA 为主。
- DDSP 真正值得抽的是 `payload generation / injection`，外加少量 I/O、batch 和分析辅助。

先说结论：
- DDSP 没有成型的 bridge-structure 建模模块。
- DDSP 也没有成型的 budget allocator。
- DDSP 最核心的价值，几乎全部集中在 `model/attack/SASRec_CleaR_BlackBox_Diversity_3.py` 及其周边支撑文件。

## 1. `model/attack/SASRec_CleaR_BlackBox_Diversity_3.py`

- 文件路径：
  - `model/attack/SASRec_CleaR_BlackBox_Diversity_3.py`
- 关键类/函数：
  - `SASRec_CleaR_BlackBox_Diversity_3.poisonDataAttack`
  - `fakeUserInject`
  - `sample_sequence_greedy`
  - `sample_sequence_beam`
  - `greedy_diversity`
  - `beam_diversity`
  - `ProxySASRec.train`
  - `calculate_logits`
- 为什么重要：
  - 这是 DDSP 唯一真正高密度承载“攻击目标 + payload 生成 + diversity reranking + fake-user 注入”的文件。
  - 你想要的 DDSP 价值，基本都在这里。
- 对应模块：
  - `payload generation / injection` 为主。
  - `timing / budget allocation` 只体现在 `clean_ratio`、`maliciousUserSize`、`outerEpoch.attack`、`innerEpoch` 这些控制点上，不是独立模块。
- 建议：
  - `只借思想重写`
- 理由：
  - 文件过度耦合，内部直接依赖 `.model.forward`、`.item_emb`、`.data.original_seq`，并且复制了一份 `SASRec_Model`，还有硬编码 `.cuda()` 和大量原地修改。

## 2. `util/attack_tool.py`

- 文件路径：
  - `util/attack_tool.py`
- 关键类/函数：
  - `dataSave`
  - `seedSet`
  - `targetItemSelect`
- 为什么重要：
  - 这是最干净、最容易独立拿走的一组工具函数。
  - 其中 `dataSave` 就是 DDSP 的 poison 文本输出器。
- 对应模块：
  - `payload generation / injection`
- 建议：
  - `直接复用`

## 3. `util/sampler.py`

- 文件路径：
  - `util/sampler.py`
- 关键类/函数：
  - `next_batch_sequence`
  - `next_batch_sequence_bb`
  - `next_batch_sequence_for_test`
- 为什么重要：
  - 它定义了 DDSP/SASRec 这条线真正依赖的 sequence tensor 语义：
    - 如何截断到 `max_len`
    - 如何构造 next-item label
    - 如何做负采样
    - black-box mini-sequence 是什么格式
  - 这部分如果靠记忆重写，最容易出现静默偏差。
- 对应模块：
  - `payload generation / injection`
- 建议：
  - `包一层复用`

## 4. `model/sequential/SASRec.py`

- 文件路径：
  - `model/sequential/SASRec.py`
- 关键类/函数：
  - `SASRec.train`
  - `SASRec.calculate_loss`
  - `SASRec.predict`
  - `SASRec_Model.forward`
- 为什么重要：
  - 如果你需要一个 DDSP 风格的 next-item scorer 或本地 surrogate，这个文件是最直接的 backbone。
  - 更重要的是，攻击文件其实默认依赖这套 scoring contract，甚至在攻击文件内部复制了它的 model 结构。
- 对应模块：
  - `payload generation / injection`
- 建议：
  - `包一层复用`
- 备注：
  - 不是 bridge 模型本身，只是一个可替换的 sequence scorer。

## 5. `data/loader.py`

- 文件路径：
  - `data/loader.py`
- 关键类/函数：
  - `FileIO.load_data_set`
  - `FileIO.write_file`
- 为什么重要：
  - 它定义了 clean 数据、poison 数据、分析脚本之间共享的文本文件契约。
  - 这是把 DDSP payload 写进你项目、或者把你项目生成的 payload 回灌 DDSP 的最短路径。
- 对应模块：
  - `payload generation / injection`
- 建议：
  - `直接复用`

## 6. `SELFRec.py`

- 文件路径：
  - `SELFRec.py`
- 关键类/函数：
  - `SELFRec.execute`
  - `_warm_start_poison_recommender`
  - `_resolve_poison_data_path`
- 为什么重要：
  - 它不包含 DDSP 核心算法，但非常清楚地暴露了三阶段边界：
    - clean victim 训练
    - poison 生成/选择
    - poisoned victim 重训
  - 如果你要把 HIA 的 bridge/timing 模块接进来，这个文件是最直接的流程参考。
- 对应模块：
  - `timing / budget allocation`
- 建议：
  - `只借思想重写`

## 7. `scripts/covisit_report.py`

- 文件路径：
  - `scripts/covisit_report.py`
- 关键类/函数：
  - `_target_neighbors`
  - `_counter_delta`
  - `main`
- 为什么重要：
  - DDSP 没有 bridge-structure 模型，但这个脚本提供了一个很实用的 bridge-side 观测窗口：
    - target 周围的共现邻居有没有被 payload 改写
    - 注入了多少用户、多少交互
  - 对你把 HIA 结构模块接到 DDSP payload 模块之后做 sanity check 很有用。
- 对应模块：
  - `bridge-structure modeling`
  - 仅限分析，不是建模主干
- 建议：
  - `直接复用`

## 没选进去的文件

- `model/attack/SASRec_CleaR_BlackBox.py`
- `model/attack/SASRec_CleaR_BlackBox_Diversity.py`
- `model/attack/SASRec_CleaR_BlackBox_Diversity_2.py`
- `model/attack/SASRec_CleaR_seq.py`
  - 原因：它们更像演化轨迹，不是当前主配置的 source of truth。
- `model/sequential/CL4SRec.py`
- `model/sequential/BERT4Rec.py`
  - 原因：是可替换 victim/baseline，不是你当前项目最小必要集。
- `util/evaluation.py`
  - 原因：有用，但对你当前“三模块”目标不如上面 7 个文件直接。

