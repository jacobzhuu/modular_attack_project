"""Export paper-main-figure and supplementary numeric assets from a saved budget-curve bundle."""

from __future__ import annotations

import argparse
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


def _write_text(path: Path, payload: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload, encoding="utf-8")


def _display_path(path: Path, project_root: Path = PROJECT_ROOT) -> str:
    try:
        return str(path.relative_to(project_root))
    except ValueError:
        return str(path)


def _ordered_budget_keys(bundle: Mapping[str, Any]) -> list[str]:
    return sorted(bundle["budget_reports"].keys(), key=int)


def _mean(values: Sequence[float]) -> float:
    numeric = [float(value) for value in values]
    if not numeric:
        return 0.0
    return round(sum(numeric) / float(len(numeric)), 6)


def _method_sequence_diagnostics(method_result: Mapping[str, Any]) -> dict[str, float]:
    realized_num_sequences: list[float] = []
    mean_sequence_lengths: list[float] = []
    for seed_result in method_result.get("seed_results", []):
        for target_result in seed_result.get("target_results", []):
            payload_manifest = dict(target_result.get("payload_manifest", {}))
            payload_records = int(
                payload_manifest.get("num_records", target_result.get("realized_budget", {}).get("payload_records", 0))
                or 0
            )
            num_sequences = int(payload_manifest.get("num_sybil", 0) or 0)
            realized_num_sequences.append(float(num_sequences))
            mean_sequence_lengths.append(float(payload_records) / float(num_sequences) if num_sequences > 0 else 0.0)
    return {
        "realized_num_sequences": _mean(realized_num_sequences),
        "mean_sequence_length": _mean(mean_sequence_lengths),
    }


