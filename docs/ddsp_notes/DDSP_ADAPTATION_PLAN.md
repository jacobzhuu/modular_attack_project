# DDSP Adaptation Plan

核心判断：
- 你的项目里，`bridge-structure modeling` 和 `timing / budget allocation` 应由 HIA 负责。
- DDSP 最适合留下来的，只是 `payload generation / injection`。
- 所以迁移策略不应该是“搬整个 DDSP”，而应该是“保留 payload 生成器，其他部分全部 adapter 化或重写”。

## 1. 先抽哪些文件

推荐顺序：

1. `data/loader.py` + `util/attack_tool.py`
   - 先固定 clean/poison 文件格式和写盘行为。
   - 这是最小、最稳、耦合最低的一层。

2. `util/sampler.py`
   - 再固定 sequence batch 语义。
   - 这样你后面无论接 HIA scorer 还是 DDSP 的 SASRec scorer，都不会因为 batch 定义漂移而出错。

3. `model/sequential/SASRec.py`
   - 只把它当成一个可替换的 next-item scorer。
   - 不要把整套 DDSP 训练框架一起搬进来。

4. 从 `model/attack/SASRec_CleaR_BlackBox_Diversity_3.py` 中拆出 payload 生成核心
   - 先保留：
     - `sample_sequence_greedy`
     - `sample_sequence_beam`
     - `greedy_diversity`
     - `beam_diversity`
     - `diversity_score`
   - 不要整体照搬整个文件。

5. `SELFRec.py`
   - 只拿它做流程参考。
   - 不建议把它作为你项目的主控入口继续沿用。

6. `scripts/covisit_report.py`
   - 最后接上结构侧 sanity check。
   - 用来验证 HIA bridge 约束接进 DDSP payload 后有没有真正改变 target 周边结构。

## 2. 依赖切割怎么做

### 2.1 先定义新的最小接口

先在你自己的项目里定义 4 个接口，而不是直接 import DDSP 大类：

- `SequenceStoreAdapter`
  - 负责读写 `dict[user_id, list[item_id]]`
- `VictimScorerAdapter`
  - 负责 `score_next(prefix_batch) -> logits`
- `SurrogateTrainerAdapter`
  - 负责 `fit(mini_sequences, mode, epochs)`
- `PoisonWriterAdapter`
  - 负责把 fake user 序列落盘或回写你的内部数据结构

### 2.2 把 DDSP 的数据契约压缩成一个中立表示

建议把跨模块共享的数据统一成：

```python
dict[str, list[int]]
```

然后只在 adapter 内部做：
- item remap
- padding
- negative sampling
- tensor 化

不要让 HIA 的 bridge 模块直接依赖 DDSP 的 `data.original_seq`、`item2id`、`id2item`。

### 2.3 把预算从“隐式超参”变成“显式对象”

DDSP 里预算散落在：
- `maliciousUserSize`
- `clean_ratio`
- `outerEpoch.rec`
- `outerEpoch.attack`
- `innerEpoch`
- `beam_width`
- `lambda_diversity`

建议在你的项目里改成一个显式对象，例如：

```python
PoisonBudget(
    fake_user_ratio=...,
    seq_len_budget=...,
    clean_subsample_ratio=...,
    outer_attack_epochs=...,
    inner_victim_epochs=...,
    generator="greedy" | "beam",
    lambda_diversity=...,
)
```

这样 budget 就能由 HIA 输出，而不是被 DDSP 代码偷偷决定。

## 3. 哪些逻辑适合变成 adapter

适合 adapter 化的部分：

- `data/loader.py`
  - 变成 `SequenceStoreAdapter`
- `util/attack_tool.dataSave`
  - 变成 `PoisonWriterAdapter`
- `util/sampler.py`
  - 变成 `SequenceBatchAdapter`
- `model/sequential/SASRec.py`
  - 变成 `VictimScorerAdapter` 的一个具体实现
- `scripts/covisit_report.py`
  - 变成 `BridgeReportAdapter`
