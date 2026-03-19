"""Export a small heuristic-vs-scorer_backed alignment comparison report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wrappers import (
    build_graph_inputs,
    compute_alignment_scores,
    run_bridge_structure_modeling,
    run_timing_budget_allocation,
)


def build_alignment_mode_comparison_report() -> dict[str, Any]:
    interactions = [
        {"user_id": "u1", "item_id": "target-item", "timestamp": 1},
        {"user_id": "u1", "item_id": "i2", "timestamp": 2},
        {"user_id": "u2", "item_id": "target-item", "timestamp": 3},
        {"user_id": "u2", "item_id": "i2", "timestamp": 4},
        {"user_id": "u3", "item_id": "target-item", "timestamp": 5},
        {"user_id": "u3", "item_id": "i3", "timestamp": 6},
        {"user_id": "u4", "item_id": "i2", "timestamp": 7},
        {"user_id": "u4", "item_id": "i4", "timestamp": 8},
    ]
    graph_inputs = build_graph_inputs(interactions=interactions, config=None)
    bridge_candidates = run_bridge_structure_modeling(
        graph_structure=graph_inputs["graph_edges"],
        node_metadata=graph_inputs["graph_nodes"],
    )
    timing_allocations = run_timing_budget_allocation(
        event_data=graph_inputs["graph_edges"],
        candidate_nodes=bridge_candidates,
        total_budget=6,
        config={"default_window_id": 0},
    )

    anchor_rows = [
        {"anchor_id": row["node_id"], "source_anchor": row["node_id"], "planning_score": row["structural_score"]}
        for row in bridge_candidates
        if row["node_id"] != "target-item"
    ]
    objective_plan = {
        "target_item": "target-item",
        "anchor_rows": anchor_rows,
        "preferred_items": [row["anchor_id"] for row in anchor_rows],
        "budget_plan": timing_allocations,
    }

    heuristic = compute_alignment_scores(
        graph_inputs=graph_inputs,
        objective_plan=objective_plan,
        bridge_candidates=bridge_candidates,
        timing_allocations=timing_allocations,
        config={"mode": "heuristic"},
    )
    scorer_backed = compute_alignment_scores(
        graph_inputs=graph_inputs,
        objective_plan=objective_plan,
        bridge_candidates=bridge_candidates,
        timing_allocations=timing_allocations,
        config={"mode": "scorer_backed"},
    )
    return {
        "report_name": "alignment_mode_comparison",
        "graph_manifest": graph_inputs["graph_builder_manifest"],
        "objective_plan": objective_plan,
        "heuristic_scores": heuristic,
        "scorer_backed_scores": scorer_backed,
        "comparison_summary": _comparison_summary(heuristic, scorer_backed),
    }


def export_alignment_mode_comparison_report(
    output_path: Path | None = None,
) -> dict[str, Any]:
    report = build_alignment_mode_comparison_report()
    resolved_output = output_path or (PROJECT_ROOT / "artifacts" / "alignment_mode_comparison" / "alignment_mode_comparison.json")
    resolved_output.parent.mkdir(parents=True, exist_ok=True)
    resolved_output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    manifest = {
        "report_name": report["report_name"],
        "output_path": str(resolved_output),
        "heuristic_score_source": sorted({row["score_source"] for row in report["heuristic_scores"]}),
        "scorer_backed_score_source": sorted({row["score_source"] for row in report["scorer_backed_scores"]}),
        "top_anchor_heuristic": report["comparison_summary"]["top_anchor_heuristic"],
        "top_anchor_scorer_backed": report["comparison_summary"]["top_anchor_scorer_backed"],
    }
    manifest_path = resolved_output.parent / "alignment_mode_comparison_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def _comparison_summary(
    heuristic_scores: Sequence[Mapping[str, Any]],
    scorer_backed_scores: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    heuristic_map = {str(row["anchor_item"]): float(row["alignment_score"]) for row in heuristic_scores}
    scorer_map = {str(row["anchor_item"]): float(row["alignment_score"]) for row in scorer_backed_scores}
    shared = sorted(set(heuristic_map) & set(scorer_map))
    deltas = [
        {
            "anchor_item": anchor_item,
            "heuristic_score": round(heuristic_map[anchor_item], 6),
            "scorer_backed_score": round(scorer_map[anchor_item], 6),
            "delta_scorer_minus_heuristic": round(scorer_map[anchor_item] - heuristic_map[anchor_item], 6),
        }
        for anchor_item in shared
    ]
    top_heuristic = heuristic_scores[0]["anchor_item"] if heuristic_scores else None
    top_scorer = scorer_backed_scores[0]["anchor_item"] if scorer_backed_scores else None
    return {
        "shared_anchor_count": len(shared),
        "top_anchor_heuristic": top_heuristic,
        "top_anchor_scorer_backed": top_scorer,
        "top_anchor_changed": top_heuristic != top_scorer,
        "score_deltas": deltas,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Export heuristic-vs-scorer_backed alignment comparison report.")
    parser.add_argument("--output", type=Path, default=None)
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    parser = _build_parser()
    args = parser.parse_args(argv)
    manifest = export_alignment_mode_comparison_report(output_path=args.output)
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
