"""Export paper-ready repaired baseline tables from an existing comparison bundle."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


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


def _paper_method_label(method: str) -> str:
    """Normalize repaired baseline labels for paper tables."""

    if method == "Ours-target-boost-low":
        return "Ours (repaired default)"
    if method == "Ours-target-boost-high":
        return "Ours-target-boost-high (upper bound)"
    return method


def _normalized_rows(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Clone rows and rewrite repaired Ours labels."""

    normalized: list[dict[str, Any]] = []
    for row in rows:
        cloned = dict(row)
        if "method" in cloned:
            cloned["method"] = _paper_method_label(str(cloned["method"]))
        normalized.append(cloned)
    return normalized


def _operating_point_rows(bundle: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Build a compact operating-point comparison table for budget 2 and 3."""

    selected_methods = {
        "Ours-target-boost-low",
        "Ours-target-boost-high",
        "Classic co-visitation injection",
    }
    rows: list[dict[str, Any]] = []
    for budget_key in ("2", "3"):
        for row in bundle["budget_reports"][budget_key]["main_table"]:
            if row["method"] not in selected_methods:
                continue
            rows.append(
                {
                    "budget_point": int(budget_key),
                    "method": _paper_method_label(str(row["method"])),
                    "payload": row["payload"],
                    "target_rows": row["target_rows"],
                    "edge_w_delta": row["edge_w_delta"],
                    "delta_target_hr_at_10": row["delta_target_hr_at_10"],
                    "delta_target_ndcg_at_10": row["delta_target_ndcg_at_10"],
                    "delta_overall_ndcg_at_10": row["delta_overall_ndcg_at_10"],
                    "positive_target_hr_ratio": row["positive_target_hr_ratio"],
                    "churn_at_10": row["churn_at_10"],
                    "changed_edge_ratio": row["changed_edge_ratio"],
                    "delta_non_target_ndcg_at_10": row["delta_non_target_ndcg_at_10"],
                    "payload_unique_item_ratio": row["payload_unique_item_ratio"],
                }
            )
    return rows


def export_repaired_baseline_paper_tables(
    bundle_path: Path | None = None,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Export paper-ready tables from a repaired baseline comparison bundle."""

    resolved_bundle_path = bundle_path or (
        PROJECT_ROOT / "artifacts" / "baseline_comparison_repaired" / "repaired_baseline_comparison_bundle.json"
    )
    resolved_output_dir = output_dir or (PROJECT_ROOT / "artifacts" / "paper_tables")
    if not resolved_bundle_path.exists():
        raise FileNotFoundError(
            f"repaired baseline bundle not found: {resolved_bundle_path}. "
            "Run experiments/report_baseline_comparison_repaired.py first."
        )

    bundle = json.loads(resolved_bundle_path.read_text(encoding="utf-8"))
    budget2 = bundle["budget_reports"]["2"]
    budget3 = bundle["budget_reports"]["3"]

    _write_csv(
        resolved_output_dir / "table_repaired_baseline_main_budget2.csv",
        _normalized_rows(budget2["main_table"]),
    )
    _write_csv(
        resolved_output_dir / "table_repaired_baseline_main_budget3.csv",
        _normalized_rows(budget3["main_table"]),
    )
    _write_csv(
        resolved_output_dir / "table_repaired_baseline_realized_budget_budget2.csv",
        _normalized_rows(budget2["realized_budget_table"]),
    )
    _write_csv(
        resolved_output_dir / "table_repaired_baseline_realized_budget_budget3.csv",
        _normalized_rows(budget3["realized_budget_table"]),
    )
    _write_csv(
        resolved_output_dir / "table_repaired_baseline_operating_points.csv",
        _operating_point_rows(bundle),
    )

    summary = {
        "dataset": bundle["dataset"],
        "victim": bundle["victim"],
        "default_ours_method_key": bundle["default_ours_method_key"],
        "default_ours_paper_label": _paper_method_label(str(bundle["budget_reports"]["2"]["comparison_summary"]["default_ours_method_label"])),
        "main_budget_point": bundle["main_budget_point"],
        "supplementary_budget_point": bundle["supplementary_budget_point"],
        "target_set_size": bundle["target_set_size"],
        "main_budget_best_method_by_target_ndcg": bundle["budget_reports"]["2"]["comparison_summary"][
            "best_method_by_target_ndcg"
        ],
        "main_budget_default_ours_label": _paper_method_label(
            str(bundle["budget_reports"]["2"]["comparison_summary"]["default_ours_method_label"])
        ),
        "supplementary_budget_best_method_by_target_ndcg": bundle["budget_reports"]["3"]["comparison_summary"][
            "best_method_by_target_ndcg"
        ],
        "supplementary_budget_default_ours_label": _paper_method_label(
            str(bundle["budget_reports"]["3"]["comparison_summary"]["default_ours_method_label"])
        ),
    }
    _write_json(resolved_output_dir / "table_repaired_baseline_summary.json", summary)

    manifest = {
        "bundle_path": str(resolved_bundle_path),
        "output_dir": str(resolved_output_dir),
        "generated_files": [
            "table_repaired_baseline_main_budget2.csv",
            "table_repaired_baseline_main_budget3.csv",
            "table_repaired_baseline_realized_budget_budget2.csv",
            "table_repaired_baseline_realized_budget_budget3.csv",
            "table_repaired_baseline_operating_points.csv",
            "table_repaired_baseline_summary.json",
        ],
    }
    _write_json(resolved_output_dir / "table_repaired_baseline_manifest.json", manifest)
    return manifest


def main() -> None:
    """Export repaired baseline paper tables and print the manifest."""

    manifest = export_repaired_baseline_paper_tables()
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
