"""Run and export the production budget curve: budgets 1..5 for the headline method set.

Methods: Classic-covis, HIA, Ours-default, Ours-high, DDSP-full-beam.
Victim: first-victim production mainline (stronger_academic_co_visitation_recommender).
Graph source: production_graph_assets.
"""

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

from experiments.first_victim_ddsp_runtime import build_runtime_provenance


DEFAULT_BUDGET_POINTS = (1, 2, 3, 4, 5)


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
    numeric = [float(v) for v in values]
    return round(sum(numeric) / len(numeric), 6) if numeric else 0.0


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


def _curve_summary_rows(bundle: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for budget_key in _ordered_budget_keys(bundle):
        report = bundle["budget_reports"][budget_key]
        for row in report["main_table"]:
            rows.append({
                "budget_point": int(budget_key),
                "method": row["method"],
                "attack_protocol": row.get("attack_protocol", "repeat_legacy"),
                "delta_target_hr_at_10": row["delta_target_hr_at_10"],
                "delta_target_ndcg_at_10": row["delta_target_ndcg_at_10"],
                "delta_overall_ndcg_at_10": row["delta_overall_ndcg_at_10"],
                "churn_at_10": row["churn_at_10"],
                "changed_edge_ratio": row["changed_edge_ratio"],
            })
    return rows


def _footprint_diagnostics_rows(bundle: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for budget_key in _ordered_budget_keys(bundle):
        report = bundle["budget_reports"][budget_key]
        for method_result in report["method_results"]:
            summary = method_result["summary"]
            protocol = method_result.get("protocol_manifest", {})
            seq_diag = _method_sequence_diagnostics(method_result)
            rows.append({
                "budget_point": int(budget_key),
                "method": method_result["method_label"],
                "attack_protocol": protocol.get("attack_protocol", "repeat_legacy"),
                "realized_payload_records": summary["payload_records"],
                "realized_num_sequences": seq_diag["realized_num_sequences"],
                "mean_sequence_length": seq_diag["mean_sequence_length"],
                "injected_interactions": summary["injected_interactions"],
                "num_target_records": summary["num_target_records"],
                "payload_unique_item_ratio": summary["payload_unique_item_ratio"],
                "total_edge_weight_delta": summary["total_edge_weight_delta"],
                "edge_weight_delta_ratio": summary["edge_weight_delta_ratio"],
                "changed_edge_ratio": summary["changed_edge_ratio"],
            })
    return rows


def _extract_provenance(method_result: Mapping[str, Any]) -> dict[str, Any]:
    """Extract runtime_provenance from the first target result of the first seed."""
    for seed_result in method_result.get("seed_results", []):
        for target_result in seed_result.get("target_results", []):
            prov = target_result.get("runtime_provenance")
            if prov:
                return dict(prov)
    return {}


def _provenance_rows(bundle: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for budget_key in _ordered_budget_keys(bundle):
        report = bundle["budget_reports"][budget_key]
        for method_result in report["method_results"]:
            prov = _extract_provenance(method_result)
            rows.append({
                "budget_point": int(budget_key),
                "method": method_result["method_label"],
                "graph_source": prov.get("graph_source", "N/A"),
                "victim_runtime": prov.get("victim_runtime", "N/A"),
                "alignment_mode": prov.get("alignment_mode", "N/A"),
                "alignment_is_fallback": prov.get("alignment_is_fallback", "N/A"),
                "evidence_tier": prov.get("evidence_tier", "N/A"),
                "glocim_dependency": prov.get("glocim_dependency", "N/A"),
            })
    return rows


def _figure_summary_markdown(bundle: Mapping[str, Any], figure_rows: Sequence[Mapping[str, Any]]) -> str:
    lines = [
        "# Production Budget Curve",
        "",
        "- Dataset: %s" % bundle["dataset"],
        "- Victim: %s" % bundle["victim"],
        "- Budgets: %s" % ", ".join(str(p) for p in bundle["budget_axis"]["points"]),
        "- Shared seeds: %s" % bundle["shared_seed_list"],
        "- Result evidence tier: %s" % bundle["result_evidence_tier"],
        "",
        "## Curve Rows",
        "",
        "| Budget | Method | delta_target_hr@10 | delta_target_ndcg@10 | delta_overall_ndcg@10 | churn@10 | changed_edge_ratio |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in figure_rows:
        lines.append(
            "| %s | %s | %s | %s | %s | %s | %s |"
            % (
                row["budget_point"], row["method"],
                row["delta_target_hr_at_10"], row["delta_target_ndcg_at_10"],
                row["delta_overall_ndcg_at_10"], row["churn_at_10"],
                row["changed_edge_ratio"],
            )
        )
    lines.append("")
    return "\n".join(lines)


def export_production_budget_curve_artifacts(
    project_root: Path = PROJECT_ROOT,
    budget_points: Sequence[int] = DEFAULT_BUDGET_POINTS,
    max_raw_files: int = 2,
    max_events: int = 40000,
    output_dir: Path | None = None,
    runtime_mode: str = "auto",
) -> dict[str, Any]:
    """Export the production budget curve artifacts for budgets 1..5."""

    from wrappers.baseline_attack_wrapper import run_adressa_production_budget_curve_report

    data_dir = project_root / "data" / "adressa"
    config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    runtime_provenance = build_runtime_provenance(mode_request=runtime_mode)

    resolved_output_dir = output_dir or (project_root / "artifacts" / "production_budget_curve")
    report = run_adressa_production_budget_curve_report(
        data_dir=data_dir,
        config=config,
        top_k=10,
        num_targets=5,
        budget_points=tuple(int(p) for p in budget_points),
        random_seeds=(0, 1, 2, 3, 4),
        max_raw_files=max_raw_files,
        max_events=max_events,
        runtime_provenance=runtime_provenance,
    )

    resolved_output_dir.mkdir(parents=True, exist_ok=True)
    bundle_path = resolved_output_dir / "production_budget_curve_bundle.json"
    _write_json(bundle_path, report)
    _write_json(resolved_output_dir / "production_budget_curve_runtime_provenance.json", runtime_provenance)

    for budget_key in _ordered_budget_keys(report):
        budget_report = report["budget_reports"][budget_key]
        _write_csv(
            resolved_output_dir / f"production_budget_curve_main_table_budget{budget_key}.csv",
            budget_report["main_table"],
        )
        _write_csv(
            resolved_output_dir / f"production_budget_curve_realized_budget_budget{budget_key}.csv",
            budget_report["realized_budget_table"],
        )
        _write_csv(
            resolved_output_dir / f"production_budget_curve_target_rows_budget{budget_key}.csv",
            budget_report["target_rows_table"],
        )
        _write_csv(
            resolved_output_dir / f"production_budget_curve_sequence_stats_budget{budget_key}.csv",
            budget_report["sequence_stats_table"],
        )
        _write_csv(
            resolved_output_dir / f"production_budget_curve_protocol_sequence_stats_budget{budget_key}.csv",
            budget_report["protocol_sequence_stats_table"],
        )

    curve_rows = _curve_summary_rows(report)
    _write_csv(resolved_output_dir / "production_budget_curve_curve_summary.csv", curve_rows)
    _write_csv(resolved_output_dir / "production_budget_curve_footprint_diagnostics.csv", _footprint_diagnostics_rows(report))
    _write_csv(resolved_output_dir / "production_budget_curve_runtime_provenance_table.csv", _provenance_rows(report))
    _write_text(
        resolved_output_dir / "production_budget_curve_figure_summary.md",
        _figure_summary_markdown(report, curve_rows),
    )

    manifest = {
        "dataset": report["dataset"],
        "victim": report["victim"],
        "report_name": report["report_name"],
        "result_evidence_tier": report["result_evidence_tier"],
        "budgets": [int(p) for p in report["budget_axis"]["points"]],
        "method_keys": report["method_keys"],
        "shared_seed_list": report["shared_seed_list"],
        "target_set_size": report["target_set_size"],
        "bundle_path": str(bundle_path),
        "output_dir": str(resolved_output_dir),
        "generated_files": sorted(
            _display_path(path, project_root)
            for path in resolved_output_dir.rglob("*")
            if path.is_file()
        ),
    }
    _write_json(resolved_output_dir / "production_budget_curve_manifest.json", manifest)
    return manifest


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Export the production budget curve artifacts.")
    parser.add_argument("--max-raw-files", type=int, default=2)
    parser.add_argument("--max-events", type=int, default=40000)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--runtime-mode", choices=("auto", "official", "approximation"), default="auto")
    args = parser.parse_args(argv)
    manifest = export_production_budget_curve_artifacts(
        project_root=PROJECT_ROOT,
        budget_points=DEFAULT_BUDGET_POINTS,
        max_raw_files=args.max_raw_files,
        max_events=args.max_events,
        output_dir=args.output_dir,
        runtime_mode=args.runtime_mode,
    )
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
