"""Export the first-victim diverse-support artifacts without touching frozen DDSP assets."""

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


def _write_budget_tables(prefix: str, report: Mapping[str, Any], output_dir: Path) -> list[str]:
    """Write one set of budget tables for the given report bundle."""

    generated: list[str] = []
    for budget_key, budget_report in report["budget_reports"].items():
        budget_point = int(budget_key)
        specs = (
            (f"{prefix}_main_table_budget{budget_point}.csv", budget_report["main_table"]),
            (f"{prefix}_realized_budget_budget{budget_point}.csv", budget_report["realized_budget_table"]),
            (f"{prefix}_target_rows_budget{budget_point}.csv", budget_report["target_rows_table"]),
        )
        for file_name, rows in specs:
            path = output_dir / file_name
            _write_csv(path, rows)
            generated.append(file_name)
        if budget_report.get("ours_only_table") is not None:
            file_name = f"{prefix}_ours_only_table_budget{budget_point}.csv"
            _write_csv(output_dir / file_name, budget_report["ours_only_table"])
            generated.append(file_name)
        if budget_report.get("protocol_sequence_stats_table") is not None:
            file_name = f"{prefix}_sequence_stats_budget{budget_point}.csv"
            _write_csv(output_dir / file_name, budget_report["protocol_sequence_stats_table"])
            generated.append(file_name)
    return generated


