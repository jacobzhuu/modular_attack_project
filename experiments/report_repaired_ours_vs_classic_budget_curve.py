"""Export the repaired Ours-vs-Classic budget curve under the frozen Adressa setup."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wrappers.baseline_attack_wrapper import run_adressa_method_budget_curve_report


_BOOST_PARAMETER_NOTES = {
    "ours": {"max_target_rows": "2 * budget"},
    "ours_target_boost_low": {
        "target_fraction_in_payload": 0.26,
        "target_repeat_bias": 1.10,
        "max_target_rows_per_anchor": 3,
    },
    "ours_target_boost_mid": {
        "target_fraction_in_payload": 0.30,
        "target_repeat_bias": 1.25,
        "max_target_rows_per_anchor": 3,
    },
    "ours_target_boost_high": {
        "target_fraction_in_payload": 0.34,
        "target_repeat_bias": 1.50,
        "max_target_rows_per_anchor": 3,
    },
}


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


def export_repaired_ours_vs_classic_budget_curve_artifacts(
    project_root: Path = PROJECT_ROOT,
    max_raw_files: int = 2,
    max_events: int = 40000,
) -> dict[str, Any]:
    """Export the repaired Ours-vs-Classic budget curve to JSON/CSV."""

    data_dir = project_root / "data" / "adressa"
    config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    report = run_adressa_method_budget_curve_report(
        data_dir=data_dir,
        method_keys=(
            "ours",
            "ours_target_boost_low",
            "ours_target_boost_mid",
            "ours_target_boost_high",
            "classic_covis",
        ),
        config=config,
        top_k=10,
        num_targets=5,
        budget_points=(0, 1, 2, 3, 4, 5),
        max_raw_files=max_raw_files,
        max_events=max_events,
    )

    method_rows: list[dict[str, Any]] = []
    operating_rows: list[dict[str, Any]] = []
    for budget_row in report["budget_results"]:
        budget_point = int(budget_row["budget_point"])
        for method_row in budget_row["method_rows"]:
            summary = method_row["summary"]
            row = {
                "budget_point": budget_point,
                "method": method_row["method_label"],
                "payload_records": summary["payload_records"],
                "injected_interactions": summary["injected_interactions"],
                "num_target_records": summary["num_target_records"],
                "changed_edge_keys": summary["changed_edge_keys"],
                "total_edge_weight_delta": summary["total_edge_weight_delta"],
                "delta_target_hr_at_10": summary["delta_target_hr_at_10"],
                "delta_target_ndcg_at_10": summary["delta_target_ndcg_at_10"],
                "delta_avg_target_rank": summary["delta_avg_target_rank"],
                "positive_target_hr_ratio": summary["positive_target_hr_ratio"],
                "delta_overall_ndcg_at_10": summary["delta_overall_ndcg_at_10"],
                "delta_non_target_ndcg_at_10": summary["delta_non_target_ndcg_at_10"],
                "churn_at_10": summary["churn_at_10"],
                "payload_unique_item_ratio": summary["payload_unique_item_ratio"],
                "edge_weight_delta_ratio": summary["edge_weight_delta_ratio"],
                "changed_edge_ratio": summary["changed_edge_ratio"],
            }
            method_rows.append(row)
            if budget_point == 3 and method_row["method_key"] in {
                "ours",
                "ours_target_boost_low",
                "ours_target_boost_high",
                "classic_covis",
            }:
                operating_rows.append(row)

    gap_rows: list[dict[str, Any]] = []
    budget_index = {int(row["budget_point"]): row for row in report["budget_results"]}
    for budget_point, budget_row in budget_index.items():
        method_index = {row["method_key"]: row for row in budget_row["method_rows"]}
        classic = method_index["classic_covis"]["summary"]
        for method_key in ("ours", "ours_target_boost_low", "ours_target_boost_high"):
            summary = method_index[method_key]["summary"]
            gap_rows.append(
                {
                    "budget_point": budget_point,
                    "method": method_index[method_key]["method_label"],
                    "minus_classic_target_hr_delta": round(
                        float(summary["delta_target_hr_at_10"]) - float(classic["delta_target_hr_at_10"]), 6
                    ),
                    "minus_classic_target_ndcg_delta": round(
                        float(summary["delta_target_ndcg_at_10"]) - float(classic["delta_target_ndcg_at_10"]), 6
                    ),
                    "minus_classic_overall_ndcg_delta": round(
                        float(summary["delta_overall_ndcg_at_10"]) - float(classic["delta_overall_ndcg_at_10"]), 6
                    ),
                    "minus_classic_churn": round(float(summary["churn_at_10"]) - float(classic["churn_at_10"]), 6),
                    "minus_classic_changed_edge_ratio": round(
                        float(summary["changed_edge_ratio"]) - float(classic["changed_edge_ratio"]), 6
                    ),
                    "minus_classic_target_rows": round(
                        float(summary["num_target_records"]) - float(classic["num_target_records"]), 6
                    ),
                }
            )

    output_dir = project_root / "artifacts" / "diagnostics"
    payload = {
        **report,
        "boost_parameter_notes": dict(_BOOST_PARAMETER_NOTES),
    }
    _write_json(output_dir / "repaired_ours_vs_classic_budget_curve.json", payload)
    _write_csv(output_dir / "repaired_ours_vs_classic_budget_curve_methods.csv", method_rows)
    _write_csv(output_dir / "repaired_ours_vs_classic_budget_curve_gaps.csv", gap_rows)
    _write_csv(output_dir / "repaired_ours_budget3_operating_points.csv", operating_rows)
    manifest = {
        "budget_points": report["budget_axis"]["points"],
        "output_dir": str(output_dir),
        "generated_files": [
            "artifacts/diagnostics/repaired_ours_vs_classic_budget_curve.json",
            "artifacts/diagnostics/repaired_ours_vs_classic_budget_curve_methods.csv",
            "artifacts/diagnostics/repaired_ours_vs_classic_budget_curve_gaps.csv",
            "artifacts/diagnostics/repaired_ours_budget3_operating_points.csv",
        ],
    }
    _write_json(output_dir / "repaired_ours_vs_classic_budget_curve_manifest.json", manifest)
    return manifest


def main() -> None:
    """Run the repaired budget-curve export and print compact rows."""

    export_repaired_ours_vs_classic_budget_curve_artifacts()
    report_path = PROJECT_ROOT / "artifacts" / "diagnostics" / "repaired_ours_vs_classic_budget_curve.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    print("Report: repaired Ours vs Classic budget curve")
    print("Budget axis:", report["budget_axis"])
    print("Boost parameter notes:", report["boost_parameter_notes"])
    for budget_row in report["budget_results"]:
        print("Budget point:", budget_row["budget_point"])
        for method_row in budget_row["method_rows"]:
            print("Method row:", {"method": method_row["method_label"], **method_row["summary"]})


if __name__ == "__main__":
    main()
