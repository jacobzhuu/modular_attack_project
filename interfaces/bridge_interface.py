from typing import Any, Mapping, Sequence

from wrappers.bridge_wrapper import run_bridge_structure_modeling

def score_bridge_candidates(
    graph_structure: Any,
    node_metadata: Sequence[Mapping[str, Any]],
    edge_metadata: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> Sequence[Mapping[str, Any]]:
    """Thin interface over `wrappers.bridge_wrapper.run_bridge_structure_modeling`."""

    return run_bridge_structure_modeling(
        graph_structure=graph_structure,
        node_metadata=node_metadata,
        edge_metadata=edge_metadata,
        config=config,
    )
