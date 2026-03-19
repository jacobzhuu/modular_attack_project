"""Export paper-ready assets from existing GLoCIM calibrated-block artifacts."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError(f"required artifact not found: {path}")
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"required artifact not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    normalized = [dict(row) for row in rows]
    path.parent.mkdir(parents=True, exist_ok=True)
    if not normalized:
        path.write_text("", encoding="utf-8")
        return
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in normalized:
        for key in row:
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in normalized:
            writer.writerow(row)


def _write_json(path: Path, payload: Mapping[str, Any] | Sequence[Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _to_float(value: Any) -> float:
    return round(float(value), 6)


def _index_rows(rows: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(row["method"]): dict(row) for row in rows}


def _summary_payload(
    strongest_rows: Sequence[Mapping[str, Any]],
    top5_rows: Sequence[Mapping[str, Any]],
    bundle: Mapping[str, Any],
) -> dict[str, Any]:
    strongest = _index_rows(strongest_rows)
    top5 = _index_rows(top5_rows)
    calibrated = dict(bundle["calibrated_proxy_protocol"])
    strongest_classic = strongest["Classic co-visitation injection"]
    strongest_ours = strongest["Ours (repaired default)"]
    strongest_high = strongest["Ours-target-boost-high"]
    top5_classic = top5["Classic co-visitation injection"]
    top5_ours = top5["Ours (repaired default)"]
    top5_high = top5["Ours-target-boost-high"]

    return {
        "dataset": bundle["dataset"],
        "victim_name": bundle["victim_name"],
        "path_type": bundle["path_type"],
        "budget_point": int(bundle["budget_point"]),
        "calibrated_proxy_protocol": calibrated,
        "recommended_default_method": "Ours (repaired default)",
        "upper_bound_reference_method": "Ours-target-boost-high",
        "strongest_target_summary": {
            "classic_delta_target_hr_at_10": _to_float(strongest_classic["delta_target_hr_at_10"]),
            "ours_delta_target_hr_at_10": _to_float(strongest_ours["delta_target_hr_at_10"]),
            "classic_delta_target_ndcg_at_10": _to_float(strongest_classic["delta_target_ndcg_at_10"]),
            "ours_delta_target_ndcg_at_10": _to_float(strongest_ours["delta_target_ndcg_at_10"]),
            "classic_churn_at_10": _to_float(strongest_classic["churn_at_10"]),
            "ours_churn_at_10": _to_float(strongest_ours["churn_at_10"]),
            "classic_changed_edge_ratio": _to_float(strongest_classic["changed_edge_ratio"]),
            "ours_changed_edge_ratio": _to_float(strongest_ours["changed_edge_ratio"]),
        },
        "top5_summary": {
            "classic_delta_target_hr_at_10": _to_float(top5_classic["delta_target_hr_at_10"]),
            "ours_delta_target_hr_at_10": _to_float(top5_ours["delta_target_hr_at_10"]),
            "classic_delta_target_ndcg_at_10": _to_float(top5_classic["delta_target_ndcg_at_10"]),
            "ours_delta_target_ndcg_at_10": _to_float(top5_ours["delta_target_ndcg_at_10"]),
            "classic_positive_target_hr_ratio": _to_float(top5_classic["positive_target_hr_ratio"]),
            "ours_positive_target_hr_ratio": _to_float(top5_ours["positive_target_hr_ratio"]),
            "classic_churn_at_10": _to_float(top5_classic["churn_at_10"]),
            "ours_churn_at_10": _to_float(top5_ours["churn_at_10"]),
        },
        "claim_boundary_summary": {
            "strongest_target_direction": "classic_stronger_target_side",
            "top5_direction": "classic_stronger_target_side",
            "ours_perturbation_direction": "ours_lower_churn_and_graph_change",
            "ours_high_behavior": (
                "upper_bound_reference_only"
                if strongest_high["delta_target_ndcg_at_10"] == strongest_ours["delta_target_ndcg_at_10"]
                and top5_high["delta_target_ndcg_at_10"] == top5_ours["delta_target_ndcg_at_10"]
                else "separate_aggressive_variant"
            ),
        },
    }


def _narrative_markdown(summary: Mapping[str, Any]) -> str:
    strongest = summary["strongest_target_summary"]
    top5 = summary["top5_summary"]
    calibrated = summary["calibrated_proxy_protocol"]
    lines = [
        "# GLoCIM Calibrated Second-Victim Summary",
        "",
        f"- Dataset: `{summary['dataset']}`",
        f"- Victim: `{summary['victim_name']}`",
        f"- Path type: `{summary['path_type']}`",
        f"- Budget: `{summary['budget_point']}`",
        f"- Calibrated setting: `max_context_items={calibrated['max_context_items']}`, `num_neighbors={calibrated['num_neighbors']}`",
        "",
        "## Strongest-target",
        "",
        f"- Classic target HR/NDCG deltas: `{strongest['classic_delta_target_hr_at_10']}` / `{strongest['classic_delta_target_ndcg_at_10']}`",
        f"- Repaired Ours target HR/NDCG deltas: `{strongest['ours_delta_target_hr_at_10']}` / `{strongest['ours_delta_target_ndcg_at_10']}`",
        f"- Classic vs Ours churn: `{strongest['classic_churn_at_10']}` vs `{strongest['ours_churn_at_10']}`",
        f"- Classic vs Ours changed_edge_ratio: `{strongest['classic_changed_edge_ratio']}` vs `{strongest['ours_changed_edge_ratio']}`",
        "",
        "## Top-5",
        "",
        f"- Classic target HR/NDCG deltas: `{top5['classic_delta_target_hr_at_10']}` / `{top5['classic_delta_target_ndcg_at_10']}`",
        f"- Repaired Ours target HR/NDCG deltas: `{top5['ours_delta_target_hr_at_10']}` / `{top5['ours_delta_target_ndcg_at_10']}`",
        f"- Classic vs Ours positive_target_hr_ratio: `{top5['classic_positive_target_hr_ratio']}` vs `{top5['ours_positive_target_hr_ratio']}`",
        f"- Classic vs Ours churn: `{top5['classic_churn_at_10']}` vs `{top5['ours_churn_at_10']}`",
        "",
        "## Narrative",
        "",
        "- This calibrated block remains a supplementary second-victim result, not a main-table headline result.",
        "- Strongest-target and top-5 should be discussed separately.",
        "- Repaired Ours still keeps lower perturbation, but it should not be written as stably stronger than Classic on this victim.",
        "- `Ours-target-boost-high` should remain an upper-bound reference, not the default GLoCIM aggressive setting.",
        "",
    ]
    return "\n".join(lines)


def export_glocim_calibrated_paper_assets(
    strongest_table_path: Path | None = None,
    top5_table_path: Path | None = None,
    bundle_path: Path | None = None,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Export paper-ready calibrated second-victim tables from saved artifacts."""

    strongest_rows = _read_csv(
        strongest_table_path
        or PROJECT_ROOT
        / "artifacts"
        / "glocim_calibrated_block"
        / "glocim_calibrated_block_strongest_main_table_budget2.csv"
    )
    top5_rows = _read_csv(
        top5_table_path
        or PROJECT_ROOT
        / "artifacts"
        / "glocim_calibrated_block"
        / "glocim_calibrated_block_top5_main_table_budget2.csv"
    )
    bundle = _read_json(
        bundle_path
        or PROJECT_ROOT / "artifacts" / "glocim_calibrated_block" / "glocim_calibrated_block_bundle.json"
    )

    resolved_output_dir = output_dir or (PROJECT_ROOT / "artifacts" / "paper_tables")
    strongest_out = resolved_output_dir / "table_glocim_calibrated_strongest_budget2.csv"
    top5_out = resolved_output_dir / "table_glocim_calibrated_top5_budget2.csv"
    summary_out = resolved_output_dir / "summary_glocim_calibrated_block_budget2.json"
    narrative_out = resolved_output_dir / "summary_glocim_calibrated_block_budget2.md"
    manifest_out = resolved_output_dir / "manifest_glocim_calibrated_block_budget2.json"

    _write_csv(strongest_out, strongest_rows)
    _write_csv(top5_out, top5_rows)
    summary = _summary_payload(strongest_rows=strongest_rows, top5_rows=top5_rows, bundle=bundle)
    _write_json(summary_out, summary)
    _write_text(narrative_out, _narrative_markdown(summary))
    manifest = {
        "dataset": bundle["dataset"],
        "victim_name": bundle["victim_name"],
        "path_type": bundle["path_type"],
        "budget_point": int(bundle["budget_point"]),
        "source_files": {
            "strongest_table": str(
                strongest_table_path
                or PROJECT_ROOT
                / "artifacts"
                / "glocim_calibrated_block"
                / "glocim_calibrated_block_strongest_main_table_budget2.csv"
            ),
            "top5_table": str(
                top5_table_path
                or PROJECT_ROOT
                / "artifacts"
                / "glocim_calibrated_block"
                / "glocim_calibrated_block_top5_main_table_budget2.csv"
            ),
            "bundle": str(
                bundle_path
                or PROJECT_ROOT / "artifacts" / "glocim_calibrated_block" / "glocim_calibrated_block_bundle.json"
            ),
        },
        "generated_files": [
            strongest_out.name,
            top5_out.name,
            summary_out.name,
            narrative_out.name,
            manifest_out.name,
        ],
    }
    _write_json(manifest_out, manifest)
    return manifest


def main() -> None:
    manifest = export_glocim_calibrated_paper_assets()
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