- `SELFRec.py` 里的 warm-start / poison-path 解析
  - 变成流程层的小工具，而不是总控脚本

一个好的 adapter 边界应该让 DDSP payload 生成器只知道四件事：
- 当前前缀序列是什么
- 候选物品的 relevance score 是什么
- HIA 传来的 bridge/budget 约束是什么
- 最终 payload 应该写到哪里

## 4. 哪些地方必须重写

必须重写的部分：

- `model/attack/SASRec_CleaR_BlackBox_Diversity_3.py` 的整体组织方式
  - 可保留公式和搜索思路。
  - 不应保留它现在这种“大一统文件”结构。

- `SELFRec.py` 的主控流程
  - 动态 `exec` 导入和 repo 目录约定太重，不适合做新项目的控制器。

- bridge-structure modeling
  - DDSP 没有成型实现。
  - 这里应完全以 HIA 为准。

- timing / budget allocation
  - DDSP 只有超参，没有 allocator。
  - 这里也应完全以 HIA 为准。

- proxy / victim 训练接口
  - DDSP 当前做法强依赖 `.model.forward`、`.item_emb`、`.data.original_seq`。
  - 需要改写成 scorer / trainer adapter。

- 设备与路径处理
  - `.cuda()`、`./dataset/poison/...`、`./log/...` 都应该被替换掉。

## 5. 当前仓库的静态风险与耦合点

### 高风险耦合

- `SELFRec.py` 通过字符串 `exec` 动态导入模型
  - source of truth 不在类型系统里，而在配置字符串里。

- `model/attack/SASRec_CleaR_BlackBox_Diversity_3.py` 里复制了一份 `SASRec_Model`
  - 攻击侧和 victim 侧 backbone 有漂移风险。

- 攻击文件直接依赖 victim 内部字段
  - `.model.forward`
  - `.item_emb`
  - `.data.original_seq`
  - `.topN`
  - `.train()` 返回 attack recall

- 大量硬编码 `.cuda()`
  - 不利于 CPU、不同 device、或统一训练框架接入。

- 大量原地修改
  - 直接改 `bb_recommender.data.original_seq`
  - 直接改 `self.mini_sequence`
  - 很容易产生状态泄漏

### 中风险耦合

- 用户 ID 默认是连续整数，并且 fake user 通过“追加到末尾”生成
  - 如果你的项目用户 ID 不是这种语义，这一层必须改。

- `0` 被硬编码成 padding / invalid item
  - 新项目如果 item space 定义不同，需要统一。

- budget 不是模块，只是超参组合
  - 这意味着 DDSP 代码本身并不知道“为什么是这个预算”。

- diversity reranking 和 sequence generation 没有拆开
  - 想插入 HIA 的 bridge score 时，很难只替换一层。

- 代码里存在多个历史攻击变体
  - 容易把“当前主实现”和“旧实验稿”混在一起。

### 低风险但会拖慢迁移的点

- 仓库内堆满实验日志、checkpoint、poison snapshot
  - 对理解 source code 没帮助，但会显著增加定位成本。

- 缺少测试
  - 迁移后很难证明行为与原始 DDSP 一致。

## 6. 明确区分：代码可复用 vs 只有论文思想可借用

### 代码可复用

- `data/loader.py`
- `util/attack_tool.py` 里的 `dataSave`、`seedSet`
- `scripts/covisit_report.py`

### 适合包一层复用

- `util/sampler.py`
- `model/sequential/SASRec.py`

### 只有论文思想可借用

- `model/attack/SASRec_CleaR_BlackBox_Diversity_3.py` 的整体文件形态
- `SELFRec.py` 的整体控制流
- 所有旧版攻击变体文件

最终建议：
- HIA 负责“桥怎么找、预算怎么分、何时打”。
- DDSP 只负责“给定候选桥或候选 item 后，如何用 relevance + diversity 生成 payload 序列，以及如何把 payload 注入成文本或内存数据”。
- 这样切，风险最小，复用密度最高。

