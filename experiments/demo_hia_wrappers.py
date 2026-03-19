"""Minimal demo for the first low-risk HIA wrapper integration."""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wrappers import run_bridge_structure_modeling, run_timing_budget_allocation


def main() -> None:
    """Run a toy bridge/timing example and print the resulting table shapes."""

    toy_edges = [
        {"src": "u1", "dst": "i1"},
        {"src": "u1", "dst": "i2"},
        {"src": "u2", "dst": "i2"},
        {"src": "u2", "dst": "i3"},
        {"src": "u3", "dst": "i3"},
    ]
    toy_events = [
        {"src": "u1", "dst": "i1", "timestamp": 1, "window_id": "w0"},
        {"src": "u1", "dst": "i2", "timestamp": 2, "window_id": "w0"},
        {"src": "u2", "dst": "i2", "timestamp": 3, "window_id": "w1"},
        {"src": "u2", "dst": "i3", "timestamp": 4, "window_id": "w1"},
        {"src": "u3", "dst": "i3", "timestamp": 5, "window_id": "w2"},
    ]

    bridge_rows = run_bridge_structure_modeling(graph_structure=toy_edges, config={})
    timing_rows = run_timing_budget_allocation(
        event_data=toy_events,
        candidate_nodes=bridge_rows,
        total_budget={"total_budget": 5},
        config={},
    )

    print("Bridge columns:", list(bridge_rows[0].keys()) if bridge_rows else [])
    print("Bridge head:")
    for row in bridge_rows[:3]:
        print(row)

    print("\nTiming columns:", list(timing_rows[0].keys()) if timing_rows else [])
    print("Timing head:")
    for row in timing_rows[:3]:
        print(row)


if __name__ == "__main__":
    main()
