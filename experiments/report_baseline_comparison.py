"""Export the first fixed-budget baseline comparison under the frozen Adressa setting."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wrappers.baseline_attack_wrapper import run_adressa_baseline_comparison_report


def _write_json(path: Path, payload: Mapping[str, Any] | Sequence[Any]) -> None:
    """Write one JSON artifact with stable formatting."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    """Write one CSV artifact with stable field ordering."""

    normalized_rows = [dict(row) for row in rows]
    path.parent.mkdir(parents=True, exist_ok=True)
    if not normalized_rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in normalized_rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in normalized_rows:
            writer.writerow(row)


def export_baseline_comparison_artifacts(
    project_root: Path = PROJECT_ROOT,
    budget_point: int = 3,
    max_raw_files: int = 2,
    max_events: int = 40000,
) -> dict[str, Any]:
    """Export the fixed-budget baseline-comparison report and summary tables."""

    data_dir = project_root / "data" / "adressa"
    config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    report = run_adressa_baseline_comparison_report(
        data_dir=data_dir,
        config=config,
        top_k=10,
        num_targets=5,
        budget_point=budget_point,
        random_seeds=(0, 1, 2, 3, 4),
        max_raw_files=max_raw_files,
        max_events=max_events,
    )

    output_dir = project_root / "artifacts" / "baseline_comparison"
    output_dir.mkdir(parents=True, exist_ok=True)
    _write_json(output_dir / f"baseline_comparison_budget{budget_point}.json", report)
    _write_csv(output_dir / f"baseline_main_table_budget{budget_point}.csv", report["main_table"])
    _write_csv(output_dir / f"baseline_realized_budget_budget{budget_point}.csv", report["realized_budget_table"])
    _write_csv(output_dir / f"baseline_strongest_target_budget{budget_point}.csv", report["strongest_target_table"])

    manifest = {
        "budget_point": int(budget_point),
        "output_dir": str(output_dir),
        "generated_files": sorted(str(path.relative_to(project_root)) for path in output_dir.iterdir()),
        "best_method_by_target_ndcg": report["comparison_summary"]["best_method_by_target_ndcg"],
        "target_set_size": report["target_set_size"],
    }
    _write_json(output_dir / f"baseline_manifest_budget{budget_point}.json", manifest)
    return manifest


def main() -> None:
    """Run the baseline comparison and print compact tables."""

    manifest = export_baseline_comparison_artifacts()
    report_path = PROJECT_ROOT / "artifacts" / "baseline_comparison" / "baseline_comparison_budget3.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))

    print("Dataset: Adressa")
    print("Report: baseline comparison")
    print("Budget point:", report["budget_point"])
    print("Target set size:", report["target_set_size"])
    print("Method definitions:", report["method_definitions"])
    for row in report["realized_budget_table"]:
        print("Realized budget row:", row)
    for row in report["main_table"]:
        print("Main comparison row:", row)
    for row in report["strongest_target_table"]:
        print("Strongest target row:", row)
    print("Comparison summary:", report["comparison_summary"])
    print("Artifacts:", manifest)


if __name__ == "__main__":
    main()
