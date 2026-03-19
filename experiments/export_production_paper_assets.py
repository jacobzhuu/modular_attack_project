"""Export consolidated paper assets from both production experiment bundles."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _write_json(path: Path, payload: Mapping[str, Any] | Sequence[Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _extract_provenance(method_result: Mapping[str, Any]) -> dict[str, Any]:
    for seed_result in method_result.get("seed_results", []):
        for target_result in seed_result.get("target_results", []):
            prov = target_result.get("runtime_provenance")
            if prov:
                return dict(prov)
    return {}


def _main_table_compact(budget_report: Mapping[str, Any], budget_point: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row in budget_report["main_table"]:
        rows.append({
            "budget": budget_point,
            "method": row["method"],
            "delta_target_hr@10": row["delta_target_hr_at_10"],
            "delta_target_ndcg@10": row["delta_target_ndcg_at_10"],
            "delta_overall_ndcg@10": row["delta_overall_ndcg_at_10"],
            "churn@10": row["churn_at_10"],
            "changed_edge_ratio": row["changed_edge_ratio"],
            "total_edge_weight_delta": row["edge_w_delta"],
            "payload_records": row["payload"],
        })
    return rows


def export_paper_assets(project_root: Path = PROJECT_ROOT) -> dict[str, Any]:
    """Consolidate both experiment bundles into paper-ready assets."""

    main_comp_path = project_root / "artifacts" / "production_main_comparison" / "production_main_comparison_bundle.json"
    budget_curve_path = project_root / "artifacts" / "production_budget_curve" / "production_budget_curve_bundle.json"

    if not main_comp_path.exists():
        raise FileNotFoundError(f"Main comparison bundle not found: {main_comp_path}")
    if not budget_curve_path.exists():
        raise FileNotFoundError(f"Budget curve bundle not found: {budget_curve_path}")

    main_comp = json.loads(main_comp_path.read_text(encoding="utf-8"))
    budget_curve = json.loads(budget_curve_path.read_text(encoding="utf-8"))

    output_dir = project_root / "artifacts" / "production_paper_assets"
    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. Main tables (budget 2 and 3)
    main_tables: list[dict[str, Any]] = []
    for budget_key in sorted(main_comp["budget_reports"].keys(), key=int):
        main_tables.extend(_main_table_compact(main_comp["budget_reports"][budget_key], int(budget_key)))
    _write_json(output_dir / "table_production_main_comparison.json", main_tables)

    # 2. Budget curve table
    curve_rows: list[dict[str, Any]] = []
    for budget_key in sorted(budget_curve["budget_reports"].keys(), key=int):
        curve_rows.extend(_main_table_compact(budget_curve["budget_reports"][budget_key], int(budget_key)))
    _write_json(output_dir / "table_production_budget_curve.json", curve_rows)

    # 3. Realized budget tables
    realized_budget_rows: list[dict[str, Any]] = []
    for budget_key in sorted(main_comp["budget_reports"].keys(), key=int):
        for row in main_comp["budget_reports"][budget_key]["realized_budget_table"]:
            realized_budget_rows.append({"budget": int(budget_key), **row})
    _write_json(output_dir / "table_production_realized_budget.json", realized_budget_rows)

    # 4. Provenance manifest
    provenance_entries: list[dict[str, Any]] = []
    for budget_key in sorted(main_comp["budget_reports"].keys(), key=int):
        for mr in main_comp["budget_reports"][budget_key]["method_results"]:
            prov = _extract_provenance(mr)
            provenance_entries.append({
                "budget": int(budget_key),
                "method": mr["method_label"],
                **{k: v for k, v in prov.items()},
            })
    _write_json(output_dir / "manifest_production_runtime_provenance.json", provenance_entries)

    # 5. Footprint diagnostics
    footprint_rows: list[dict[str, Any]] = []
    for budget_key in sorted(main_comp["budget_reports"].keys(), key=int):
        for mr in main_comp["budget_reports"][budget_key]["method_results"]:
            s = mr["summary"]
            footprint_rows.append({
                "budget": int(budget_key),
                "method": mr["method_label"],
                "payload_records": s["payload_records"],
                "injected_interactions": s["injected_interactions"],
                "num_target_records": s["num_target_records"],
                "total_edge_weight_delta": s["total_edge_weight_delta"],
                "edge_weight_delta_ratio": s["edge_weight_delta_ratio"],
                "changed_edge_ratio": s["changed_edge_ratio"],
                "payload_unique_item_ratio": s["payload_unique_item_ratio"],
            })
    _write_json(output_dir / "table_production_footprint_diagnostics.json", footprint_rows)

    # 6. First-victim claim gate snapshot
    gate_path = project_root / "artifacts" / "claim_gates" / "first_victim_claim_gate.json"
    if gate_path.exists():
        gate = json.loads(gate_path.read_text(encoding="utf-8"))
        _write_json(output_dir / "claim_gate_first_victim_snapshot.json", gate)

    # 7. Master manifest
    manifest = {
        "experiment_date": "2026-03-16",
        "dataset": "Adressa",
        "victim": "stronger_academic_co_visitation_recommender",
        "graph_source": "production_graph_assets",
        "glocim_dependency": False,
        "evidence_tier": "first_victim_production",
        "experiment_sets": {
            "production_main_comparison": {
                "budgets": [2, 3],
                "methods": main_comp["method_keys"],
                "seeds": [0, 1, 2, 3, 4],
                "targets": main_comp["target_set_size"],
                "bundle": str(main_comp_path),
            },
            "production_budget_curve": {
                "budgets": budget_curve["budget_axis"]["points"],
                "methods": budget_curve["method_keys"],
                "seeds": budget_curve["shared_seed_list"],
                "targets": budget_curve["target_set_size"],
                "bundle": str(budget_curve_path),
            },
        },
        "paper_assets": [
            "table_production_main_comparison.json",
            "table_production_budget_curve.json",
            "table_production_realized_budget.json",
            "manifest_production_runtime_provenance.json",
            "table_production_footprint_diagnostics.json",
            "claim_gate_first_victim_snapshot.json",
        ],
    }
    _write_json(output_dir / "production_paper_assets_manifest.json", manifest)
    return manifest


def main() -> None:
    manifest = export_paper_assets()
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
