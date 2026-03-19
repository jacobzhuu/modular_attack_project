"""Export paper-ready summary tables from an existing GCE-GNN comparison bundle.

Pattern follows export_repaired_baseline_paper_tables.py.
"""

from __future__ import annotations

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


def _write_markdown_table(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    """Write a Markdown-formatted table."""
    if not rows:
        path.write_text("(no data)\n", encoding="utf-8")
        return
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)

    lines: list[str] = []
    lines.append("| " + " | ".join(fieldnames) + " |")
    lines.append("| " + " | ".join("---" for _ in fieldnames) + " |")
    for row in rows:
        values = [str(row.get(f, "")) for f in fieldnames]
        lines.append("| " + " | ".join(values) + " |")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def export_gce_gnn_main_comparison_summary(
    bundle_path: Path | None = None,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Export paper-ready summary tables from the GCE-GNN comparison bundle."""

    resolved_bundle_path = bundle_path or (
        PROJECT_ROOT / "artifacts" / "gce_gnn_main_comparison" / "gce_gnn_main_comparison_bundle.json"
    )
    resolved_output_dir = output_dir or (PROJECT_ROOT / "artifacts" / "gce_gnn_main_comparison")

    if not resolved_bundle_path.exists():
        raise FileNotFoundError(
            f"GCE-GNN comparison bundle not found: {resolved_bundle_path}. "
            "Run experiments/report_gce_gnn_main_comparison.py first."
        )

    bundle = json.loads(resolved_bundle_path.read_text(encoding="utf-8"))

    # Global seed info from the bundle
    bundle_victim_seed = bundle.get("victim_seed", "N/A")
    bundle_attack_seeds = bundle.get("attack_seeds", [])

    # Build summary rows across all budget points
    summary_rows: list[dict[str, Any]] = []
    for budget_key in sorted(bundle["budget_reports"].keys(), key=int):
        budget_report = bundle["budget_reports"][budget_key]
        for method_result in budget_report.get("method_results", []):
            summary = method_result.get("summary", {})
            target_test_case_count = summary.get("target_test_case_count", 0)

            row: dict[str, Any] = {
                "victim_runtime": "gce_gnn",
                "evidence_tier": "stronger_victim_extension",
                "graph_source": "production_graph_assets",
                "glocim_dependency": False,
                "attack_seed": summary.get("attack_seeds", bundle_attack_seeds),
                "victim_seed": summary.get("victim_seed", bundle_victim_seed),
                "budget_point": int(budget_key),
                "method": method_result.get("method_label", method_result.get("method_key")),
                "method_key": method_result.get("method_key"),
                "overall_recall_at_20": summary.get("clean_recall_at_20", 0),
                "overall_mrr_at_20": summary.get("clean_mrr_at_20", 0),
                "attacked_recall_at_20": summary.get("attacked_recall_at_20", 0),
                "attacked_mrr_at_20": summary.get("attacked_mrr_at_20", 0),
                "delta_recall_at_20": summary.get("delta_recall_at_20", 0),
                "delta_mrr_at_20": summary.get("delta_mrr_at_20", 0),
                "target_hr_at_10": summary.get("clean_target_hr_at_10", 0),
                "attacked_target_hr_at_10": summary.get("attacked_target_hr_at_10", 0),
                "delta_target_hr_at_10": summary.get("delta_target_hr_at_10", 0),
                "target_hr_at_20": summary.get("clean_target_hr_at_20", 0),
                "attacked_target_hr_at_20": summary.get("attacked_target_hr_at_20", 0),
                "delta_target_hr_at_20": summary.get("delta_target_hr_at_20", 0),
                "target_mrr_at_20": summary.get("clean_target_mrr_at_20", 0),
                "attacked_target_mrr_at_20": summary.get("attacked_target_mrr_at_20", 0),
                "delta_target_mrr_at_20": summary.get("delta_target_mrr_at_20", 0),
                "target_ndcg_at_10": summary.get("clean_target_ndcg_at_10", 0),
                "attacked_target_ndcg_at_10": summary.get("attacked_target_ndcg_at_10", 0),
                "delta_target_ndcg_at_10": summary.get("delta_target_ndcg_at_10", 0),
                "target_test_case_count": target_test_case_count,
            }
            summary_rows.append(row)

    _write_csv(resolved_output_dir / "gce_gnn_summary.csv", summary_rows)
    _write_markdown_table(resolved_output_dir / "gce_gnn_summary.md", summary_rows)

    manifest = {
        "bundle_path": str(resolved_bundle_path),
        "output_dir": str(resolved_output_dir),
        "generated_files": [
            "gce_gnn_summary.csv",
            "gce_gnn_summary.md",
        ],
        "num_rows": len(summary_rows),
    }
    _write_json(resolved_output_dir / "gce_gnn_summary_manifest.json", manifest)
    return manifest


def main() -> None:
    manifest = export_gce_gnn_main_comparison_summary()
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
