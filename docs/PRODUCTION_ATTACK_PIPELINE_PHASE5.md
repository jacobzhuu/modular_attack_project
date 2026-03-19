# Phase 5: Production Attack Pipeline

更新时间：2026-03-13

该文档对应 `docs/PRODUCTION_GRADE_UPGRADE_PLAN.md` 的 Phase 5 落地结果。

## 新增主路径

- 新增：`pipelines/production_attack_pipeline.py`
- 固定执行顺序：
  1. load clean logs / clean graph assets
  2. build StructureProfile
  3. build TimingPlan
  4. scorer-backed alignment
  5. DDSP objective / sequence / rerank
  6. session-aware payload writer
  7. incremental graph asset update
  8. direct-victim-first inference
  9. export realized budget / footprint / attack result

## 接口调整

- `interfaces/pipeline_interface.py`
  - `run_minimal_pipeline(...)`
  - `run_production_pipeline(...)`
  - `run_attack_pipeline(..., pipeline_mode=\"minimal|production\")`

## Victim Gateway 边界

- `victims/glocim_victim_gateway.py` 明确为 proxy supplementary block：
  - `run_adressa_glocim_proxy_supplementary_block(...)`
  - `run_adressa_glocim_stage1_evaluation(...)` 返回 `gateway_role=\"supplementary_proxy_only\"`
- production primary path 使用：
  - `pipelines.production_attack_pipeline.run_production_attack_pipeline`

## 实验与测试

- 新增实验：`experiments/report_production_attack_smoke.py`
- 新增测试：`tests/test_production_attack_pipeline.py`

运行 smoke：

```bash
python3.10 experiments/report_production_attack_smoke.py
```
