# Phase 7: Iterative Attack And Victim Refresh (Optional)

该阶段对应 `PRODUCTION_GRADE_UPGRADE_PLAN.md` 第 12 节，定位是可选增强，不是 production-grade 最小门槛。

## Implemented Scope

- `pipelines/iterative_attack_pipeline.py`
  - 复用 `run_production_attack_pipeline` 做 multi-round attack。
  - 每轮把 `injected_interactions` 反馈到下一轮 base interactions（graph feedback re-planning）。
  - 支持按轮次预算缩放 `budget_scale_per_round`。
  - 支持 `victim_refresh_mode`：
    - `none`（默认）
    - `metadata_only`（仅刷新 runtime metadata，不做 retraining）

- `interfaces/pipeline_interface.py`
  - 新增 `run_iterative_production_pipeline`。
  - `run_attack_pipeline(..., pipeline_mode="iterative")` 可直接调度。

- `experiments/report_iterative_attack_refresh_smoke.py`
  - 导出 Phase-7 smoke artifact 到 `artifacts/iterative_attack_refresh_smoke/`。

## Why Metadata-Only Refresh

当前仓库没有引入 victim retraining 的完整训练栈与数据协议冻结，因此 refresh 仅实现为 metadata 更新。  
这与计划中的约束一致：Phase 7 是 direct runtime 稳定之后的可选增强，不应前置为 gate。

## Smoke Run

```bash
/usr/bin/python3.10 -m experiments.report_iterative_attack_refresh_smoke
```

默认输出文件：

- `iterative_attack_refresh_smoke_bundle.json`
- `iterative_attack_refresh_smoke_manifest.json`
- `iterative_attack_refresh_smoke_round_summary.csv`
- `iterative_attack_refresh_smoke_refresh_events.csv`