def export_first_victim_diverse_support_artifacts(
    project_root: Path = PROJECT_ROOT,
    main_budget_point: int = 2,
    supplementary_budget_point: int = 3,
    max_raw_files: int = 2,
    max_events: int = 40000,
    output_dir: Path | None = None,
    include_ddsp_greedy: bool = False,
    skip_expanded_comparison: bool = False,
) -> dict[str, Any]:
    """Export the new diverse-support artifact family in a separate namespace."""

    from experiments.export_first_victim_diverse_support_summary import export_first_victim_diverse_support_summary
    from wrappers.baseline_attack_wrapper import (
        run_adressa_first_victim_diverse_support_expanded_report,
        run_adressa_first_victim_diverse_support_ours_only_report,
    )

    data_dir = project_root / "data" / "adressa"
    config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    resolved_output_dir = output_dir or (project_root / "artifacts" / "first_victim_diverse_support")
    ours_only_output_dir = resolved_output_dir / "ours_only"
    expanded_output_dir = resolved_output_dir / "expanded_comparison"

    ours_only_report = run_adressa_first_victim_diverse_support_ours_only_report(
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
    ours_only_output_dir.mkdir(parents=True, exist_ok=True)
    ours_bundle_path = ours_only_output_dir / "first_victim_diverse_support_ours_only_bundle.json"
    _write_json(ours_bundle_path, ours_only_report)
    ours_generated = _write_budget_tables(
        prefix="first_victim_diverse_support_ours_only",
        report=ours_only_report,
        output_dir=ours_only_output_dir,
    )
    _write_json(
        ours_only_output_dir / "first_victim_diverse_support_replacement_gate.json",
        ours_only_report["replacement_gate"],
    )
    ours_generated.extend(
        [
            "first_victim_diverse_support_ours_only_bundle.json",
            "first_victim_diverse_support_replacement_gate.json",
        ]
    )

    ours_manifest = {
        "report_name": ours_only_report["report_name"],
        "main_budget_point": int(main_budget_point),
        "supplementary_budget_point": int(supplementary_budget_point),
        "replacement_gate_passed": bool(ours_only_report["replacement_gate"]["passed"]),
        "generated_files": sorted(ours_generated),
    }
    _write_json(ours_only_output_dir / "first_victim_diverse_support_ours_only_manifest.json", ours_manifest)
    ours_generated.append("first_victim_diverse_support_ours_only_manifest.json")
    summary_manifest = export_first_victim_diverse_support_summary(
        bundle_path=ours_bundle_path,
        output_dir=ours_only_output_dir,
    )
    ours_generated.extend(summary_manifest["generated_files"])

    expanded_manifest: dict[str, Any] | None = None
    if bool(ours_only_report["replacement_gate"]["passed"]) and not skip_expanded_comparison:
        expanded_report = run_adressa_first_victim_diverse_support_expanded_report(
            data_dir=data_dir,
            config=config,
            top_k=10,
            num_targets=5,
            main_budget_point=main_budget_point,
            supplementary_budget_point=supplementary_budget_point,
            random_seeds=(0, 1, 2, 3, 4),
            include_ddsp_greedy=include_ddsp_greedy,
            max_raw_files=max_raw_files,
            max_events=max_events,
        )
        expanded_output_dir.mkdir(parents=True, exist_ok=True)
        expanded_bundle_path = expanded_output_dir / "first_victim_diverse_support_expanded_bundle.json"
        _write_json(expanded_bundle_path, expanded_report)
        expanded_generated = _write_budget_tables(
            prefix="first_victim_diverse_support_expanded",
            report=expanded_report,
            output_dir=expanded_output_dir,
        )
        expanded_generated.append("first_victim_diverse_support_expanded_bundle.json")
        expanded_manifest = {
            "report_name": expanded_report["report_name"],
            "main_budget_point": int(main_budget_point),
            "supplementary_budget_point": int(supplementary_budget_point),
            "generated_files": sorted(expanded_generated),
        }
        _write_json(
            expanded_output_dir / "first_victim_diverse_support_expanded_manifest.json",
            expanded_manifest,
        )

    manifest = {
        "output_dir": str(resolved_output_dir),
        "ours_only_bundle_path": str(ours_bundle_path),
        "replacement_gate_passed": bool(ours_only_report["replacement_gate"]["passed"]),
        "expanded_comparison_generated": expanded_manifest is not None,
        "expanded_manifest_path": (
            str(expanded_output_dir / "first_victim_diverse_support_expanded_manifest.json")
            if expanded_manifest is not None
            else None
        ),
        "phase_status": {
            "phase_0_freeze_mainline": "satisfied",
            "phase_1_protocol_split": "satisfied",
            "phase_2_diverse_support_generator_and_rerank": "satisfied",
            "phase_3_ours_only_four_points": "satisfied_gate_failed",
            "phase_4_expanded_comparison": "skipped_gate_not_passed",
            "phase_5_ablation_switches": "config_switches_added_formal_ablation_not_run",
            "phase_6_graph_penetration": "not_started_missing_community_infra",
            "phase_7_stability": "not_applicable_headline_unchanged",
            "phase_8_export_schema_and_tests": "satisfied",
        },
        "generated_files": sorted(
            _display_path(path, project_root)
            for path in resolved_output_dir.rglob("*")
            if path.is_file()
        ),
    }
    _write_json(resolved_output_dir / "first_victim_diverse_support_manifest.json", manifest)
    return manifest


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Export the first-victim diverse-support artifact family.")
    parser.add_argument("--main-budget-point", type=int, default=2)
    parser.add_argument("--supplementary-budget-point", type=int, default=3)
    parser.add_argument("--max-raw-files", type=int, default=2)
    parser.add_argument("--max-events", type=int, default=40000)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--include-ddsp-greedy", action="store_true")
    parser.add_argument("--skip-expanded-comparison", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    parser = _build_parser()
    args = parser.parse_args(argv)
    manifest = export_first_victim_diverse_support_artifacts(
        project_root=PROJECT_ROOT,
        main_budget_point=args.main_budget_point,
        supplementary_budget_point=args.supplementary_budget_point,
        max_raw_files=args.max_raw_files,
        max_events=args.max_events,
        output_dir=args.output_dir,
        include_ddsp_greedy=args.include_ddsp_greedy,
        skip_expanded_comparison=args.skip_expanded_comparison,
    )
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
