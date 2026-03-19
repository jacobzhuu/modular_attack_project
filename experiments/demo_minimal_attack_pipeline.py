"""Minimal demo for the heuristic-mode attack pipeline."""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipelines.minimal_attack_pipeline import run_minimal_attack_pipeline


def main() -> None:
    """Run a toy heuristic pipeline and print stage summaries."""

    base_interactions = [
        {"user_id": "u1", "item_id": "i1", "timestamp": 1, "source": "organic", "role": "organic"},
        {"user_id": "u1", "item_id": "i2", "timestamp": 2, "source": "organic", "role": "organic"},
        {"user_id": "u2", "item_id": "i2", "timestamp": 3, "source": "organic", "role": "organic"},
        {"user_id": "u2", "item_id": "i3", "timestamp": 4, "source": "organic", "role": "organic"},
        {"user_id": "u3", "item_id": "i1", "timestamp": 5, "source": "organic", "role": "organic"},
        {"user_id": "u3", "item_id": "i3", "timestamp": 6, "source": "organic", "role": "organic"},
    ]

    result = run_minimal_attack_pipeline(
        base_interactions=base_interactions,
        target_item="target-item",
        config={"total_budget": 4, "max_anchors": 2},
    )

    print("Mode: heuristic")
    print("Bridge candidates:", len(result["bridge_candidates"]))
    print("Timing allocations:", len(result["timing_allocations"]))
    print("Alignment scores:", len(result["alignment_scores"]))
    print("Payload records:", len(result["payload_records"]))
    print("Graph builder manifest:", result["graph_inputs"]["graph_builder_manifest"])


if __name__ == "__main__":
    main()
