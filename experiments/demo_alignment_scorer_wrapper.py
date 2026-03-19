"""Minimal demo for the scorer/alignment wrapper."""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wrappers import build_graph_inputs, compute_alignment_scores


def main() -> None:
    """Run a toy scorer/alignment example in both supported modes."""

    interactions = [
        {"user_id": "u1", "item_id": "target-item", "timestamp": 1, "source": "organic", "role": "organic"},
        {"user_id": "u1", "item_id": "i2", "timestamp": 2, "source": "organic", "role": "organic"},
        {"user_id": "u2", "item_id": "target-item", "timestamp": 3, "source": "organic", "role": "organic"},
        {"user_id": "u2", "item_id": "i3", "timestamp": 4, "source": "organic", "role": "organic"},
        {"user_id": "u3", "item_id": "target-item", "timestamp": 5, "source": "organic", "role": "organic"},
        {"user_id": "u3", "item_id": "i2", "timestamp": 6, "source": "organic", "role": "organic"},
    ]
    graph_inputs = build_graph_inputs(interactions=interactions, config=None)
    objective_plan = {
        "target_item": "target-item",
        "anchor_rows": [
            {"anchor_id": "i2", "source_anchor": "i2", "planning_score": 0.9},
            {"anchor_id": "i3", "source_anchor": "i3", "planning_score": 0.6},
        ],
        "preferred_items": ["i2", "pref-a"],
        "budget_plan": [
            {"source_anchor": "i2", "allocated_budget": 2, "event_time": 10, "temporal_score": 0.9},
            {"source_anchor": "i3", "allocated_budget": 1, "event_time": 20, "temporal_score": 0.4},
        ],
    }
    bridge_candidates = [
        {"node_id": "i2", "source_anchor": "i2", "bridge_score": 0.8, "structural_score": 0.85},
        {"node_id": "i3", "source_anchor": "i3", "bridge_score": 0.5, "structural_score": 0.55},
    ]
    timing_allocations = [
        {"node_id": "i2", "source_anchor": "i2", "temporal_score": 0.9, "allocated_budget": 2},
        {"node_id": "i3", "source_anchor": "i3", "temporal_score": 0.4, "allocated_budget": 1},
    ]

    for mode in ("heuristic", "scorer_backed"):
        scores = compute_alignment_scores(
            graph_inputs=graph_inputs,
            objective_plan=objective_plan,
            bridge_candidates=bridge_candidates,
            timing_allocations=timing_allocations,
            config={"mode": mode},
        )
        print(f"Mode: {mode}")
        print("Score source summary:", sorted({row["score_source"] for row in scores}))
        print("Top alignment rows:")
        for row in scores[:5]:
            print(row)
        print()


if __name__ == "__main__":
    main()
