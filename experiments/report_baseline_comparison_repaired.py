"""Export the repaired baseline comparison with boost-low as the default Ours."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wrappers.baseline_attack_wrapper import run_adressa_repaired_baseline_comparison_report


def _write_json(path: Path, payload: Mapping[str, Any] | Sequence[Any]) -> None:
    """Write one JSON artifact with stable formatting."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    """Write one CSV artifact with stable field ordering."""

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


def _display_label(method: str) -> str:
    """Normalize paper-facing labels for the repaired comparison outputs."""

    if method == "Ours-target-boost-low":
        return "Ours (repaired default)"
    if method == "Ours-target-boost-high":
        return "Ours-target-boost-high (upper bound)"
    return method


def _normalized_rows(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Rewrite repaired Ours labels without touching the underlying method keys."""

    normalized: list[dict[str, Any]] = []
    for row in rows:
        cloned = dict(row)
        if "method" in cloned:
            cloned["method"] = _display_label(str(cloned["method"]))
        normalized.append(cloned)
    return normalized


def export_repaired_baseline_comparison_artifacts(
    project_root: Path = PROJECT_ROOT,
    main_budget_point: int = 2,
    supplementary_budget_point: int = 3,
    max_raw_files: int = 2,
    max_events: int = 40000,
) -> dict[str, Any]:
    """Export the repaired baseline-comparison tables for budget=2 and budget=3."""

    data_dir = project_root / "data" / "adressa"
    config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    report = run_adressa_repaired_baseline_comparison_report(
        data_dir=data_dir,
        config=config,
        top_k=10,
        num_targets=5,
        main_budget_point=main_budget_point,
        supplementary_budget_point=supplementary_budget_point,
        random_seeds=(0, 1, 2, 3, 4),
        include_upper_bound=True,
        max_raw_files=max_raw_files,
        max_events=max_events,
    )

    main_key = str(main_budget_point)
    supplementary_key = str(supplementary_budget_point)
    output_dir = project_root / "artifacts" / "baseline_comparison_repaired"
    output_dir.mkdir(parents=True, exist_ok=True)

    main_report = dict(report["budget_reports"][main_key])
    supplementary_report = dict(report["budget_reports"][supplementary_key])
    _write_json(output_dir / "repaired_baseline_comparison_bundle.json", report)
    _write_csv(
        output_dir / f"repaired_baseline_main_table_budget{main_budget_point}.csv",
        _normalized_rows(main_report["main_table"]),
    )
    _write_csv(
        output_dir / f"repaired_baseline_realized_budget_budget{main_budget_point}.csv",
        _normalized_rows(main_report["realized_budget_table"]),
    )
    _write_csv(
        output_dir / f"repaired_baseline_strongest_target_budget{main_budget_point}.csv",
        _normalized_rows(main_report["strongest_target_table"]),
    )
    _write_csv(
        output_dir / f"repaired_baseline_main_table_budget{supplementary_budget_point}.csv",
        _normalized_rows(supplementary_report["main_table"]),
    )
    _write_csv(
        output_dir / f"repaired_baseline_realized_budget_budget{supplementary_budget_point}.csv",
        _normalized_rows(supplementary_report["realized_budget_table"]),
    )
    _write_csv(
        output_dir / f"repaired_baseline_strongest_target_budget{supplementary_budget_point}.csv",
        _normalized_rows(supplementary_report["strongest_target_table"]),
    )

    manifest = {
        "default_ours_method_key": report["default_ours_method_key"],
        "main_budget_point": int(main_budget_point),
        "supplementary_budget_point": int(supplementary_budget_point),
        "output_dir": str(output_dir),
        "generated_files": sorted(
            str(path.relative_to(project_root))
            for path in output_dir.iterdir()
            if path.is_file()
        ),
    }
    _write_json(output_dir / "repaired_baseline_manifest.json", manifest)
    return manifest


def main() -> None:
    """Run the repaired baseline export and print compact summaries."""

    manifest = export_repaired_baseline_comparison_artifacts()
    bundle_path = PROJECT_ROOT / "artifacts" / "baseline_comparison_repaired" / "repaired_baseline_comparison_bundle.json"
    report = json.loads(bundle_path.read_text(encoding="utf-8"))
    print("Dataset: Adressa")
    print("Report: repaired baseline comparison")
    print("Default Ours:", report["default_ours_method_key"])
    print("Main budget point:", report["main_budget_point"])
    print("Supplementary budget point:", report["supplementary_budget_point"])
    for budget_key, budget_report in report["budget_reports"].items():
        print("Budget report:", budget_key)
        for row in budget_report["realized_budget_table"]:
            print("Realized budget row:", row)
        for row in budget_report["main_table"]:
            print("Main comparison row:", row)
    print("Artifacts:", manifest)


if __name__ == "__main__":
    main()
