# GLoCIM Second-Victim Block Notes

这份说明只服务于当前论文草稿里的 second-victim block。  
它不把 GLoCIM 拉进主实验矩阵，也不把 proxy path 包装成 direct runtime 结果。

## 1. 当前 block 的定位

当前 GLoCIM 结果最合理的定位是：

- `second-victim credible block`
- 不是主文主表
- 也不是最终 second-victim full matrix

它的任务是补一条跨 victim 的机制验证线：

- repaired Ours 在第二 victim 上是否仍保留竞争力
- strongest-target 和 top-5 聚合为什么会出现不同方向
- strongest-target 下的落后是否主要由 `target_rows` 差异导致

## 2. 当前固定边界

- 数据源：`Adressa`
- second victim：`glocim_proxy_victim`
- path type：`proxy`
- graph builder：`fixed_window`
- `bucket_size = 1800`
- `session_gap_seconds = 1800`
- `budget = 2`
- `K = 10`
- unresolved raw items：显式排除
- repaired Ours 默认：`Ours-target-boost-low`

## 3. 当前 paper-ready 小表

当前 second-victim block 建议使用这些表：

### Table S1. GLoCIM strongest-target fixed-point comparison

- 文件：
  - `artifacts/paper_tables/table_glocim_second_victim_strongest_budget2.csv`
- 用途：
  - 展示 strongest-target 下 `Classic CoVis` 与 repaired Ours 的直接对比
- 推荐解读：
  - strongest-target 下 `Classic` 原始更强
  - 但 repaired Ours 的 churn / graph perturbation 明显更低

### Table S2. GLoCIM top-5 fixed-point comparison

- 文件：
  - `artifacts/paper_tables/table_glocim_second_victim_top5_budget2.csv`
- 用途：
  - 展示 top-5 聚合下 repaired Ours 与 Classic 的对比
- 推荐解读：
  - top-5 聚合下 repaired Ours 已经优于 Classic
  - 且仍保留更低的 perturbation

### Table S3. GLoCIM operating-point sweep

- 文件：
  - `artifacts/paper_tables/table_glocim_second_victim_operating_points_budget2.csv`
- 用途：
  - 说明在 GLoCIM strongest-target 下，`low / mid / high` 哪一档更合适
- 推荐解读：
  - `low` 在第二 victim strongest-target 上偏保守
  - `high` 更接近一个 GLoCIM-specific aggressive setting

### Table S4. GLoCIM same-target_rows diagnosis

- 文件：
  - `artifacts/paper_tables/table_glocim_second_victim_same_target_rows_budget2.csv`
- 用途：
  - 解释 strongest-target 下 repaired Ours 为何会落后
- 推荐解读：
  - same-target_rows 之后，repaired Ours 的 strongest-target gap 可缩小甚至翻转

### Table S5. GLoCIM top-5 per-target breakdown

- 文件：
  - `artifacts/paper_tables/table_glocim_second_victim_per_target_top5_budget2.csv`
- 用途：
  - 解释 strongest-target 与 top-5 聚合方向不同的原因
- 推荐解读：
  - repaired Ours 不是在更多 target 上赢，而是在部分 target 上赢得更明显

### Table S6. GLoCIM proxy calibration

- 文件：
  - `artifacts/paper_tables/table_glocim_second_victim_proxy_calibration_budget2.csv`
- 用途：
  - 给 proxy protocol 的敏感性一个小规模校准说明
- 推荐解读：
  - strongest-target 响应对 `num_neighbors` 比对 `max_context_items` 更敏感

## 4. 当前可以支持的论断

### Supported Claim A

在 `glocim_proxy_victim + budget=2` 下，repaired Ours 与 Classic 的相对关系取决于 target aggregation：

- strongest-target 下 Classic 原始更强
- top-5 聚合下 repaired Ours 更强

### Supported Claim B

GLoCIM strongest-target 下，repaired Ours 的原始落后主要由 `target_rows` 偏少驱动；same-target_rows 对齐后，差距会明显缩小甚至翻转。

### Supported Claim C

在 GLoCIM proxy victim 上，repaired Ours 仍保持更低的 graph perturbation / churn，这个趋势与第一 victim 一致。

## 5. 必须克制的表述

### Careful Claim A

不能写：

- “第二 victim 上 repaired Ours 全面强于 Classic”

原因：

- strongest-target 下原始 fixed-point 仍是 Classic 更强

### Careful Claim B

不能写：

- “GLoCIM 已经证明跨 victim 普适”

原因：

- 当前仍是 `proxy` 路径，不是 direct runtime
- 只有一个 second-victim fixed-point block，没有完整 comparative matrix

### Careful Claim C

不能写：

- “current proxy default is fully frozen”

原因：

- calibration 已经说明 proxy 响应对 `num_neighbors` 仍有可见敏感性

## 6. 最合适的正文位置

当前更推荐把 GLoCIM 放在：

- supplementary second-victim block
- 或正文里 very small secondary block + 详细表放附录

不推荐：

- 直接并入当前 repaired baseline main table
- 直接作为主结论来源之一

## 7. 如果后续要进入正式 comparative block，还缺什么

至少还缺：

1. 选定一个更明确的 GLoCIM proxy operating point
2. 决定 strongest-target 还是 top-5 应该作为 second-victim 主口径
3. 判断 proxy calibration 后是否需要冻结一个更合理的 GLoCIM proxy default
4. 再决定是否值得把 second victim 放进正式 comparative block
