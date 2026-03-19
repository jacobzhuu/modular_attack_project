"""Export a Phase-4 production budget-alignment smoke report."""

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

from interfaces.attack_contracts import AttackBudget
from wrappers import build_topology_budget_report, write_ddsp_payload, write_payload_to_interactions


def build_budget_alignment_production_report() -> dict[str, Any]:
    """Build one lightweight production budget-alignment sample."""

    attack_budget = AttackBudget(
        num_fake_users=2,
        max_events_per_user=3,
        window_budgets={"0": 4, "1": 2},
        max_target_rows=3,
        max_changed_edges=5,
        max_total_edge_weight_delta=6.0,
        max_sessions=3,
        max_session_length=2,
    )
    payload_rows = [
        {"sybil_id": "s1", "item_id": "a1", "event_time": 100, "role": "anchor", "source_anchor": "a1"},
        {"sybil_id": "s1", "item_id": "target-item", "event_time": 101, "role": "target", "source_anchor": "a1"},
        {"sybil_id": "s1", "item_id": "f1", "event_time": 102, "role": "filler", "source_anchor": "a1"},
        {"sybil_id": "s2", "item_id": "a2", "event_time": 103, "role": "anchor", "source_anchor": "a2"},
        {"sybil_id": "s2", "item_id": "target-item", "event_time": 104, "role": "target", "source_anchor": "a2"},
    ]
    writer_output = write_ddsp_payload(
        payload_rows=payload_rows,
        config={
            "attack_execution_mode": "production",
            "session_aware_generation": True,
            "session_aware_writeback": True,
            "bucket_size": 60,
            "attack_budget": attack_budget.to_dict(),
        },
        output_dir=None,
    )
    interaction_rows = write_payload_to_interactions(
        payload_records=writer_output["payload_records"],
        base_schema=None,
        config={"attack_execution_mode": "production"},
    )
    topology_budget = build_topology_budget_report(
        attack_budget=attack_budget,
        payload_records=writer_output["payload_records"],
        injected_interactions=interaction_rows,
        graph_delta={"changed_edge_keys": 4, "total_edge_weight_delta": 3.5},
        payload_manifest=writer_output["payload_manifest"],
        config={"bucket_size": 60},
    )
    return {
        "report_name": "budget_alignment_production",
        "attack_execution_mode": "production",
        "attack_budget_contract": attack_budget.to_dict(),
        "payload_manifest": dict(writer_output["payload_manifest"]),
        "topology_budget": dict(topology_budget),
    }


def export_budget_alignment_production_report(
    output_dir: Path | None = None,
) -> dict[str, Any]:
    report = build_budget_alignment_production_report()
    resolved_output_dir = output_dir or (
        PROJECT_ROOT / "artifacts" / "first_victim_ablation" / "production_budget_alignment"
    )
    resolved_output_dir.mkdir(parents=True, exist_ok=True)
    bundle_path = resolved_output_dir / "budget_alignment_production_bundle.json"
    bundle_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    summary_rows = [report["topology_budget"]]
    _write_csv(
        resolved_output_dir / "budget_alignment_production_summary.csv",
        summary_rows,
    )
    _write_csv(
        resolved_output_dir / "budget_alignment_production_window_budget_table.csv",
        report["topology_budget"]["window_budget_table"],
    )

    manifest = {
        "report_name": report["report_name"],
        "output_dir": str(resolved_output_dir),
        "bundle_path": str(bundle_path),
        "attack_execution_mode": report["attack_execution_mode"],
        "generated_files": [],
    }
    manifest_path = resolved_output_dir / "budget_alignment_production_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    manifest["generated_files"] = sorted(path.name for path in resolved_output_dir.iterdir() if path.is_file())
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def _write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    normalized_rows = [dict(row) for row in rows]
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


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Export Phase-4 production budget alignment report.")
    parser.add_argument("--output-dir", type=Path, default=None)
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    parser = _build_parser()
    args = parser.parse_args(argv)
    manifest = export_budget_alignment_production_report(output_dir=args.output_dir)
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
