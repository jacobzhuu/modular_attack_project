"""Prepare the stage-2 fixed-point comparison for the GLoCIM proxy victim."""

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

from victims.glocim_victim_gateway import run_adressa_glocim_stage2_fixedpoint_report


def _write_json(path: Path, payload: Mapping[str, Any] | Sequence[Any]) -> None:
    """Write one JSON artifact with stable formatting."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    """Write one CSV artifact with stable field ordering."""

    normalized = [dict(row) for row in rows]
    path.parent.mkdir(parents=True, exist_ok=True)
    if not normalized:
        path.write_text("", encoding="utf-8")
        return
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in normalized:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in normalized:
            writer.writerow(row)


def export_glocim_stage2_fixedpoint_artifacts(
    data_dir: str | Path,
    top_k: int = 10,
    budget_point: int = 2,
    num_targets: int = 1,
    max_raw_files: int = 2,
    max_events: int = 40000,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Export the stage-2 fixed-point comparison artifacts without extra sweeps."""

    config = json.loads((PROJECT_ROOT / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    report = run_adressa_glocim_stage2_fixedpoint_report(
        data_dir=data_dir,
        config=config,
        top_k=top_k,
        budget_point=budget_point,
        num_targets=num_targets,
        max_raw_files=max_raw_files,
        max_events=max_events,
    )
    resolved_output_dir = output_dir or (PROJECT_ROOT / "artifacts" / "glocim_stage2")
    _write_json(resolved_output_dir / "glocim_stage2_fixedpoint_bundle.json", report)
    _write_csv(
        resolved_output_dir / f"glocim_stage2_fixedpoint_main_table_budget{budget_point}.csv",
        report["main_table"],
    )
    _write_csv(
        resolved_output_dir / f"glocim_stage2_fixedpoint_realized_budget_budget{budget_point}.csv",
        report["realized_budget_table"],
    )
    _write_csv(
        resolved_output_dir / f"glocim_stage2_fixedpoint_target_rows_budget{budget_point}.csv",
        report["target_results_table"],
    )
    manifest = {
        "dataset": report["dataset"],
        "victim_name": report["victim_name"],
        "path_type": report["path_type"],
        "default_ours_method_key": report["default_ours_method_key"],
        "budget_point": int(report["budget_point"]),
        "num_targets": int(report["target_protocol"]["evaluated_num_targets"]),
        "output_dir": str(resolved_output_dir),
        "generated_files": [
            f"glocim_stage2_fixedpoint_bundle.json",
            f"glocim_stage2_fixedpoint_main_table_budget{budget_point}.csv",
            f"glocim_stage2_fixedpoint_realized_budget_budget{budget_point}.csv",
            f"glocim_stage2_fixedpoint_target_rows_budget{budget_point}.csv",
        ],
    }
    _write_json(resolved_output_dir / "glocim_stage2_fixedpoint_manifest.json", manifest)
    return manifest


def build_arg_parser() -> argparse.ArgumentParser:
    """Build the CLI parser for the stage-2 fixed-point report."""

    parser = argparse.ArgumentParser(description="Export the stage-2 GLoCIM fixed-point comparison.")
    parser.add_argument(
        "--data-dir",
        default=str(PROJECT_ROOT / "data" / "adressa"),
        help="Adressa data directory under the current project layout.",
    )
    parser.add_argument("--top-k", type=int, default=10, help="Top-K used by the victim evaluation.")
    parser.add_argument("--budget-point", type=int, default=2, help="Fixed budget point. Stage 2 defaults to 2.")
    parser.add_argument(
        "--num-targets",
        type=int,
        default=1,
        help="Target count. Stage 2 defaults to strongest-target only; top-N is optional.",
    )
    parser.add_argument("--max-raw-files", type=int, default=2, help="Cap the scanned raw Adressa files.")
    parser.add_argument("--max-events", type=int, default=40000, help="Cap the scanned raw Adressa events.")
    parser.add_argument(
        "--output-dir",
        default=str(PROJECT_ROOT / "artifacts" / "glocim_stage2"),
        help="Artifact directory for the stage-2 fixed-point outputs.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    """Export the stage-2 fixed-point report and print one compact manifest."""

    parser = build_arg_parser()
    args = parser.parse_args(argv)
    manifest = export_glocim_stage2_fixedpoint_artifacts(
        data_dir=args.data_dir,
        top_k=args.top_k,
        budget_point=args.budget_point,
        num_targets=args.num_targets,
        max_raw_files=args.max_raw_files,
        max_events=args.max_events,
        output_dir=Path(args.output_dir),
    )
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
