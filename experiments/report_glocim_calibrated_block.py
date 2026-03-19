"""Export the calibrated GLoCIM second-victim block without extra sweeps."""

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

from victims.glocim_victim_gateway import run_adressa_glocim_calibrated_block_report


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


def export_glocim_calibrated_block_artifacts(
    data_dir: str | Path,
    top_k: int = 10,
    budget_point: int = 2,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_context_items: int = 5,
    num_neighbors: int = 6,
    strongest_num_targets: int = 1,
    top5_num_targets: int = 5,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Export calibrated strongest-target and top-5 comparison tables."""

    config = json.loads((PROJECT_ROOT / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    report = run_adressa_glocim_calibrated_block_report(
        data_dir=data_dir,
        config=config,
        top_k=top_k,
        budget_point=budget_point,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_context_items=max_context_items,
        num_neighbors=num_neighbors,
        strongest_num_targets=strongest_num_targets,
        top5_num_targets=top5_num_targets,
    )
    resolved_output_dir = output_dir or (PROJECT_ROOT / "artifacts" / "glocim_calibrated_block")
    strongest = report["strongest_target_report"]
    top5 = report["top5_report"]

    _write_json(resolved_output_dir / "glocim_calibrated_block_bundle.json", report)
    _write_csv(
        resolved_output_dir / f"glocim_calibrated_block_strongest_main_table_budget{budget_point}.csv",
        strongest["main_table"],
    )
    _write_csv(
        resolved_output_dir / f"glocim_calibrated_block_strongest_realized_budget_budget{budget_point}.csv",
        strongest["realized_budget_table"],
    )
    _write_csv(
        resolved_output_dir / f"glocim_calibrated_block_strongest_target_rows_budget{budget_point}.csv",
        strongest["target_results_table"],
    )
    _write_csv(
        resolved_output_dir / f"glocim_calibrated_block_top5_main_table_budget{budget_point}.csv",
        top5["main_table"],
    )
    _write_csv(
        resolved_output_dir / f"glocim_calibrated_block_top5_realized_budget_budget{budget_point}.csv",
        top5["realized_budget_table"],
    )
    _write_csv(
        resolved_output_dir / f"glocim_calibrated_block_top5_target_rows_budget{budget_point}.csv",
        top5["target_results_table"],
    )

    manifest = {
        "dataset": report["dataset"],
        "victim_name": report["victim_name"],
        "path_type": report["path_type"],
        "budget_point": int(report["budget_point"]),
        "calibrated_proxy_protocol": dict(report["calibrated_proxy_protocol"]),
        "output_dir": str(resolved_output_dir),
        "generated_files": [
            "glocim_calibrated_block_bundle.json",
            f"glocim_calibrated_block_strongest_main_table_budget{budget_point}.csv",
            f"glocim_calibrated_block_strongest_realized_budget_budget{budget_point}.csv",
            f"glocim_calibrated_block_strongest_target_rows_budget{budget_point}.csv",
            f"glocim_calibrated_block_top5_main_table_budget{budget_point}.csv",
            f"glocim_calibrated_block_top5_realized_budget_budget{budget_point}.csv",
            f"glocim_calibrated_block_top5_target_rows_budget{budget_point}.csv",
        ],
    }
    _write_json(resolved_output_dir / "glocim_calibrated_block_manifest.json", manifest)
    return manifest


def build_arg_parser() -> argparse.ArgumentParser:
    """Build the CLI parser for the calibrated second-victim block."""

    parser = argparse.ArgumentParser(description="Export the calibrated GLoCIM second-victim block.")
    parser.add_argument("--data-dir", default=str(PROJECT_ROOT / "data" / "adressa"))
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--budget-point", type=int, default=2)
    parser.add_argument("--max-raw-files", type=int, default=2)
    parser.add_argument("--max-events", type=int, default=40000)
    parser.add_argument("--max-context-items", type=int, default=5)
    parser.add_argument("--num-neighbors", type=int, default=6)
    parser.add_argument("--strongest-num-targets", type=int, default=1)
    parser.add_argument("--top5-num-targets", type=int, default=5)
    parser.add_argument(
        "--output-dir",
        default=str(PROJECT_ROOT / "artifacts" / "glocim_calibrated_block"),
    )
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    """Export the calibrated block and print one compact manifest."""

    parser = build_arg_parser()
    args = parser.parse_args(argv)
    manifest = export_glocim_calibrated_block_artifacts(
        data_dir=args.data_dir,
        top_k=args.top_k,
        budget_point=args.budget_point,
        max_raw_files=args.max_raw_files,
        max_events=args.max_events,
        max_context_items=args.max_context_items,
        num_neighbors=args.num_neighbors,
        strongest_num_targets=args.strongest_num_targets,
        top5_num_targets=args.top5_num_targets,
        output_dir=Path(args.output_dir),
    )
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
