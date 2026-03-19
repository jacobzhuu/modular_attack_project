#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python3.10}"
MAIN_BUDGET_POINT="${MAIN_BUDGET_POINT:-2}"
SUPPLEMENTARY_BUDGET_POINT="${SUPPLEMENTARY_BUDGET_POINT:-3}"
OUTPUT_DIR="${OUTPUT_DIR:-$PROJECT_ROOT/artifacts/first_victim_ddsp_comparison/official}"
MAX_RAW_FILES="${MAX_RAW_FILES:-2}"
MAX_EVENTS="${MAX_EVENTS:-40000}"

"$PYTHON_BIN" "$PROJECT_ROOT/experiments/first_victim_ddsp_runtime.py" --mode official --json
"$PYTHON_BIN" "$PROJECT_ROOT/experiments/report_first_victim_ddsp_comparison.py" \
  --runtime-mode official \
  --require-official \
  --main-budget-point "$MAIN_BUDGET_POINT" \
  --supplementary-budget-point "$SUPPLEMENTARY_BUDGET_POINT" \
  --max-raw-files "$MAX_RAW_FILES" \
  --max-events "$MAX_EVENTS" \
  --output-dir "$OUTPUT_DIR"

echo "Official first-victim DDSP artifacts written to: $OUTPUT_DIR"
