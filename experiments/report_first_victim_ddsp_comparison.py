"""Export the first-victim DDSP comparison block for the frozen main report."""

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

from experiments.export_first_victim_ddsp_paper_summary import export_first_victim_ddsp_paper_summary
from experiments.first_victim_ddsp_runtime import assert_official_runtime, build_runtime_provenance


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


def export_first_victim_ddsp_comparison_artifacts(
    project_root: Path = PROJECT_ROOT,
    main_budget_point: int = 2,
    supplementary_budget_point: int = 3,
    max_raw_files: int = 2,
    max_events: int = 40000,
    output_dir: Path | None = None,
    runtime_mode: str = "auto",
    require_official: bool = False,
    generate_paper_ready_summary: bool | None = None,
    probe_local_runtime_candidates: bool = True,
) -> dict[str, Any]:
    """Export the frozen first-victim DDSP comparison block."""

    from wrappers.baseline_attack_wrapper import run_adressa_first_victim_ddsp_comparison_report

    data_dir = project_root / "data" / "adressa"
    config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    runtime_provenance = build_runtime_provenance(
        mode_request=runtime_mode,
        probe_local_candidates=probe_local_runtime_candidates,
    )
    if require_official or runtime_mode == "official":
        assert_official_runtime(runtime_provenance)

    resolved_output_dir = output_dir or (project_root / "artifacts" / "first_victim_ddsp_comparison")
    report = run_adressa_first_victim_ddsp_comparison_report(
        data_dir=data_dir,
        config=config,
        top_k=10,
        num_targets=5,
        main_budget_point=main_budget_point,
        supplementary_budget_point=supplementary_budget_point,
        random_seeds=(0, 1, 2, 3, 4),
        include_ddsp_lite=True,
        include_ddsp_greedy=True,
        max_raw_files=max_raw_files,
        max_events=max_events,
        runtime_provenance=runtime_provenance,
    )

    resolved_output_dir.mkdir(parents=True, exist_ok=True)
    main_key = str(main_budget_point)
    supplementary_key = str(supplementary_budget_point)
    main_report = dict(report["budget_reports"][main_key])
    supplementary_report = dict(report["budget_reports"][supplementary_key])

    bundle_path = resolved_output_dir / "first_victim_ddsp_bundle.json"
    provenance_path = resolved_output_dir / "first_victim_ddsp_runtime_provenance.json"
    _write_json(provenance_path, runtime_provenance)
    _write_json(bundle_path, report)
    _write_csv(resolved_output_dir / f"first_victim_ddsp_main_table_budget{main_budget_point}.csv", main_report["main_table"])
    _write_csv(
        resolved_output_dir / f"first_victim_ddsp_realized_budget_budget{main_budget_point}.csv",
        main_report["realized_budget_table"],
    )
    _write_csv(
        resolved_output_dir / f"first_victim_ddsp_target_rows_budget{main_budget_point}.csv",
        main_report["target_rows_table"],
    )
    _write_csv(
        resolved_output_dir / f"first_victim_ddsp_sequence_stats_budget{main_budget_point}.csv",
        main_report["sequence_stats_table"],
    )
    _write_csv(
        resolved_output_dir / f"first_victim_ddsp_main_table_budget{supplementary_budget_point}.csv",
        supplementary_report["main_table"],
    )
    _write_csv(
        resolved_output_dir / f"first_victim_ddsp_realized_budget_budget{supplementary_budget_point}.csv",
        supplementary_report["realized_budget_table"],
    )
    _write_csv(
        resolved_output_dir / f"first_victim_ddsp_target_rows_budget{supplementary_budget_point}.csv",
        supplementary_report["target_rows_table"],
    )
    _write_csv(
        resolved_output_dir / f"first_victim_ddsp_sequence_stats_budget{supplementary_budget_point}.csv",
        supplementary_report["sequence_stats_table"],
    )

    should_generate_paper_summary = (
        bool(report["official_full_ddsp_evidence"])
        if generate_paper_ready_summary is None
        else bool(generate_paper_ready_summary)
    )
    paper_summary_manifest: dict[str, Any] | None = None
    if should_generate_paper_summary:
        paper_summary_manifest = export_first_victim_ddsp_paper_summary(
            bundle_path=bundle_path,
            output_dir=resolved_output_dir,
            require_official=True,
        )

    manifest_path = resolved_output_dir / "first_victim_ddsp_manifest.json"
    manifest = {
        "default_ours_method_key": report["default_ours_method_key"],
        "comparison_label": report["comparison_label"],
        "result_evidence_tier": report["result_evidence_tier"],
        "official_full_ddsp_evidence": bool(report["official_full_ddsp_evidence"]),
        "runtime_mode": runtime_provenance["runtime_mode"],
        "python_version": runtime_provenance.get("python_version"),
        "torch_version": runtime_provenance.get("torch_version"),
        "cuda_available": runtime_provenance.get("cuda_available"),
        "device": runtime_provenance.get("device"),
        "main_budget_point": int(main_budget_point),
        "supplementary_budget_point": int(supplementary_budget_point),
        "output_dir": str(resolved_output_dir),
        "bundle_path": str(bundle_path),
        "runtime_provenance_file": str(provenance_path),
        "paper_ready_summary_generated": paper_summary_manifest is not None,
        "paper_ready_summary_manifest": (
            str(resolved_output_dir / "first_victim_ddsp_paper_ready_manifest.json")
            if paper_summary_manifest is not None
            else None
        ),
        "generated_files": sorted(
            {
                *(
                    _display_path(path, project_root)
                    for path in resolved_output_dir.iterdir()
                    if path.is_file()
                ),
                _display_path(manifest_path, project_root),
            }
        ),
    }
    _write_json(manifest_path, manifest)
    return manifest


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Export the first-victim DDSP comparison bundle and CSV assets.")
    parser.add_argument("--main-budget-point", type=int, default=2)
    parser.add_argument("--supplementary-budget-point", type=int, default=3)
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
        "--skip-paper-ready-summary",
        action="store_true",
        help="Skip the paper-ready summary export even when the run is official.",
    )
    parser.add_argument(
        "--no-probe-candidates",
        action="store_true",
        help="Skip probing alternative local interpreters in preflight provenance.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    parser = _build_parser()
    args = parser.parse_args(argv)
    manifest = export_first_victim_ddsp_comparison_artifacts(
        project_root=PROJECT_ROOT,
        main_budget_point=args.main_budget_point,
        supplementary_budget_point=args.supplementary_budget_point,
        max_raw_files=args.max_raw_files,
        max_events=args.max_events,
        output_dir=args.output_dir,
        runtime_mode=args.runtime_mode,
        require_official=args.require_official,
        generate_paper_ready_summary=None if not args.skip_paper_ready_summary else False,
        probe_local_runtime_candidates=not args.no_probe_candidates,
    )
    bundle_path = Path(manifest["bundle_path"])
    report = json.loads(bundle_path.read_text(encoding="utf-8"))
    runtime = dict(report["runtime_provenance"])
    print("Dataset: Adressa")
    print("Report:", report["comparison_label"])
    print("Runtime mode:", runtime["runtime_mode"])
    print("Python:", runtime.get("python_version"), runtime.get("python_executable"))
    print("Torch:", runtime.get("torch_version") or runtime.get("torch_error") or "unavailable")
    print("Device:", runtime.get("device"))
    print("Official evidence:", report["official_full_ddsp_evidence"])
    if runtime.get("fail_reasons"):
        print("Preflight fail reasons:", runtime["fail_reasons"])
    print("Fairness checks:", report["fairness_checks"])
    print("Artifacts:", json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
