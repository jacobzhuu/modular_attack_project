"""Minimal demo for interaction merge into graph-ready inputs."""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wrappers import apply_payload_to_graph_inputs, write_payload_to_interactions


def main() -> None:
    """Run a toy payload -> interactions -> merged graph-input flow."""

    base_interactions = [
        {"user_id": "u1", "item_id": "i1", "timestamp": 1, "source": "base", "role": "organic"},
        {"user_id": "u2", "item_id": "i2", "timestamp": 2, "source": "base", "role": "organic"},
    ]
    payload_records = [
        {"sybil_id": "s1", "item_id": "i3", "event_time": 10, "role": "anchor", "source_anchor": "i3"},
        {"sybil_id": "s1", "item_id": "target-item", "event_time": 11, "role": "target", "source_anchor": "i3"},
        {"sybil_id": "s2", "item_id": "fill-a", "event_time": 12, "role": "filler", "source_anchor": "i4"},
    ]
    injected_interactions = write_payload_to_interactions(payload_records=payload_records, base_schema=None, config={})
    graph_output = apply_payload_to_graph_inputs(
        base_interactions=base_interactions,
        injected_interactions=injected_interactions,
        config={},
    )

    print("Graph update manifest:", graph_output["graph_update_manifest"])
    print("Graph builder manifest:", graph_output["graph_inputs"]["graph_builder_manifest"])
    print("Merged interaction head:")
    for row in graph_output["merged_interactions"][:6]:
        print(row)


if __name__ == "__main__":
    main()
