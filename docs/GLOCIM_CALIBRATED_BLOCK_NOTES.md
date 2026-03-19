# GLoCIM Calibrated Block Notes

这一步只服务于 second-victim block 的校准版结果整理。  
它不把 GLoCIM 拉进完整 baseline matrix，也不把 proxy path 说成 direct runtime。

## 1. 当前 calibrated setting

当前 GLoCIM stage-2 calibrated setting 固定为：

- `max_context_items = 5`
- `num_neighbors = 6`

说明：

- 这是 `glocim_proxy_victim` 的 second-victim block 推荐设置
- 不是全局 victim 默认
- 也不是 direct runtime 的最终协议

## 2. 当前比较范围

只比较这四条线：

- `Clean / budget=0`
- `Classic co-visitation injection`
- `Ours (repaired default)`，即 `Ours-target-boost-low`
- `Ours-target-boost-high`

固定：

- 数据源：`Adressa`
- second victim：`glocim_proxy_victim`
- path type：`proxy`
- graph builder：`fixed_window`
- `bucket_size = 1800`
- `session_gap_seconds = 1800`
- `budget = 2`
- `K = 10`

## 3. 两个结果入口

calibrated block 只保留两个入口：

### 3.1 strongest-target

- 默认 strongest target
- 用途：
  - 检查在 calibrated proxy 协议下，Classic 和 repaired Ours 的 strongest-target 相对位置

### 3.2 top-5 target 聚合

- 继续沿用当前 top-5 target protocol
- 用途：
  - 检查跨 target 聚合后 repaired Ours 的竞争力是否稳定

## 4. 当前可以支持的论断

### Supported Claim A

在 calibrated proxy setting 下，GLoCIM second-victim block 可以稳定比较：

- `Classic CoVis`
- `repaired Ours low`
- `repaired Ours high`

并且结果字段与第一 victim 尽量保持对齐。

### Supported Claim B

`Ours-target-boost-low` 代表跨 victim 的 repaired default。  
`Ours-target-boost-high` 更适合作为 GLoCIM-specific aggressive upper setting。

### Supported Claim C

strongest-target 与 top-5 聚合需要分开解读；它们不保证方向一致。

## 5. 必须克制的表述

### Careful Claim A

不能写：

- “GLoCIM calibrated block 已经证明 repaired Ours 在第二 victim 上全面强于 Classic”

### Careful Claim B

不能写：

- “当前 calibrated proxy setting 已经等价于最终 GLoCIM protocol”

原因：

- 它仍然只是 proxy path 的小规模协议冻结

### Careful Claim C

不能写：

- “第二 victim 结果已经足够进入主文主表”

更准确的定位仍然是：

- `paper-ready second-victim block`
- 不是主文 headline result

## 6. 当前产物建议

当前 calibrated block 建议直接导出：

- strongest-target 主表
- strongest-target realized budget 表
- top-5 聚合主表
- top-5 realized budget 表
- bundle / manifest

这样可以把 old stage-2 fixedpoint 和 calibrated block 明确区分开。
