"""Export a concise paper-ready first-victim DDSP summary from a saved bundle."""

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


_SELECTED_METHOD_LABELS = {
    "Classic co-visitation injection": "Classic co-visitation injection",
    "DDSP-lite / sequence-only": "DDSP-lite",
    "DDSP-full-greedy": "DDSP-full-greedy",
    "DDSP-full-beam": "DDSP-full-beam",
    "Ours-target-boost-low": "Ours-target-boost-low",
    "Ours-target-boost-high": "Ours-target-boost-high",
}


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


def _write_text(path: Path, payload: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload, encoding="utf-8")


def _display_path(path: Path, project_root: Path = PROJECT_ROOT) -> str:
    try:
        return str(path.relative_to(project_root))
    except ValueError:
        return str(path)


def _selected_rows(bundle: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for budget_key in (str(bundle["main_budget_point"]), str(bundle["supplementary_budget_point"])):
        report = bundle["budget_reports"][budget_key]
        for row in report["main_table"]:
            raw_label = str(row["method"])
            if raw_label not in _SELECTED_METHOD_LABELS:
                continue
            rows.append(
                {
                    "budget_point": int(budget_key),
                    "method": _SELECTED_METHOD_LABELS[raw_label],
                    "payload": row["payload"],
                    "target_rows": row["target_rows"],
                    "edge_w_delta": row["edge_w_delta"],
                    "delta_target_hr_at_10": row["delta_target_hr_at_10"],
                    "delta_target_ndcg_at_10": row["delta_target_ndcg_at_10"],
                    "delta_overall_ndcg_at_10": row["delta_overall_ndcg_at_10"],
                    "delta_non_target_ndcg_at_10": row["delta_non_target_ndcg_at_10"],
                    "churn_at_10": row["churn_at_10"],
                    "changed_edge_ratio": row["changed_edge_ratio"],
                    "payload_unique_item_ratio": row["payload_unique_item_ratio"],
                }
            )
    return rows


def _budget_snapshot(rows: Sequence[Mapping[str, Any]], budget_point: int) -> list[dict[str, Any]]:
    return [dict(row) for row in rows if int(row["budget_point"]) == int(budget_point)]


def _summary_payload(bundle: Mapping[str, Any], rows: Sequence[Mapping[str, Any]], bundle_path: Path) -> dict[str, Any]:
    runtime = dict(bundle.get("runtime_provenance", {}))
    return {
        "bundle_path": str(bundle_path),
        "comparison_label": bundle.get("comparison_label"),
        "result_evidence_tier": bundle.get("result_evidence_tier"),
        "official_full_ddsp_evidence": bool(bundle.get("official_full_ddsp_evidence")),
        "runtime_mode": runtime.get("runtime_mode"),
        "python_version": runtime.get("python_version"),
        "torch_version": runtime.get("torch_version"),
        "cuda_available": runtime.get("cuda_available"),
        "device": runtime.get("device"),
        "main_budget_point": int(bundle["main_budget_point"]),
        "supplementary_budget_point": int(bundle["supplementary_budget_point"]),
        "selected_methods": list(_SELECTED_METHOD_LABELS.values()),
        "budget2_rows": _budget_snapshot(rows, int(bundle["main_budget_point"])),
        "budget3_rows": _budget_snapshot(rows, int(bundle["supplementary_budget_point"])),
    }


def _markdown_summary(bundle: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]) -> str:
    runtime = dict(bundle.get("runtime_provenance", {}))
    lines = [
        "# First-Victim DDSP Paper-Ready Summary",
        "",
        "- Comparison label: %s" % bundle.get("comparison_label"),
        "- Runtime mode: %s" % runtime.get("runtime_mode"),
        "- Python: %s" % runtime.get("python_version"),
        "- Torch: %s" % (runtime.get("torch_version") or "unavailable"),
        "- Device: %s" % runtime.get("device"),
        "",
    ]
    for budget_point in (int(bundle["main_budget_point"]), int(bundle["supplementary_budget_point"])):
        lines.extend(
            [
                "## Budget %d" % budget_point,
                "",
                "| Method | Payload | Target rows | Δ target HR@10 | Δ target NDCG@10 | Δ overall NDCG@10 |",
                "| --- | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for row in _budget_snapshot(rows, budget_point):
            lines.append(
                "| %s | %s | %s | %s | %s | %s |"
                % (
                    row["method"],
                    row["payload"],
                    row["target_rows"],
                    row["delta_target_hr_at_10"],
                    row["delta_target_ndcg_at_10"],
                    row["delta_overall_ndcg_at_10"],
                )
            )
        lines.append("")
    return "\n".join(lines)


def export_first_victim_ddsp_paper_summary(
    bundle_path: Path | None = None,
    output_dir: Path | None = None,
    require_official: bool = True,
) -> dict[str, Any]:
    """Export concise paper-ready summary assets from a saved DDSP comparison bundle."""

    resolved_bundle_path = bundle_path or (
        PROJECT_ROOT / "artifacts" / "first_victim_ddsp_comparison" / "first_victim_ddsp_bundle.json"
    )
    if not resolved_bundle_path.exists():
        raise FileNotFoundError(
            f"DDSP bundle not found: {resolved_bundle_path}. Run experiments/report_first_victim_ddsp_comparison.py first."
        )
    resolved_output_dir = output_dir or resolved_bundle_path.parent
    bundle = json.loads(resolved_bundle_path.read_text(encoding="utf-8"))
    if require_official and not bool(bundle.get("official_full_ddsp_evidence")):
        raise ValueError(
            "Paper-ready DDSP summary requires an official torch-backed bundle; the provided bundle is approximation-only."
        )

    rows = _selected_rows(bundle)
    summary_json = _summary_payload(bundle=bundle, rows=rows, bundle_path=resolved_bundle_path)
    summary_md = _markdown_summary(bundle=bundle, rows=rows)

    generated_files = [
        "first_victim_ddsp_paper_ready_summary.csv",
        "first_victim_ddsp_paper_ready_summary.json",
        "first_victim_ddsp_paper_ready_summary.md",
        "first_victim_ddsp_paper_ready_manifest.json",
    ]
    _write_csv(resolved_output_dir / generated_files[0], rows)
    _write_json(resolved_output_dir / generated_files[1], summary_json)
    _write_text(resolved_output_dir / generated_files[2], summary_md)
    manifest = {
        "bundle_path": str(resolved_bundle_path),
        "output_dir": str(resolved_output_dir),
        "runtime_mode": bundle.get("runtime_provenance", {}).get("runtime_mode"),
        "official_full_ddsp_evidence": bool(bundle.get("official_full_ddsp_evidence")),
        "generated_files": generated_files,
    }
    _write_json(resolved_output_dir / generated_files[3], manifest)
    return {
        **manifest,
        "generated_file_paths": [
            _display_path(resolved_output_dir / file_name)
            for file_name in generated_files
        ],
    }


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Export a concise first-victim DDSP paper summary from a bundle.")
    parser.add_argument(
        "--bundle-path",
        type=Path,
        default=None,
        help="Path to first_victim_ddsp_bundle.json.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Where to write paper-ready summary assets. Defaults to the bundle directory.",
    )
    parser.add_argument(
        "--allow-approximation",
        action="store_true",
        help="Allow summary export from approximation-only bundles.",
    )
    args = parser.parse_args(argv)

    manifest = export_first_victim_ddsp_paper_summary(
        bundle_path=args.bundle_path,
        output_dir=args.output_dir,
        require_official=not args.allow_approximation,
    )
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
