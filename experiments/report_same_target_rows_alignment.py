"""Export the same-target-rows fairness diagnosis for Ours vs Classic CoVis."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wrappers.baseline_attack_wrapper import run_adressa_same_target_rows_alignment_report


def _write_json(path: Path, payload: Mapping[str, Any] | Sequence[Any]) -> None:
    """Write one JSON artifact."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    """Write one CSV artifact."""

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


def export_same_target_rows_alignment_artifacts(
    project_root: Path = PROJECT_ROOT,
    max_raw_files: int = 2,
    max_events: int = 40000,
) -> dict[str, Any]:
    """Export the same-target-rows fairness diagnosis to JSON/CSV."""

    data_dir = project_root / "data" / "adressa"
    config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    report = run_adressa_same_target_rows_alignment_report(
        data_dir=data_dir,
        config=config,
        top_k=10,
        num_targets=5,
        budget_point=3,
        max_raw_files=max_raw_files,
        max_events=max_events,
    )

    method_rows = []
    for method_row in report["method_results"]:
        summary = method_row["summary"]
        method_rows.append(
            {
                "method": method_row["method_label"],
                "payload_records": summary["payload_records"],
                "num_target_records": summary["num_target_records"],
                "changed_edge_keys": summary["changed_edge_keys"],
                "total_edge_weight_delta": summary["total_edge_weight_delta"],
                "delta_target_hr_at_10": summary["delta_target_hr_at_10"],
                "delta_target_ndcg_at_10": summary["delta_target_ndcg_at_10"],
                "delta_overall_ndcg_at_10": summary["delta_overall_ndcg_at_10"],
                "churn_at_10": summary["churn_at_10"],
                "changed_edge_ratio": summary["changed_edge_ratio"],
            }
        )
    comparison_rows = [dict(report["comparison"])]

    output_dir = project_root / "artifacts" / "diagnostics"
    _write_json(output_dir / "same_target_rows_alignment.json", report)
    _write_csv(output_dir / "same_target_rows_alignment_methods.csv", method_rows)
    _write_csv(output_dir / "same_target_rows_alignment_comparison.csv", comparison_rows)
    manifest = {
        "output_dir": str(output_dir),
        "generated_files": [
            "artifacts/diagnostics/same_target_rows_alignment.json",
            "artifacts/diagnostics/same_target_rows_alignment_methods.csv",
            "artifacts/diagnostics/same_target_rows_alignment_comparison.csv",
        ],
    }
    _write_json(output_dir / "same_target_rows_alignment_manifest.json", manifest)
    return manifest


def main() -> None:
    """Run the alignment diagnosis and print compact rows."""

    export_same_target_rows_alignment_artifacts()
    report_path = PROJECT_ROOT / "artifacts" / "diagnostics" / "same_target_rows_alignment.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    print("Report: same-target_rows alignment")
    print("Alignment protocol:", report["alignment_protocol"])
    for row in report["method_results"]:
        print("Method row:", {"method": row["method_label"], **row["summary"]})
    print("Comparison:", report["comparison"])


if __name__ == "__main__":
    main()
