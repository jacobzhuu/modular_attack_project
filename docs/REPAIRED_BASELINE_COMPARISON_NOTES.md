# Repaired Baseline Comparison Notes

本轮 baseline comparison 的唯一目标是：

- 用 `Ours-target-boost-low` 替换旧的 `Ours-current`
- 让主结果表转向当前已经冻结的 repaired default Ours

## Frozen Setting

- dataset: `Adressa`
- victim: minimal co-vis baseline
- graph builder: `fixed_window`
- `bucket_size = 1800`
- `session_gap_seconds = 1800`
- target set: current `top-5` target protocol
- `K = 10`

## Compared Methods

主比较对象：

- `Clean / budget=0`
- `Ours (repaired default)` = `Ours-target-boost-low`
- `Random injection`
- `Popularity-anchor injection`
- `Classic co-visitation injection`

补充 upper-bound：

- `Ours-target-boost-high`

## Budget Points

- 主表：`budget = 2`
- 补充表：`budget = 3`

## Why This Repair Matters

旧版 baseline comparison 使用的是 `Ours-current`。  
但当前项目已经冻结的结论是：

- 默认 Ours 不再使用 `Ours-current`
- 新默认 Ours 改为 `Ours-target-boost-low`
- 当前方法定位是：
  `competitive structured attack with lower perturbation`

因此，后续主结果表应以 repaired default Ours 为准，而不是继续沿用旧版 baseline comparison。