def _figure_rows(bundle: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for budget_key in _ordered_budget_keys(bundle):
        for row in bundle["budget_reports"][budget_key]["main_table"]:
            rows.append(
                {
                    "budget_point": int(budget_key),
                    "method": row["method"],
                    "delta_target_hr_at_10": row["delta_target_hr_at_10"],
                    "delta_target_ndcg_at_10": row["delta_target_ndcg_at_10"],
                    "delta_overall_ndcg_at_10": row["delta_overall_ndcg_at_10"],
                    "churn_at_10": row["churn_at_10"],
                    "changed_edge_ratio": row["changed_edge_ratio"],
                }
            )
    return rows


def _numeric_summary_rows(bundle: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for budget_key in _ordered_budget_keys(bundle):
        report = bundle["budget_reports"][budget_key]
        for method_result in report["method_results"]:
            summary = method_result["summary"]
            rows.append(
                {
                    "budget_point": int(budget_key),
                    "method": method_result["method_label"],
                    "payload": summary["payload_records"],
                    "target_rows": summary["num_target_records"],
                    "delta_target_hr_at_10": summary["delta_target_hr_at_10"],
                    "delta_target_ndcg_at_10": summary["delta_target_ndcg_at_10"],
                    "delta_overall_ndcg_at_10": summary["delta_overall_ndcg_at_10"],
                    "delta_non_target_ndcg_at_10": summary["delta_non_target_ndcg_at_10"],
                    "churn_at_10": summary["churn_at_10"],
                    "changed_edge_ratio": summary["changed_edge_ratio"],
                    "payload_unique_item_ratio": summary["payload_unique_item_ratio"],
                    "total_edge_weight_delta": summary["total_edge_weight_delta"],
                    "edge_weight_delta_ratio": summary["edge_weight_delta_ratio"],
                }
            )
    return rows


def _numeric_diagnostics_rows(bundle: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for budget_key in _ordered_budget_keys(bundle):
        report = bundle["budget_reports"][budget_key]
        for method_result in report["method_results"]:
            summary = method_result["summary"]
            protocol = method_result.get("protocol_manifest", {})
            sequence_diag = _method_sequence_diagnostics(method_result)
            rows.append(
                {
                    "budget_point": int(budget_key),
                    "method": method_result["method_label"],
                    "attack_protocol": protocol.get("attack_protocol", "repeat_legacy"),
                    "support_budget_per_anchor": protocol.get("support_budget_per_anchor"),
                    "realized_payload_records": summary["payload_records"],
                    "realized_num_sequences": sequence_diag["realized_num_sequences"],
                    "mean_sequence_length": sequence_diag["mean_sequence_length"],
                    "injected_interactions": summary["injected_interactions"],
                    "num_target_records": summary["num_target_records"],
                    "target_rows": summary["num_target_records"],
                    "payload_unique_item_ratio": summary["payload_unique_item_ratio"],
                    "total_edge_weight_delta": summary["total_edge_weight_delta"],
                    "edge_weight_delta_ratio": summary["edge_weight_delta_ratio"],
                    "changed_edge_ratio": summary["changed_edge_ratio"],
                }
            )
    return rows


def _positioning_notes() -> list[str]:
    return [
        "The new asset strengthens the main-victim trend analysis.",
        "It complements the existing budget=2/3 comparison block.",
        "It does not alter the frozen mainline protocol.",
        "It does not change second-victim positioning.",
        "It does not replace formal one-factor ablation.",
    ]


def _figure_summary_payload(bundle: Mapping[str, Any], bundle_path: Path) -> dict[str, Any]:
    return {
        "bundle_path": str(bundle_path),
        "dataset": bundle["dataset"],
        "victim": bundle["victim"],
        "budgets": [int(point) for point in bundle["budget_axis"]["points"]],
        "method_keys": list(bundle["method_keys"]),
        "shared_seed_list": list(bundle["shared_seed_list"]),
        "headline_operating_point": int(bundle["headline_operating_point"]),
        "supplementary_operating_point": int(bundle["supplementary_operating_point"]),
        "result_evidence_tier": bundle["result_evidence_tier"],
        "official_full_ddsp_evidence": bool(bundle["official_full_ddsp_evidence"]),
        "budget_alignment_note": bundle["budget_alignment_note"],
        "positioning_notes": _positioning_notes(),
    }


def _numeric_summary_payload(bundle: Mapping[str, Any], bundle_path: Path) -> dict[str, Any]:
    return {
        "bundle_path": str(bundle_path),
        "dataset": bundle["dataset"],
        "victim": bundle["victim"],
        "budgets": [int(point) for point in bundle["budget_axis"]["points"]],
        "method_keys": list(bundle["method_keys"]),
        "shared_seed_list": list(bundle["shared_seed_list"]),
        "result_evidence_tier": bundle["result_evidence_tier"],
        "official_full_ddsp_evidence": bool(bundle["official_full_ddsp_evidence"]),
        "budget_alignment_note": bundle["budget_alignment_note"],
        "positioning_notes": _positioning_notes(),
    }


def _markdown_summary(bundle: Mapping[str, Any], figure_rows: Sequence[Mapping[str, Any]]) -> str:
    lines = [
        "# First-Victim Main Budget Curve",
        "",
        "- Dataset: %s" % bundle["dataset"],
        "- Victim: %s" % bundle["victim"],
        "- Budgets: %s" % ", ".join(str(point) for point in bundle["budget_axis"]["points"]),
        "- Shared seeds: %s" % bundle["shared_seed_list"],
        "- Result evidence tier: %s" % bundle["result_evidence_tier"],
        "- Budget alignment: %s" % bundle["budget_alignment_note"],
        "",
        "## Positioning",
        "",
    ]
    for note in _positioning_notes():
        lines.append("- %s" % note)
    lines.extend(
        [
            "",
            "## Figure Rows",
            "",
            "| Budget | Method | Δ target HR@10 | Δ target NDCG@10 | Δ overall NDCG@10 | Churn@10 | Changed edge ratio |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for row in figure_rows:
        lines.append(
            "| %s | %s | %s | %s | %s | %s | %s |"
            % (
                row["budget_point"],
                row["method"],
                row["delta_target_hr_at_10"],
                row["delta_target_ndcg_at_10"],
                row["delta_overall_ndcg_at_10"],
                row["churn_at_10"],
                row["changed_edge_ratio"],
            )
        )
    lines.append("")
    return "\n".join(lines)


def export_first_victim_main_budget_curve_summary(
    bundle_path: Path | None = None,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Export figure-ready and supplementary numeric assets from a saved bundle."""

    resolved_bundle_path = bundle_path or (
        PROJECT_ROOT / "artifacts" / "first_victim_main_budget_curve" / "first_victim_main_budget_curve_bundle.json"
    )
    if not resolved_bundle_path.exists():
        raise FileNotFoundError(
            "main-victim budget-curve bundle not found: %s. "
            "Run experiments/report_first_victim_main_budget_curve.py first." % resolved_bundle_path
        )
    resolved_output_dir = output_dir or resolved_bundle_path.parent
    figure_dir = resolved_output_dir / "paper_main_figure"
    supplementary_dir = resolved_output_dir / "supplementary_numeric"

    bundle = json.loads(resolved_bundle_path.read_text(encoding="utf-8"))
    figure_rows = _figure_rows(bundle)
    numeric_rows = _numeric_summary_rows(bundle)
    diagnostic_rows = _numeric_diagnostics_rows(bundle)

    figure_summary_json = _figure_summary_payload(bundle=bundle, bundle_path=resolved_bundle_path)
    numeric_summary_json = _numeric_summary_payload(bundle=bundle, bundle_path=resolved_bundle_path)
    summary_md = _markdown_summary(bundle=bundle, figure_rows=figure_rows)

    generated_paths = [
        figure_dir / "first_victim_main_budget_curve_figure_summary.csv",
        figure_dir / "first_victim_main_budget_curve_figure_summary.json",
        figure_dir / "first_victim_main_budget_curve_figure_summary.md",
        supplementary_dir / "first_victim_main_budget_curve_numeric_summary.csv",
        supplementary_dir / "first_victim_main_budget_curve_numeric_diagnostics.csv",
        supplementary_dir / "first_victim_main_budget_curve_numeric_summary.json",
        supplementary_dir / "first_victim_main_budget_curve_numeric_summary.md",
        resolved_output_dir / "first_victim_main_budget_curve_paper_assets_manifest.json",
    ]

    _write_csv(generated_paths[0], figure_rows)
    _write_json(generated_paths[1], figure_summary_json)
    _write_text(generated_paths[2], summary_md)
    _write_csv(generated_paths[3], numeric_rows)
    _write_csv(generated_paths[4], diagnostic_rows)
    _write_json(generated_paths[5], numeric_summary_json)
    _write_text(generated_paths[6], summary_md)

    manifest = {
        "bundle_path": str(resolved_bundle_path),
        "output_dir": str(resolved_output_dir),
        "paper_main_figure_dir": str(figure_dir),
        "supplementary_numeric_dir": str(supplementary_dir),
        "result_evidence_tier": bundle["result_evidence_tier"],
        "official_full_ddsp_evidence": bool(bundle["official_full_ddsp_evidence"]),
        "budgets": [int(point) for point in bundle["budget_axis"]["points"]],
        "method_keys": list(bundle["method_keys"]),
        "generated_files": [_display_path(path) for path in generated_paths],
    }
    _write_json(generated_paths[7], manifest)
    return manifest


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Export paper-main-figure and supplementary numeric assets from a budget-curve bundle."
    )
    parser.add_argument("--bundle-path", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    manifest = export_first_victim_main_budget_curve_summary(
        bundle_path=args.bundle_path,
        output_dir=args.output_dir,
    )
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
