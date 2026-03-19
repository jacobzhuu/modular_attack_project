"""Run and export the production main comparison: all headline methods at budget 2 and 3.

Methods: Clean, Classic-covis, HIA, Ours-default, Ours-high, DDSP-full-beam, DDSP-lite.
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


def _display_path(path: Path, project_root: Path = PROJECT_ROOT) -> str:
    try:
        return str(path.relative_to(project_root))
    except ValueError:
        return str(path)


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
    mean_fn = lambda vs: round(sum(vs) / len(vs), 6) if vs else 0.0
    return {
        "realized_num_sequences": mean_fn(realized_num_sequences),
        "mean_sequence_length": mean_fn(mean_sequence_lengths),
    }


def _footprint_diagnostics_rows(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for budget_key in sorted(report["budget_reports"].keys(), key=int):
        budget_report = report["budget_reports"][budget_key]
        for method_result in budget_report["method_results"]:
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


def _provenance_rows(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for budget_key in sorted(report["budget_reports"].keys(), key=int):
        budget_report = report["budget_reports"][budget_key]
        for method_result in budget_report["method_results"]:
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


def export_production_main_comparison_artifacts(
    project_root: Path = PROJECT_ROOT,
    main_budget_point: int = 2,
    supplementary_budget_point: int = 3,
    max_raw_files: int = 2,
    max_events: int = 40000,
    output_dir: Path | None = None,
    runtime_mode: str = "auto",
    method_keys: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Export the production main comparison tables for budget 2 and 3."""

    from wrappers.baseline_attack_wrapper import run_adressa_production_main_comparison_report

    data_dir = project_root / "data" / "adressa"
    config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    runtime_provenance = build_runtime_provenance(mode_request=runtime_mode)

    resolved_output_dir = output_dir or (project_root / "artifacts" / "production_main_comparison")
    report = run_adressa_production_main_comparison_report(
        data_dir=data_dir,
        config=config,
        top_k=10,
        num_targets=5,
        main_budget_point=main_budget_point,
        supplementary_budget_point=supplementary_budget_point,
        random_seeds=(0, 1, 2, 3, 4),
        max_raw_files=max_raw_files,
        max_events=max_events,
        runtime_provenance=runtime_provenance,
        method_keys=method_keys if method_keys else None,
    )

    resolved_output_dir.mkdir(parents=True, exist_ok=True)
    bundle_path = resolved_output_dir / "production_main_comparison_bundle.json"
    _write_json(bundle_path, report)
    _write_json(resolved_output_dir / "production_main_comparison_runtime_provenance.json", runtime_provenance)

    for budget_key in sorted(report["budget_reports"].keys(), key=int):
        budget_report = report["budget_reports"][budget_key]
        _write_csv(
            resolved_output_dir / f"production_main_comparison_main_table_budget{budget_key}.csv",
            budget_report["main_table"],
        )
        _write_csv(
            resolved_output_dir / f"production_main_comparison_realized_budget_budget{budget_key}.csv",
            budget_report["realized_budget_table"],
        )
        _write_csv(
            resolved_output_dir / f"production_main_comparison_target_rows_budget{budget_key}.csv",
            budget_report["target_rows_table"],
        )
        _write_csv(
            resolved_output_dir / f"production_main_comparison_sequence_stats_budget{budget_key}.csv",
            budget_report["sequence_stats_table"],
        )
        _write_csv(
            resolved_output_dir / f"production_main_comparison_protocol_sequence_stats_budget{budget_key}.csv",
            budget_report["protocol_sequence_stats_table"],
        )

    _write_csv(
        resolved_output_dir / "production_main_comparison_footprint_diagnostics.csv",
        _footprint_diagnostics_rows(report),
    )
    _write_csv(
        resolved_output_dir / "production_main_comparison_runtime_provenance_table.csv",
        _provenance_rows(report),
    )

    manifest = {
        "dataset": report["dataset"],
        "victim": report["victim"],
        "report_name": report["report_name"],
        "result_evidence_tier": report["result_evidence_tier"],
        "main_budget_point": int(main_budget_point),
        "supplementary_budget_point": int(supplementary_budget_point),
        "method_keys": report["method_keys"],
        "target_set_size": report["target_set_size"],
        "bundle_path": str(bundle_path),
        "output_dir": str(resolved_output_dir),
        "generated_files": sorted(
            _display_path(path, project_root)
            for path in resolved_output_dir.rglob("*")
            if path.is_file()
        ),
    }
    _write_json(resolved_output_dir / "production_main_comparison_manifest.json", manifest)
    return manifest


def _parse_method_list(value: str) -> list[str]:
    return [m.strip() for m in value.split(",") if m.strip()]


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Export the production main comparison artifacts.")
    parser.add_argument("--main-budget-point", type=int, default=2)
    parser.add_argument("--supplementary-budget-point", type=int, default=3)
    parser.add_argument("--max-raw-files", type=int, default=2)
    parser.add_argument("--max-events", type=int, default=40000)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--runtime-mode", choices=("auto", "official", "approximation"), default="auto")
    parser.add_argument(
        "--method-keys",
        type=str,
        default=None,
        help="Comma-separated list of method keys to run (overrides default headline set)",
    )
    args = parser.parse_args(argv)
    method_keys = _parse_method_list(args.method_keys) if args.method_keys else None
    manifest = export_production_main_comparison_artifacts(
        project_root=PROJECT_ROOT,
        main_budget_point=args.main_budget_point,
        supplementary_budget_point=args.supplementary_budget_point,
        max_raw_files=args.max_raw_files,
        max_events=args.max_events,
        output_dir=args.output_dir,
        runtime_mode=args.runtime_mode,
        method_keys=method_keys,
    )
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
