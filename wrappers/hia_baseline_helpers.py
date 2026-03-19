"""HIA-inspired structural target selection for baseline comparison.

Core community detection, bridge node, and high-attraction node functions
are extracted from the HIA adapter module:
  /home/zhuzy/projects/hia/attack_modules/hia_adapters/bridge_helpers.py

The adapter function ``hia_important_nodes_from_graph_edges`` converts
the project's graph_edges format (list of {src, dst, weight}) into the
networkx graph expected by the extracted functions.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Hashable, Literal

import networkx as nx

try:
    import igraph as ig
    import leidenalg as la
except ImportError:  # pragma: no cover - optional dependency
    ig = None
    la = None


NodeId = Hashable
Edge = tuple[NodeId, NodeId]
Community = set[NodeId]


# ---------------------------------------------------------------------------
# Functions extracted from HIA bridge_helpers
# ---------------------------------------------------------------------------

def ensure_undirected_graph(
    graph_or_edges: nx.Graph | Iterable[Edge],
    nodes: Iterable[NodeId] | None = None,
) -> nx.Graph:
    """Return a plain undirected graph from generic edge input."""
    if isinstance(graph_or_edges, nx.Graph):
        graph = nx.Graph()
        graph.add_nodes_from(graph_or_edges.nodes())
        graph.add_edges_from(graph_or_edges.edges())
        return graph

    graph = nx.Graph()
    if nodes is not None:
        graph.add_nodes_from(nodes)
    graph.add_edges_from(graph_or_edges)
    return graph


def detect_communities(
    graph: nx.Graph,
    method: Literal["auto", "leiden", "greedy_modularity"] = "auto",
) -> list[Community]:
    """Detect communities with a small dependency surface."""
    if graph.number_of_nodes() == 0:
        return []
    if graph.number_of_edges() == 0:
        return [{node} for node in graph.nodes()]

    if method in {"auto", "leiden"} and ig is not None and la is not None:
        return _detect_communities_leiden(graph)
    if method == "leiden" and (ig is None or la is None):
        raise ImportError("Leiden community detection requires igraph and leidenalg.")

    communities = nx.community.greedy_modularity_communities(graph)
    return [set(community) for community in communities]


def find_high_attraction_nodes(
    communities: Sequence[Community],
    graph: nx.Graph,
    top_percent: float,
) -> set[NodeId]:
    """Select high-degree nodes inside each community."""
    high_attraction_nodes: set[NodeId] = set()
    for community in communities:
        if not community:
            continue
        subgraph = graph.subgraph(list(community))
        degrees = dict(subgraph.degree())
        top_k = _top_k_from_percent(len(degrees), top_percent)
        ranked = sorted(degrees.items(), key=lambda item: item[1], reverse=True)
        high_attraction_nodes.update(node for node, _ in ranked[:top_k])
    return high_attraction_nodes


def find_bridge_nodes(
    communities: Sequence[Community],
    graph: nx.Graph,
    top_percent: float,
) -> set[NodeId]:
    """Select high-betweenness nodes per community."""
    if graph.number_of_nodes() == 0:
        return set()

    valid_nodes = set(graph.nodes())
    betweenness = nx.betweenness_centrality(graph, normalized=True)
    bridge_nodes: set[NodeId] = set()

    for community in communities:
        valid_community = set(community).intersection(valid_nodes)
        if not valid_community:
            continue
        top_k = _top_k_from_percent(len(valid_community), top_percent)
        ranked = sorted(
            valid_community,
            key=lambda node: betweenness.get(node, 0.0),
            reverse=True,
        )
        bridge_nodes.update(ranked[:top_k])

    return bridge_nodes


def select_structural_targets(
    graph_or_edges: nx.Graph | Iterable[Edge],
    *,
    nodes: Iterable[NodeId] | None = None,
    community_method: Literal["auto", "leiden", "greedy_modularity"] = "auto",
    top_percent_attraction: float = 1.0,
    top_percent_bridge: float = 5.0,
) -> dict[str, object]:
    """Run the minimal HIA-inspired structural target selection pipeline."""
    graph = ensure_undirected_graph(graph_or_edges, nodes=nodes)
    communities = detect_communities(graph, method=community_method)
    high_attraction_nodes = find_high_attraction_nodes(
        communities,
        graph,
        top_percent=top_percent_attraction,
    )
    bridge_nodes = find_bridge_nodes(
        communities,
        graph,
        top_percent=top_percent_bridge,
    )
    important_nodes = high_attraction_nodes.union(bridge_nodes)
    return {
        "graph": graph,
        "communities": communities,
        "high_attraction_nodes": high_attraction_nodes,
        "bridge_nodes": bridge_nodes,
        "important_nodes": important_nodes,
    }


# ---------------------------------------------------------------------------
# Project adapter
# ---------------------------------------------------------------------------

def hia_important_nodes_from_graph_edges(
    graph_edges: Sequence[Mapping[str, Any]],
    *,
    community_method: str = "auto",
    top_percent_attraction: float = 1.0,
    top_percent_bridge: float = 5.0,
) -> dict[str, object]:
    """Convert project graph_edges to a networkx graph and run HIA structural analysis.

    Parameters
    ----------
    graph_edges : list of {src, dst, weight}
        The project's standard graph edge format from ``graph_inputs["graph_edges"]``.
    community_method : str
        Community detection method passed to ``detect_communities``.
    top_percent_attraction : float
        Percentage for high-attraction node selection.
    top_percent_bridge : float
        Percentage for bridge node selection.

    Returns
    -------
    dict with keys: graph, communities, high_attraction_nodes, bridge_nodes,
    important_nodes, degree_ranking (list of (node, degree) sorted desc).
    """
    edges: list[Edge] = []
    for edge in graph_edges:
        src = str(edge.get("src", ""))
        dst = str(edge.get("dst", ""))
        if src and dst and src != dst:
            edges.append((src, dst))

    result = select_structural_targets(
        edges,
        community_method=community_method,
        top_percent_attraction=top_percent_attraction,
        top_percent_bridge=top_percent_bridge,
    )

    graph: nx.Graph = result["graph"]
    degree_ranking = sorted(graph.degree(), key=lambda item: item[1], reverse=True)
    result["degree_ranking"] = degree_ranking
    return result


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _detect_communities_leiden(graph: nx.Graph) -> list[Community]:
    """Leiden modularity partition with stable node-label restoration."""
    node_list = list(graph.nodes())
    node_to_idx = {node: idx for idx, node in enumerate(node_list)}
    edges = [(node_to_idx[src], node_to_idx[dst]) for src, dst in graph.edges()]

    ig_graph = ig.Graph()
    ig_graph.add_vertices(len(node_list))
    if edges:
        ig_graph.add_edges(edges)

    partition = la.find_partition(ig_graph, la.ModularityVertexPartition)
    return [{node_list[idx] for idx in community} for community in partition]


def _top_k_from_percent(size: int, top_percent: float) -> int:
    """Match HIA's 'at least one node per non-empty community' behavior."""
    if size <= 0:
        return 0
    return max(1, int(size * top_percent / 100.0))
