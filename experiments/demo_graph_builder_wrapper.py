"""Minimal demo for the graph builder wrapper."""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wrappers import build_graph_inputs


def main() -> None:
    """Run a toy graph builder example and print its outputs."""

    interactions = [
        {"user_id": "u1", "item_id": "i1", "timestamp": 1, "source": "organic", "role": "organic"},
        {"user_id": "u1", "item_id": "i2", "timestamp": 2, "source": "organic", "role": "organic"},
        {"user_id": "u2", "item_id": "i2", "timestamp": 3, "source": "ddsp_payload", "role": "anchor"},
        {"user_id": "u2", "item_id": "i3", "timestamp": 4, "source": "ddsp_payload", "role": "target"},
    ]

    graph_output = build_graph_inputs(interactions=interactions, config=None)

    print("Graph builder manifest:", graph_output["graph_builder_manifest"])
    print("Graph edge head:")
    for row in graph_output["graph_edges"][:5]:
        print(row)
    print("Graph node head:")
    for row in graph_output["graph_nodes"][:5]:
        print(row)


if __name__ == "__main__":
    main()
