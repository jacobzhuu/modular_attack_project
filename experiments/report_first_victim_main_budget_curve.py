"""Export the frozen main-victim budget-curve assets for budgets 1..5."""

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

from experiments.export_first_victim_main_budget_curve_summary import export_first_victim_main_budget_curve_summary
from experiments.first_victim_ddsp_runtime import assert_official_runtime, build_runtime_provenance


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


def _display_path(path: Path, project_root: Path = PROJECT_ROOT) -> str:
    try:
        return str(path.relative_to(project_root))
    except ValueError:
        return str(path)


def _ordered_budget_keys(bundle: Mapping[str, Any]) -> list[str]:
    return sorted(bundle["budget_reports"].keys(), key=int)


def _curve_summary_rows(bundle: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for budget_key in _ordered_budget_keys(bundle):
        report = bundle["budget_reports"][budget_key]
        for row in report["main_table"]:
            rows.append(
                {
                    "budget_point": int(budget_key),
                    "method": row["method"],
                    "attack_protocol": row.get("attack_protocol", "repeat_legacy"),
                    "delta_target_hr_at_10": row["delta_target_hr_at_10"],
                    "delta_target_ndcg_at_10": row["delta_target_ndcg_at_10"],
                    "delta_overall_ndcg_at_10": row["delta_overall_ndcg_at_10"],
                    "churn_at_10": row["churn_at_10"],
                    "changed_edge_ratio": row["changed_edge_ratio"],
                }
            )
    return rows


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


def _supplementary_diagnostics_rows(bundle: Mapping[str, Any]) -> list[dict[str, Any]]:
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


def export_first_victim_main_budget_curve_artifacts(
    project_root: Path = PROJECT_ROOT,
    budget_points: Sequence[int] = DEFAULT_BUDGET_POINTS,
    max_raw_files: int = 2,
    max_events: int = 40000,
    output_dir: Path | None = None,
    runtime_mode: str = "auto",
    require_official: bool = False,
    probe_local_runtime_candidates: bool = True,
    include_ddsp_lite: bool = False,
    generate_paper_summary: bool = True,
) -> dict[str, Any]:
    """Export the main-victim budget curve without changing the frozen mainline block."""

    from wrappers.baseline_attack_wrapper import run_adressa_first_victim_main_budget_curve_report

    data_dir = project_root / "data" / "adressa"
    config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    runtime_provenance = build_runtime_provenance(
        mode_request=runtime_mode,
        probe_local_candidates=probe_local_runtime_candidates,
    )
    if require_official or runtime_mode == "official":
        assert_official_runtime(runtime_provenance)

    resolved_output_dir = output_dir or (project_root / "artifacts" / "first_victim_main_budget_curve")
    report = run_adressa_first_victim_main_budget_curve_report(
        data_dir=data_dir,
        config=config,
        top_k=10,
        num_targets=5,
        budget_points=tuple(int(point) for point in budget_points),
        random_seeds=(0, 1, 2, 3, 4),
        include_ddsp_lite=include_ddsp_lite,
        max_raw_files=max_raw_files,
        max_events=max_events,
        runtime_provenance=runtime_provenance,
    )

    resolved_output_dir.mkdir(parents=True, exist_ok=True)
    bundle_path = resolved_output_dir / "first_victim_main_budget_curve_bundle.json"
    runtime_path = resolved_output_dir / "first_victim_main_budget_curve_runtime_provenance.json"
    _write_json(runtime_path, runtime_provenance)
    _write_json(bundle_path, report)

    for budget_key in _ordered_budget_keys(report):
        budget_report = report["budget_reports"][budget_key]
        _write_csv(
            resolved_output_dir / f"first_victim_main_budget_curve_main_table_budget{budget_key}.csv",
            budget_report["main_table"],
        )
        _write_csv(
            resolved_output_dir / f"first_victim_main_budget_curve_realized_budget_budget{budget_key}.csv",
            budget_report["realized_budget_table"],
        )
        _write_csv(
            resolved_output_dir / f"first_victim_main_budget_curve_target_rows_budget{budget_key}.csv",
            budget_report["target_rows_table"],
        )
        _write_csv(
            resolved_output_dir / f"first_victim_main_budget_curve_sequence_stats_budget{budget_key}.csv",
            budget_report["sequence_stats_table"],
        )
        _write_csv(
            resolved_output_dir / f"first_victim_main_budget_curve_protocol_sequence_stats_budget{budget_key}.csv",
            budget_report["protocol_sequence_stats_table"],
        )

    _write_csv(
        resolved_output_dir / "first_victim_main_budget_curve_curve_summary.csv",
        _curve_summary_rows(report),
    )
    _write_csv(
        resolved_output_dir / "first_victim_main_budget_curve_supplementary_diagnostics.csv",
        _supplementary_diagnostics_rows(report),
    )

    paper_summary_manifest: dict[str, Any] | None = None
    if generate_paper_summary:
        paper_summary_manifest = export_first_victim_main_budget_curve_summary(
            bundle_path=bundle_path,
            output_dir=resolved_output_dir,
        )

    manifest_path = resolved_output_dir / "first_victim_main_budget_curve_manifest.json"
    manifest = {
        "dataset": report["dataset"],
        "victim": report["victim"],
        "budgets": [int(point) for point in report["budget_axis"]["points"]],
        "method_keys": list(report["method_keys"]),
        "shared_seed_list": list(report["shared_seed_list"]),
        "result_evidence_tier": report["result_evidence_tier"],
        "official_full_ddsp_evidence": bool(report["official_full_ddsp_evidence"]),
        "runtime_mode": runtime_provenance["runtime_mode"],
        "runtime_provenance_file": str(runtime_path),
        "budget_alignment_note": report["budget_alignment_note"],
        "bundle_path": str(bundle_path),
        "paper_summary_generated": paper_summary_manifest is not None,
        "paper_summary_manifest": (
            str(resolved_output_dir / "first_victim_main_budget_curve_paper_assets_manifest.json")
            if paper_summary_manifest is not None
            else None
        ),
        "generated_files": sorted(
            _display_path(path, project_root)
            for path in resolved_output_dir.rglob("*")
            if path.is_file()
        ),
    }
    _write_json(manifest_path, manifest)
    return manifest


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Export the frozen first-victim main budget-curve artifacts.")
    parser.add_argument("--max-raw-files", type=int, default=2)
    parser.add_argument("--max-events", type=int, default=40000)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument(
        "--runtime-mode",
        choices=("auto", "official", "approximation"),
        default="auto",
        help="`official` requires torch-backed Python >= 3.10; `auto` falls back to approximation/smoke.",
    )
    parser.add_argument(
        "--require-official",
        action="store_true",
        help="Fail instead of falling back when official runtime conditions are not met.",
    )
    parser.add_argument(
        "--no-probe-candidates",
        action="store_true",
        help="Skip probing alternative local interpreters in preflight provenance.",
    )
    parser.add_argument(
        "--include-ddsp-lite",
        action="store_true",
        help="Also include DDSP-lite in the bundle and supplementary assets.",
    )
    parser.add_argument(
        "--skip-paper-summary",
        action="store_true",
        help="Skip paper-main-figure and supplementary-numeric exports.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    parser = _build_parser()
    args = parser.parse_args(argv)
    manifest = export_first_victim_main_budget_curve_artifacts(
        project_root=PROJECT_ROOT,
        budget_points=DEFAULT_BUDGET_POINTS,
        max_raw_files=args.max_raw_files,
        max_events=args.max_events,
        output_dir=args.output_dir,
        runtime_mode=args.runtime_mode,
        require_official=args.require_official,
        probe_local_runtime_candidates=not args.no_probe_candidates,
        include_ddsp_lite=args.include_ddsp_lite,
        generate_paper_summary=not args.skip_paper_summary,
    )
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
