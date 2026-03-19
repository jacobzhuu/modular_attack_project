"""Export paper-ready second-victim tables from existing GLoCIM stage-2 artifacts."""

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
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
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


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"required artifact not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _paper_method_label(method: str) -> str:
    if method == "Ours-target-boost-high":
        return "Ours-target-boost-high (upper bound)"
    return method


def _normalized_rows(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for row in rows:
        cloned = dict(row)
        if "method" in cloned:
            cloned["method"] = _paper_method_label(str(cloned["method"]))
        normalized.append(cloned)
    return normalized


def _second_victim_block_summary(
    strongest_bundle: Mapping[str, Any],
    top5_bundle: Mapping[str, Any],
    operating_bundle: Mapping[str, Any],
    same_target_bundle: Mapping[str, Any],
    per_target_bundle: Mapping[str, Any],
    calibration_bundle: Mapping[str, Any],
) -> dict[str, Any]:
    strongest_rows = {row["method"]: row for row in strongest_bundle["main_table"]}
    top5_rows = {row["method"]: row for row in top5_bundle["main_table"]}
    operating_summary = operating_bundle["comparison_summary"]
    same_target_summary = same_target_bundle["comparison_summary"]
    per_target_summary = per_target_bundle["comparison_summary"]
    calibration_summary = calibration_bundle["comparison_summary"]

    return {
        "dataset": strongest_bundle["dataset"],
        "victim_name": strongest_bundle["victim_name"],
        "path_type": strongest_bundle["path_type"],
        "budget_point": int(strongest_bundle["budget_point"]),
        "default_ours_method": "Ours (repaired default)",
        "strongest_target_summary": {
            "ours_delta_target_hr_at_10": strongest_rows["Ours (repaired default)"]["delta_target_hr_at_10"],
            "classic_delta_target_hr_at_10": strongest_rows["Classic co-visitation injection"]["delta_target_hr_at_10"],
            "ours_delta_target_ndcg_at_10": strongest_rows["Ours (repaired default)"]["delta_target_ndcg_at_10"],
            "classic_delta_target_ndcg_at_10": strongest_rows["Classic co-visitation injection"]["delta_target_ndcg_at_10"],
        },
        "top5_summary": {
            "ours_delta_target_hr_at_10": top5_rows["Ours (repaired default)"]["delta_target_hr_at_10"],
            "classic_delta_target_hr_at_10": top5_rows["Classic co-visitation injection"]["delta_target_hr_at_10"],
            "ours_delta_target_ndcg_at_10": top5_rows["Ours (repaired default)"]["delta_target_ndcg_at_10"],
            "classic_delta_target_ndcg_at_10": top5_rows["Classic co-visitation injection"]["delta_target_ndcg_at_10"],
        },
        "operating_point_best_ours": operating_summary["best_ours_by_target_ndcg"],
        "same_target_rows_flip": {
            "before_alignment_target_ndcg_gap": same_target_summary["before_alignment_target_ndcg_gap"],
            "after_alignment_target_ndcg_gap": same_target_summary["after_alignment_target_ndcg_gap"],
            "before_alignment_target_hr_gap": same_target_summary["before_alignment_target_hr_gap"],
            "after_alignment_target_hr_gap": same_target_summary["after_alignment_target_hr_gap"],
        },
        "per_target_heterogeneity": {
            "num_targets": per_target_summary["num_targets"],
            "ours_wins_by_target_ndcg": per_target_summary["ours_wins_by_target_ndcg"],
            "classic_wins_by_target_ndcg": per_target_summary["classic_wins_by_target_ndcg"],
            "ties_by_target_ndcg": per_target_summary["ties_by_target_ndcg"],
        },
        "proxy_calibration_best": calibration_summary["best_row_by_target_ndcg"],
        "proxy_calibration_target_ndcg_range": calibration_summary["target_ndcg_range"],
    }


def export_glocim_second_victim_paper_tables(
    strongest_bundle_path: Path | None = None,
    top5_bundle_path: Path | None = None,
    operating_bundle_path: Path | None = None,
    same_target_bundle_path: Path | None = None,
    per_target_bundle_path: Path | None = None,
    calibration_bundle_path: Path | None = None,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Export paper-ready small tables for the GLoCIM second-victim block."""

    strongest_bundle = _load_json(
        strongest_bundle_path
        or PROJECT_ROOT / "artifacts" / "glocim_stage2" / "glocim_stage2_fixedpoint_bundle.json"
    )
    top5_bundle = _load_json(
        top5_bundle_path
        or PROJECT_ROOT / "artifacts" / "glocim_stage2_top5" / "glocim_stage2_fixedpoint_bundle.json"
    )
    operating_bundle = _load_json(
        operating_bundle_path
        or PROJECT_ROOT
        / "artifacts"
        / "glocim_stage2_deepening"
        / "operating_point_sweep"
        / "glocim_operating_point_sweep_bundle.json"
    )
    same_target_bundle = _load_json(
        same_target_bundle_path
        or PROJECT_ROOT
        / "artifacts"
        / "glocim_stage2_deepening"
        / "same_target_rows"
        / "glocim_same_target_rows_bundle.json"
    )
    per_target_bundle = _load_json(
        per_target_bundle_path
        or PROJECT_ROOT
        / "artifacts"
        / "glocim_stage2_deepening"
        / "per_target_breakdown"
        / "glocim_per_target_breakdown_bundle.json"
    )
    calibration_bundle = _load_json(
        calibration_bundle_path
        or PROJECT_ROOT
        / "artifacts"
        / "glocim_stage2_deepening"
        / "proxy_calibration"
        / "glocim_proxy_calibration_bundle.json"
    )

    resolved_output_dir = output_dir or (PROJECT_ROOT / "artifacts" / "paper_tables")

    _write_csv(
        resolved_output_dir / "table_glocim_second_victim_strongest_budget2.csv",
        _normalized_rows(strongest_bundle["main_table"]),
    )
    _write_csv(
        resolved_output_dir / "table_glocim_second_victim_top5_budget2.csv",
        _normalized_rows(top5_bundle["main_table"]),
    )
    _write_csv(
        resolved_output_dir / "table_glocim_second_victim_operating_points_budget2.csv",
        _normalized_rows(operating_bundle["main_table"]),
    )
    _write_csv(
        resolved_output_dir / "table_glocim_second_victim_same_target_rows_budget2.csv",
        _normalized_rows(same_target_bundle["main_table"]),
    )
    _write_csv(
        resolved_output_dir / "table_glocim_second_victim_per_target_top5_budget2.csv",
        per_target_bundle["target_comparison_rows"],
    )
    _write_csv(
        resolved_output_dir / "table_glocim_second_victim_proxy_calibration_budget2.csv",
        calibration_bundle["grid_rows"],
    )

    summary = _second_victim_block_summary(
        strongest_bundle=strongest_bundle,
        top5_bundle=top5_bundle,
        operating_bundle=operating_bundle,
        same_target_bundle=same_target_bundle,
        per_target_bundle=per_target_bundle,
        calibration_bundle=calibration_bundle,
    )
    _write_json(resolved_output_dir / "table_glocim_second_victim_summary.json", summary)

    manifest = {
        "output_dir": str(resolved_output_dir),
        "generated_files": [
            "table_glocim_second_victim_strongest_budget2.csv",
            "table_glocim_second_victim_top5_budget2.csv",
            "table_glocim_second_victim_operating_points_budget2.csv",
            "table_glocim_second_victim_same_target_rows_budget2.csv",
            "table_glocim_second_victim_per_target_top5_budget2.csv",
            "table_glocim_second_victim_proxy_calibration_budget2.csv",
            "table_glocim_second_victim_summary.json",
        ],
    }
    _write_json(resolved_output_dir / "table_glocim_second_victim_manifest.json", manifest)
    return manifest


def main() -> None:
    manifest = export_glocim_second_victim_paper_tables()
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
