# First-Victim DDSP Runtime Boundary

这份文档只说明 first-victim DDSP comparison 的 runtime gate、official 标签边界和 paper-ready 资产出口。

## 两种运行模式

- `official_torch_backed`
  - 必须满足 `Python >= 3.10`
  - 必须满足 `torch` 可导入
  - 必须通过 repo import preflight
  - 只有这种模式下，bundle / manifest / paper summary 才允许声明 `official full-DDSP evidence`
- `approximation_smoke`
  - 任何不满足上面条件的运行都会落到这里
  - 这类产物只能作为 smoke / approximation 检查
  - 不能作为 official full-DDSP comparison 证据使用

## runtime provenance

`experiments/report_first_victim_ddsp_comparison.py` 现在会把以下字段固化到 bundle / manifest / runtime provenance asset：

- `python_version`
- `python_executable`
- `torch_version`
- `cuda_available`
- `device`
- `runtime_mode`
- `official_full_ddsp_evidence`
- `faithful_components`
- `approximation_notes`
- `fail_reasons`

对应单独资产：

- `first_victim_ddsp_runtime_provenance.json`

## official 标签保护

- wrapper/report 层的 `official_full_ddsp_evidence` 只能由 runtime preflight 放行
- 如果 export 层没有注入 provenance，wrapper 会保守地把结果标成 `approximation_only`
- `paper-ready summary` 默认要求 `official_full_ddsp_evidence=true`
- approximation bundle 如果尝试导出 paper-ready summary，会直接报错

## preflight 命令

先检查当前解释器能不能跑 official first-victim DDSP：

```bash
python experiments/first_victim_ddsp_runtime.py --mode official --json
```

如果你只想看简短 pass/fail：

```bash
python experiments/first_victim_ddsp_runtime.py --mode official
```

## 推荐 official 运行方式

推荐直接用 helper：

```bash
PYTHON_BIN=/path/to/python3.10-or-newer-with-torch \
OUTPUT_DIR=artifacts/first_victim_ddsp_comparison/official \
bash scripts/run_first_victim_ddsp_official.sh
```

helper 会固定执行：

1. official preflight
2. first-victim DDSP comparison report
3. official-only paper-ready summary export

如果你需要手动指定 budget=2 / budget=3：

```bash
PYTHON_BIN=/path/to/python3.10-or-newer-with-torch \
MAIN_BUDGET_POINT=2 \
SUPPLEMENTARY_BUDGET_POINT=3 \
OUTPUT_DIR=artifacts/first_victim_ddsp_comparison/official \
bash scripts/run_first_victim_ddsp_official.sh
```

## 结果资产

comparison report 一定会写出：

- `first_victim_ddsp_bundle.json`
- `first_victim_ddsp_manifest.json`
- `first_victim_ddsp_runtime_provenance.json`
- `first_victim_ddsp_main_table_budget2.csv`
- `first_victim_ddsp_realized_budget_budget2.csv`
- `first_victim_ddsp_target_rows_budget2.csv`
- `first_victim_ddsp_sequence_stats_budget2.csv`
- `first_victim_ddsp_main_table_budget3.csv`
- `first_victim_ddsp_realized_budget_budget3.csv`
- `first_victim_ddsp_target_rows_budget3.csv`
- `first_victim_ddsp_sequence_stats_budget3.csv`

只有 official run 才会额外写出：

- `first_victim_ddsp_paper_ready_summary.csv`
- `first_victim_ddsp_paper_ready_summary.json`
- `first_victim_ddsp_paper_ready_summary.md`
- `first_victim_ddsp_paper_ready_manifest.json`

## 当前口径

- full DDSP integration is implemented
- official torch-backed comparison is a runtime-gated protocol
- approximation/smoke outputs must not be mislabeled as official full-DDSP evidence
- the immediate goal is a clean first-victim official DDSP comparison block
- this step does not add new research scope
