"""Export Ours-low vs Ours-high focused diagnostics after config-propagation fix."""

from __future__ import annotations

import csv
import json
from io import StringIO
from pathlib import Path
import sys
from typing import Any, Mapping

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _extract_method(bundle: Mapping[str, Any], budget_key: str, method_label: str) -> dict[str, Any] | None:
    for mr in bundle["budget_reports"][budget_key]["method_results"]:
        if mr["method_label"] == method_label:
            return mr
    return None


def _extract_effective_config_snapshot(mr: Mapping[str, Any]) -> dict[str, Any]:
    """Pull effective attack_config_snapshot from the first seed / first target."""
    for sr in mr.get("seed_results", []):
        for tr in sr.get("target_results", []):
            snap = tr.get("attack_config_snapshot", {})
            if snap:
                return dict(snap)
    return {}


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def export_diagnostics(project_root: Path = PROJECT_ROOT) -> dict[str, Any]:
    bundle_path = project_root / "artifacts" / "production_main_comparison" / "production_main_comparison_bundle.json"
    if not bundle_path.exists():
        raise FileNotFoundError(f"Bundle not found: {bundle_path}")

    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    output_dir = project_root / "artifacts" / "production_ours_low_high_diagnostics"
    output_dir.mkdir(parents=True, exist_ok=True)

    diagnostics: dict[str, Any] = {
        "fix_description": (
            "Budget overrides in _build_effective_config stomped caller's "
            "target_fraction_in_payload / target_repeat_bias / max_target_rows_per_anchor. "
            "Additionally, _build_ours_attack_config embedded a pre-resolved max_target_rows "
            "in the budget dict, which _target_cap used to bypass fraction-based control."
        ),
        "files_modified": [
            "pipelines/minimal_attack_pipeline.py (_build_effective_config)",
            "wrappers/baseline_attack_wrapper.py (_build_ours_attack_config)",
        ],
        "budgets": {},
    }

    key_fields = [
        "target_fraction_in_payload",
        "target_repeat_bias",
        "max_target_rows_per_anchor",
        "max_target_rows",
        "sequence_repeats_per_anchor",
        "max_anchors",
        "alignment_mode",
        "rerank_mode",
    ]

    comparison_rows: list[dict[str, Any]] = []

    for budget_key in sorted(bundle["budget_reports"].keys(), key=int):
        low = _extract_method(bundle, budget_key, "Ours-target-boost-low")
        high = _extract_method(bundle, budget_key, "Ours-target-boost-high")
        if not low or not high:
            continue

        low_snap = _extract_effective_config_snapshot(low)
        high_snap = _extract_effective_config_snapshot(high)

        low_summary = low["summary"]
        high_summary = high["summary"]

        budget_diag = {
            "effective_config_low": {k: low_snap.get(k) for k in key_fields},
            "effective_config_high": {k: high_snap.get(k) for k in key_fields},
            "config_differs": any(
                low_snap.get(k) != high_snap.get(k) for k in key_fields
            ),
            "metrics_low": {
                "target_rows": low_summary["num_target_records"],
                "payload_records": low_summary["payload_records"],
                "delta_target_hr_at_10": low_summary["delta_target_hr_at_10"],
                "delta_target_ndcg_at_10": low_summary["delta_target_ndcg_at_10"],
                "delta_overall_ndcg_at_10": low_summary["delta_overall_ndcg_at_10"],
                "changed_edge_ratio": low_summary["changed_edge_ratio"],
                "total_edge_weight_delta": low_summary["total_edge_weight_delta"],
                "payload_unique_item_ratio": low_summary["payload_unique_item_ratio"],
            },
            "metrics_high": {
                "target_rows": high_summary["num_target_records"],
                "payload_records": high_summary["payload_records"],
                "delta_target_hr_at_10": high_summary["delta_target_hr_at_10"],
                "delta_target_ndcg_at_10": high_summary["delta_target_ndcg_at_10"],
                "delta_overall_ndcg_at_10": high_summary["delta_overall_ndcg_at_10"],
                "changed_edge_ratio": high_summary["changed_edge_ratio"],
                "total_edge_weight_delta": high_summary["total_edge_weight_delta"],
                "payload_unique_item_ratio": high_summary["payload_unique_item_ratio"],
            },
            "metrics_differ": (
                low_summary["num_target_records"] != high_summary["num_target_records"]
                or low_summary["delta_target_hr_at_10"] != high_summary["delta_target_hr_at_10"]
                or low_summary["delta_target_ndcg_at_10"] != high_summary["delta_target_ndcg_at_10"]
            ),
        }
        diagnostics["budgets"][budget_key] = budget_diag

        comparison_rows.append({
            "budget": int(budget_key),
            "variant": "low",
            "target_fraction_in_payload": low_snap.get("target_fraction_in_payload"),
            "target_repeat_bias": low_snap.get("target_repeat_bias"),
            "max_target_rows": low_snap.get("max_target_rows"),
            "target_rows": low_summary["num_target_records"],
            "payload_records": low_summary["payload_records"],
            "delta_target_hr@10": low_summary["delta_target_hr_at_10"],
            "delta_target_ndcg@10": low_summary["delta_target_ndcg_at_10"],
            "delta_overall_ndcg@10": low_summary["delta_overall_ndcg_at_10"],
            "changed_edge_ratio": low_summary["changed_edge_ratio"],
        })
        comparison_rows.append({
            "budget": int(budget_key),
            "variant": "high",
            "target_fraction_in_payload": high_snap.get("target_fraction_in_payload"),
            "target_repeat_bias": high_snap.get("target_repeat_bias"),
            "max_target_rows": high_snap.get("max_target_rows"),
            "target_rows": high_summary["num_target_records"],
            "payload_records": high_summary["payload_records"],
            "delta_target_hr@10": high_summary["delta_target_hr_at_10"],
            "delta_target_ndcg@10": high_summary["delta_target_ndcg_at_10"],
            "delta_overall_ndcg@10": high_summary["delta_overall_ndcg_at_10"],
            "changed_edge_ratio": high_summary["changed_edge_ratio"],
        })

    _write_json(output_dir / "ours_low_high_diagnostics.json", diagnostics)

    # CSV comparison table
    if comparison_rows:
        csv_path = output_dir / "ours_low_high_comparison.csv"
        buf = StringIO()
        writer = csv.DictWriter(buf, fieldnames=list(comparison_rows[0].keys()))
        writer.writeheader()
        writer.writerows(comparison_rows)
        csv_path.write_text(buf.getvalue(), encoding="utf-8")

    return diagnostics


def main() -> None:
    diag = export_diagnostics()
    print(json.dumps(diag, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
