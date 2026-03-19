"""Run GCE-GNN comparison experiment and export artifacts.

Pattern follows report_production_main_comparison.py.
Output dir: artifacts/gce_gnn_main_comparison/
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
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


def export_gce_gnn_main_comparison_artifacts(
    project_root: Path = PROJECT_ROOT,
    main_budget_point: int = 2,
    supplementary_budget_point: int = 3,
    max_raw_files: int = 2,
    max_events: int = 40000,
    output_dir: Path | None = None,
    random_seeds: Sequence[int] = (0, 1, 2, 3, 4),
    method_keys: Sequence[str] | None = None,
    gce_gnn_root: str | Path = "/home/zhuzy/projects/GCE-GNN",
    gce_gnn_config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Export the GCE-GNN main comparison tables."""

    from wrappers.baseline_attack_wrapper import run_gce_gnn_main_comparison

    data_dir = project_root / "data" / "adressa"
    config = json.loads(
        (project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8")
    )

    resolved_output_dir = output_dir or (project_root / "artifacts" / "gce_gnn_main_comparison")

    report = run_gce_gnn_main_comparison(
        data_dir=data_dir,
        config=config,
        top_k=10,
        num_targets=5,
        main_budget_point=main_budget_point,
        supplementary_budget_point=supplementary_budget_point,
        random_seeds=random_seeds,
        max_raw_files=max_raw_files,
        max_events=max_events,
        gce_gnn_root=gce_gnn_root,
        gce_gnn_config=gce_gnn_config,
        method_keys=method_keys,
    )

    resolved_output_dir.mkdir(parents=True, exist_ok=True)
    bundle_path = resolved_output_dir / "gce_gnn_main_comparison_bundle.json"
    _write_json(bundle_path, report)

    for budget_key in sorted(report["budget_reports"].keys(), key=int):
        budget_report = report["budget_reports"][budget_key]
        _write_csv(
            resolved_output_dir / f"gce_gnn_main_table_budget{budget_key}.csv",
            budget_report["main_table"],
        )

    manifest = {
        "dataset": report["dataset"],
        "victim_runtime": report["victim_runtime"],
        "report_name": report["report_name"],
        "evidence_tier": report["evidence_tier"],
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
    _write_json(resolved_output_dir / "gce_gnn_main_comparison_manifest.json", manifest)
    return manifest


def _parse_method_list(value: str) -> list[str]:
    return [m.strip() for m in value.split(",") if m.strip()]


def _parse_seed_list(value: str) -> list[int]:
    return [int(s.strip()) for s in value.split(",") if s.strip()]


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Export the GCE-GNN main comparison artifacts.")
    parser.add_argument("--budget", type=int, default=2, help="Main budget point")
    parser.add_argument("--supplementary-budget", type=int, default=3)
    parser.add_argument("--max-raw-files", type=int, default=2)
    parser.add_argument("--max-events", type=int, default=40000)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--seeds", type=str, default="0,1,2,3,4", help="Comma-separated seed list")
    parser.add_argument("--methods", type=str, default=None, help="Comma-separated method keys")
    parser.add_argument("--gce-gnn-root", type=Path, default=Path("/home/zhuzy/projects/GCE-GNN"))
    parser.add_argument("--gce-gnn-epoch", type=int, default=20)
    parser.add_argument("--gce-gnn-batch-size", type=int, default=100)
    parser.add_argument("--gce-gnn-patience", type=int, default=3)
    parser.add_argument(
        "--smoke", action="store_true",
        help="Smoke test mode: small data, few epochs, single seed",
    )
    args = parser.parse_args(argv)

    seeds = _parse_seed_list(args.seeds)
    methods = _parse_method_list(args.methods) if args.methods else None

    gce_cfg: dict[str, Any] = {
        "gce_gnn_epoch": args.gce_gnn_epoch,
        "gce_gnn_batch_size": args.gce_gnn_batch_size,
        "gce_gnn_patience": args.gce_gnn_patience,
    }

    if args.smoke:
        seeds = [0]
        gce_cfg["gce_gnn_epoch"] = 2
        gce_cfg["gce_gnn_batch_size"] = 16
        gce_cfg["gce_gnn_patience"] = 2
        if methods is None:
            methods = ["clean", "classic_covis", "ours_target_boost_high"]
        if args.max_events == 40000:
            args.max_events = 8000
        if args.max_raw_files == 2:
            args.max_raw_files = 1

    manifest = export_gce_gnn_main_comparison_artifacts(
        project_root=PROJECT_ROOT,
        main_budget_point=args.budget,
        supplementary_budget_point=args.supplementary_budget,
        max_raw_files=args.max_raw_files,
        max_events=args.max_events,
        output_dir=args.output_dir,
        random_seeds=seeds,
        method_keys=methods,
        gce_gnn_root=args.gce_gnn_root,
        gce_gnn_config=gce_cfg,
    )
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
