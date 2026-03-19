"""Export the frozen first-victim formal one-factor ablation artifact family."""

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


def _display_path(path: Path, project_root: Path = PROJECT_ROOT) -> str:
    try:
        return str(path.relative_to(project_root))
    except ValueError:
        return str(path)


def _write_budget_tables(
    report: Mapping[str, Any],
    output_dir: Path,
    include_sequence_stats: bool,
) -> list[str]:
    generated: list[str] = []
    for budget_key, budget_report in report["budget_reports"].items():
        budget_point = int(budget_key)
        specs = (
            (f"first_victim_ablation_main_table_budget{budget_point}.csv", budget_report["main_table"]),
            (f"first_victim_ablation_realized_budget_budget{budget_point}.csv", budget_report["realized_budget_table"]),
            (f"first_victim_ablation_target_rows_budget{budget_point}.csv", budget_report["target_rows_table"]),
        )
        for file_name, rows in specs:
            _write_csv(output_dir / file_name, rows)
            generated.append(file_name)
        if include_sequence_stats:
            sequence_rows = budget_report.get("protocol_sequence_stats_table", budget_report.get("sequence_stats_table"))
            if sequence_rows is not None:
                file_name = f"first_victim_ablation_sequence_stats_budget{budget_point}.csv"
                _write_csv(output_dir / file_name, sequence_rows)
                generated.append(file_name)
    return generated


def export_first_victim_ablation_artifacts(
    project_root: Path = PROJECT_ROOT,
    main_budget_point: int = 2,
    supplementary_budget_point: int = 3,
    max_raw_files: int = 2,
    max_events: int = 40000,
    output_dir: Path | None = None,
    include_sequence_stats: bool = True,
) -> dict[str, Any]:
    """Export the first-victim formal one-factor ablation bundle and CSV assets."""

    from wrappers.baseline_attack_wrapper import run_adressa_first_victim_ablation_report

    data_dir = project_root / "data" / "adressa"
    config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    report = run_adressa_first_victim_ablation_report(
        data_dir=data_dir,
        config=config,
        top_k=10,
        num_targets=5,
        main_budget_point=main_budget_point,
        supplementary_budget_point=supplementary_budget_point,
        random_seeds=(0, 1, 2, 3, 4),
        max_raw_files=max_raw_files,
        max_events=max_events,
    )

    resolved_output_dir = output_dir or (project_root / "artifacts" / "first_victim_ablation")
    resolved_output_dir.mkdir(parents=True, exist_ok=True)
    bundle_path = resolved_output_dir / "first_victim_ablation_bundle.json"
    _write_json(bundle_path, report)
    generated_files = _write_budget_tables(
        report=report,
        output_dir=resolved_output_dir,
        include_sequence_stats=include_sequence_stats,
    )
    generated_files.append("first_victim_ablation_bundle.json")

    manifest_path = resolved_output_dir / "first_victim_ablation_manifest.json"
    manifest = {
        "report_name": report["report_name"],
        "default_ours_method_key": report["default_ours_method_key"],
        "ablation_method_keys": list(report["ablation_method_keys"]),
        "main_budget_point": int(main_budget_point),
        "supplementary_budget_point": int(supplementary_budget_point),
        "output_dir": str(resolved_output_dir),
        "bundle_path": str(bundle_path),
        "ablation_contract": report["ablation_contract"],
        "frozen_protocol": dict(report["frozen_protocol"]),
        "fairness_checks": dict(report["fairness_checks"]),
        "generated_files": sorted(
            {
                *(_display_path(path, project_root) for path in resolved_output_dir.iterdir() if path.is_file()),
                _display_path(manifest_path, project_root),
            }
        ),
    }
    _write_json(manifest_path, manifest)
    return manifest


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Export frozen first-victim formal one-factor ablation assets.")
    parser.add_argument("--main-budget-point", type=int, default=2)
    parser.add_argument("--supplementary-budget-point", type=int, default=3)
    parser.add_argument("--max-raw-files", type=int, default=2)
    parser.add_argument("--max-events", type=int, default=40000)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--skip-sequence-stats", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    parser = _build_parser()
    args = parser.parse_args(argv)
    manifest = export_first_victim_ablation_artifacts(
        project_root=PROJECT_ROOT,
        main_budget_point=args.main_budget_point,
        supplementary_budget_point=args.supplementary_budget_point,
        max_raw_files=args.max_raw_files,
        max_events=args.max_events,
        output_dir=args.output_dir,
        include_sequence_stats=not args.skip_sequence_stats,
    )
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
