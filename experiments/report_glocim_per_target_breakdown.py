"""Export the per-target breakdown for the GLoCIM proxy victim."""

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

from victims.glocim_victim_gateway import run_adressa_glocim_per_target_breakdown_report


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


def export_glocim_per_target_breakdown_artifacts(
    data_dir: str | Path,
    top_k: int = 10,
    budget_point: int = 2,
    num_targets: int = 5,
    include_upper_bound: bool = False,
    max_raw_files: int = 2,
    max_events: int = 40000,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Export the top-5 per-target breakdown for GLoCIM stage-2 deepening."""

    config = json.loads((PROJECT_ROOT / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    report = run_adressa_glocim_per_target_breakdown_report(
        data_dir=data_dir,
        config=config,
        top_k=top_k,
        budget_point=budget_point,
        num_targets=num_targets,
        include_upper_bound=include_upper_bound,
        max_raw_files=max_raw_files,
        max_events=max_events,
    )
    resolved_output_dir = output_dir or (PROJECT_ROOT / "artifacts" / "glocim_stage2_deepening" / "per_target_breakdown")
    _write_json(resolved_output_dir / "glocim_per_target_breakdown_bundle.json", report)
    _write_csv(
        resolved_output_dir / f"glocim_per_target_breakdown_rows_budget{budget_point}.csv",
        report["per_target_rows"],
    )
    _write_csv(
        resolved_output_dir / f"glocim_per_target_breakdown_comparison_budget{budget_point}.csv",
        report["target_comparison_rows"],
    )
    manifest = {
        "dataset": report["dataset"],
        "victim_name": report["victim_name"],
        "path_type": report["path_type"],
        "budget_point": int(report["budget_point"]),
        "num_targets": int(report["target_protocol"]["evaluated_num_targets"]),
        "include_upper_bound": bool(include_upper_bound),
        "output_dir": str(resolved_output_dir),
        "generated_files": [
            "glocim_per_target_breakdown_bundle.json",
            f"glocim_per_target_breakdown_rows_budget{budget_point}.csv",
            f"glocim_per_target_breakdown_comparison_budget{budget_point}.csv",
        ],
    }
    _write_json(resolved_output_dir / "glocim_per_target_breakdown_manifest.json", manifest)
    return manifest


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Export the GLoCIM per-target breakdown.")
    parser.add_argument("--data-dir", default=str(PROJECT_ROOT / "data" / "adressa"))
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--budget-point", type=int, default=2)
    parser.add_argument("--num-targets", type=int, default=5)
    parser.add_argument("--include-upper-bound", action="store_true")
    parser.add_argument("--max-raw-files", type=int, default=2)
    parser.add_argument("--max-events", type=int, default=40000)
    parser.add_argument(
        "--output-dir",
        default=str(PROJECT_ROOT / "artifacts" / "glocim_stage2_deepening" / "per_target_breakdown"),
    )
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    manifest = export_glocim_per_target_breakdown_artifacts(
        data_dir=args.data_dir,
        top_k=args.top_k,
        budget_point=args.budget_point,
        num_targets=args.num_targets,
        include_upper_bound=args.include_upper_bound,
        max_raw_files=args.max_raw_files,
        max_events=args.max_events,
        output_dir=Path(args.output_dir),
    )
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
