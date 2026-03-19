# GLoCIM Second-Victim Claim Boundary

这份文档只定义当前 `glocim_proxy_victim` calibrated block 的可写结论边界。  
它不新增实验，也不把 second victim 提升成主文 headline result。

## 1. 冻结协议

当前 calibrated second-victim block 只在下列设置上成立：

- 数据源：`Adressa`
- victim：`glocim_proxy_victim`
- path type：`proxy`
- graph builder：`fixed_window`
- `bucket_size = 1800`
- `session_gap_seconds = 1800`
- `budget = 2`
- `K = 10`
- calibrated proxy setting：
  - `max_context_items = 5`
  - `num_neighbors = 6`

说明：

- 这只是 `GLoCIM stage-2 calibrated setting`
- 不是全局 victim 默认
- 不是 direct runtime 设置

## 2. 当前 block 的定位

当前结果最合理的定位是：

- `paper-ready second-victim supplementary block`

不是：

- 主文主表
- 完整 second-victim baseline matrix
- 跨 victim 普适性结论

## 3. strongest-target 与 top-5 的边界

必须分开写：

### strongest-target

- strongest-target 下，`Classic CoVis` 的 target-side 指标更强
- repaired Ours 仍保持更低的 `churn` 和 `changed_edge_ratio`
- 所以 strongest-target 不支持“repaired Ours 在第二 victim 上更强”的写法

### top-5

- top-5 也需要单独看
- 当前 calibrated setting 下，如果 top-5 仍是 `Classic CoVis` 更强，就不能沿用 earlier smoke/deepening 阶段里 “top-5 repaired Ours 更强” 的口径
- 结果应以 calibrated block 为准，而不是混用旧协议结果

## 4. 可以写的说法

- calibrated GLoCIM proxy block 复用了当前 Adressa / graph-input / target protocol 边界
- repaired Ours 在第二 victim 上仍保持较低 perturbation
- second-victim 结果支持“方法行为在不同 victim 上会出现更强异质性”
- strongest-target 和 top-5 必须分开报告

## 5. 不能写的说法

- “repaired Ours 在第二 victim 上稳定优于 Classic”
- “当前 calibrated setting 已经证明跨 victim 普适”
- “GLoCIM calibrated block 可以直接进入主文主表”
- “GLoCIM calibrated setting 是全局 victim 默认”

## 6. 为什么 Ours-target-boost-high 不应作为 GLoCIM 默认 aggressive 版本

当前 calibrated block 下，`Ours-target-boost-high` 不应成为默认 aggressive 版本，原因是：

1. 它在当前 calibrated proxy setting 下没有显示出稳定高于 repaired low 的 victim-side收益
2. 它更适合作为 upper-bound / reference variant
3. 如果把它直接升格为默认 aggressive 版本，会把 calibrated block 写成方法升级结论，而这一步并没有支持这种表述

## 7. 最推荐的引用方式

最稳妥的写法是：

- 用 strongest-target 表说明：`Classic` 仍更强，但 repaired Ours 更轻
- 用 top-5 表说明：需要和 strongest-target 分开解读，不要把 earlier uncalibrated 结论直接搬进 calibrated block
- 在文中明确注明：当前 second-victim block 仍是 `proxy` path 的 supplementary evidence
