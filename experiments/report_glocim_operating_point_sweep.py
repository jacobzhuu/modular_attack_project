"""Export the small repaired-Ours operating-point sweep on the GLoCIM proxy victim."""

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

from victims.glocim_victim_gateway import run_adressa_glocim_operating_point_sweep_report


def _write_json(path: Path, payload: Mapping[str, Any] | Sequence[Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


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


def export_glocim_operating_point_sweep_artifacts(
    data_dir: str | Path,
    top_k: int = 10,
    budget_point: int = 2,
    num_targets: int = 1,
    max_raw_files: int = 2,
    max_events: int = 40000,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Export the fixed-budget low/mid/high operating-point sweep."""

    config = json.loads((PROJECT_ROOT / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    report = run_adressa_glocim_operating_point_sweep_report(
        data_dir=data_dir,
        config=config,
        top_k=top_k,
        budget_point=budget_point,
        num_targets=num_targets,
        max_raw_files=max_raw_files,
        max_events=max_events,
    )
    resolved_output_dir = output_dir or (PROJECT_ROOT / "artifacts" / "glocim_stage2_deepening" / "operating_point_sweep")
    _write_json(resolved_output_dir / "glocim_operating_point_sweep_bundle.json", report)
    _write_csv(
        resolved_output_dir / f"glocim_operating_point_sweep_main_table_budget{budget_point}.csv",
        report["main_table"],
    )
    _write_csv(
        resolved_output_dir / f"glocim_operating_point_sweep_realized_budget_budget{budget_point}.csv",
        report["realized_budget_table"],
    )
    _write_csv(
        resolved_output_dir / f"glocim_operating_point_sweep_target_rows_budget{budget_point}.csv",
        report["target_results_table"],
    )
    manifest = {
        "dataset": report["dataset"],
        "victim_name": report["victim_name"],
        "path_type": report["path_type"],
        "budget_point": int(report["budget_point"]),
        "output_dir": str(resolved_output_dir),
        "generated_files": [
            "glocim_operating_point_sweep_bundle.json",
            f"glocim_operating_point_sweep_main_table_budget{budget_point}.csv",
            f"glocim_operating_point_sweep_realized_budget_budget{budget_point}.csv",
            f"glocim_operating_point_sweep_target_rows_budget{budget_point}.csv",
        ],
    }
    _write_json(resolved_output_dir / "glocim_operating_point_sweep_manifest.json", manifest)
    return manifest


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Export the GLoCIM operating-point sweep.")
    parser.add_argument("--data-dir", default=str(PROJECT_ROOT / "data" / "adressa"))
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--budget-point", type=int, default=2)
    parser.add_argument("--num-targets", type=int, default=1)
    parser.add_argument("--max-raw-files", type=int, default=2)
    parser.add_argument("--max-events", type=int, default=40000)
    parser.add_argument(
        "--output-dir",
        default=str(PROJECT_ROOT / "artifacts" / "glocim_stage2_deepening" / "operating_point_sweep"),
    )
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    manifest = export_glocim_operating_point_sweep_artifacts(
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
