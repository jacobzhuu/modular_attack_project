"""Minimal demo for the current DDSP payload wrapper output boundary."""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wrappers import (
    run_bridge_structure_modeling,
    run_payload_generation,
    run_timing_budget_allocation,
)


def main() -> None:
    """Run a toy bridge -> timing -> payload flow and print the stable output."""

    toy_edges = [
        {"src": "u1", "dst": "i1"},
        {"src": "u1", "dst": "i2"},
        {"src": "u2", "dst": "i2"},
        {"src": "u2", "dst": "i3"},
        {"src": "u3", "dst": "i3"},
    ]
    toy_events = [
        {"src": "u1", "dst": "i1", "timestamp": 1, "window_id": 10},
        {"src": "u1", "dst": "i2", "timestamp": 2, "window_id": 10},
        {"src": "u2", "dst": "i2", "timestamp": 3, "window_id": 20},
        {"src": "u2", "dst": "i3", "timestamp": 4, "window_id": 20},
        {"src": "u3", "dst": "i3", "timestamp": 5, "window_id": 30},
    ]

    bridge_rows = run_bridge_structure_modeling(graph_structure=toy_edges, config={})
    timing_rows = run_timing_budget_allocation(
        event_data=toy_events,
        candidate_nodes=bridge_rows,
        total_budget={"total_budget": 4},
        config={},
    )
    payload_output = run_payload_generation(
        target_item="target-item",
        bridge_candidates=bridge_rows,
        timing_allocations=timing_rows,
        config={"filler_items": ["fill-a", "fill-b"]},
    )

    payload_records = payload_output["payload_records"]
    print("Payload manifest:", payload_output["payload_manifest"])
    print("Payload columns:", list(payload_records[0].keys()) if payload_records else [])
    print("Payload head:")
    for row in payload_records[:6]:
        print(row)


if __name__ == "__main__":
    main()
