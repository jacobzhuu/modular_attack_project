"""Minimal bridge-structure wrapper for HIA-derived helpers."""

from typing import Any, Mapping, Sequence

from adapters.hia import bridge_helpers


def run_bridge_structure_modeling(
    graph_structure: Any,
    node_metadata: Sequence[Mapping[str, Any]] | None = None,
    edge_metadata: Sequence[Mapping[str, Any]] | None = None,
    config: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Return a unified bridge-candidate table for a toy graph or edge table.

    The wrapper first tries the currently available functions in
    `adapters.hia.bridge_helpers` and then fills any missing fields with small,
    explicit placeholders:

    - `community_id`: connected-component id if the adapter does not provide it.
    - `bridge_score`: local bridging approximation based on neighbor sparsity.
    - `attraction_score`: normalized node degree.
    - `structural_score`: weighted combination of bridge and attraction scores.

    The returned table is a `list[dict]` instead of a pandas DataFrame so the
    wrapper stays dependency-free in the current repository.
    """

    config = dict(config or {})
    node_records = _records_by_node_id(node_metadata or [])
    edges = _normalize_edges(graph_structure, edge_metadata)
    nodes = _collect_nodes(edges, node_records)
    adjacency = _build_adjacency(nodes, edges)

    community_map = _connected_component_ids(nodes, adjacency)
    community_map.update(_extract_community_map(_try_bridge_helper("detect_communities_louvain", graph_structure, edges)))

    attraction_map = {
        node_id: _safe_float(record.get("attraction_score"))
        for node_id, record in node_records.items()
        if record.get("attraction_score") is not None
    }
    attraction_map.update(
        _extract_score_map(_try_bridge_helper("find_high_attraction_nodes", graph_structure, edges), "attraction_score")
    )

    bridge_map = {
        node_id: _safe_float(record.get("bridge_score"))
        for node_id, record in node_records.items()
        if record.get("bridge_score") is not None
    }
    bridge_map.update(_extract_score_map(_try_bridge_helper("find_bridge_nodes", graph_structure, edges), "bridge_score"))

    max_degree = max((len(adjacency[node_id]) for node_id in nodes), default=0)
    bridge_weight = float(config.get("bridge_weight", 0.5))
    attraction_weight = float(config.get("attraction_weight", 0.5))
    weight_sum = bridge_weight + attraction_weight or 1.0

    rows: list[dict[str, Any]] = []
    for node_id in sorted(nodes, key=str):
        placeholder_bridge = _local_bridge_score(node_id, adjacency)
        placeholder_attraction = (len(adjacency[node_id]) / max_degree) if max_degree else 0.0
        bridge_score = bridge_map.get(node_id, placeholder_bridge)
        attraction_score = attraction_map.get(node_id, placeholder_attraction)
        structural_score = (
            bridge_weight * bridge_score + attraction_weight * attraction_score
        ) / weight_sum
        rows.append(
            {
                "node_id": node_id,
                "community_id": node_records.get(node_id, {}).get("community_id", community_map.get(node_id, 0)),
                "bridge_score": round(bridge_score, 6),
                "attraction_score": round(attraction_score, 6),
                "structural_score": round(structural_score, 6),
            }
        )
    return rows


def _try_bridge_helper(name: str, graph_structure: Any, edges: Sequence[tuple[Any, Any]]) -> Any:
    """Call a known bridge helper when it exists and ignore unstable signatures."""

    helper = getattr(bridge_helpers, name, None)
    if not callable(helper):
        return None
    for args in ((graph_structure,), (edges,), (graph_structure, edges)):
        try:
            return helper(*args)
        except TypeError:
            continue
        except Exception:
            return None
    return None


def _records_by_node_id(records: Sequence[Mapping[str, Any]]) -> dict[Any, Mapping[str, Any]]:
    """Index metadata records by node id."""

    indexed: dict[Any, Mapping[str, Any]] = {}
    for record in records:
        node_id = record.get("node_id", record.get("id"))
        if node_id is not None:
            indexed[node_id] = record
    return indexed


def _normalize_edges(
    graph_structure: Any,
    edge_metadata: Sequence[Mapping[str, Any]] | None,
) -> list[tuple[Any, Any]]:
    """Normalize a graph-like input into a small undirected edge list."""

    if edge_metadata:
        raw_edges: Any = edge_metadata
    elif isinstance(graph_structure, Mapping) and "edges" in graph_structure:
        raw_edges = graph_structure["edges"]
    else:
        raw_edges = graph_structure

    edges: list[tuple[Any, Any]] = []
    seen: set[Any] = set()

    if isinstance(raw_edges, Mapping) and "edges" not in raw_edges:
        for source, neighbors in raw_edges.items():
            if not isinstance(neighbors, Sequence) or isinstance(neighbors, (str, bytes)):
                continue
            for target in neighbors:
                _append_edge(edges, seen, source, target)
        return edges

    if isinstance(raw_edges, Sequence) and not isinstance(raw_edges, (str, bytes)):
        for item in raw_edges:
            source, target = _extract_edge(item)
            if source is None or target is None:
                continue
            _append_edge(edges, seen, source, target)
    return edges


def _extract_edge(item: Any) -> tuple[Any, Any]:
    """Extract one edge from a tuple/list/mapping item."""

    if isinstance(item, Mapping):
        return (
            item.get("src", item.get("source", item.get("u", item.get("from")))),
            item.get("dst", item.get("target", item.get("v", item.get("to")))),
        )
    if isinstance(item, Sequence) and not isinstance(item, (str, bytes)) and len(item) >= 2:
        return item[0], item[1]
    return None, None


def _append_edge(
    edges: list[tuple[Any, Any]],
    seen: set[Any],
    source: Any,
    target: Any,
) -> None:
    """Append a deduplicated undirected edge."""

    if source == target:
        key = ("self", source)
    else:
        key = frozenset((source, target))
    if key in seen:
        return
    seen.add(key)
    edges.append((source, target))


def _collect_nodes(
    edges: Sequence[tuple[Any, Any]],
    node_records: Mapping[Any, Mapping[str, Any]],
) -> list[Any]:
    """Collect node ids from edges and metadata."""

    nodes: list[Any] = []
    seen: set[Any] = set()
    for source, target in edges:
        for node_id in (source, target):
            if node_id not in seen:
                seen.add(node_id)
                nodes.append(node_id)
    for node_id in node_records:
        if node_id not in seen:
            seen.add(node_id)
            nodes.append(node_id)
    return nodes


def _build_adjacency(
    nodes: Sequence[Any],
    edges: Sequence[tuple[Any, Any]],
) -> dict[Any, set[Any]]:
    """Build a small undirected adjacency map."""

    adjacency = {node_id: set() for node_id in nodes}
    for source, target in edges:
        adjacency.setdefault(source, set()).add(target)
        adjacency.setdefault(target, set()).add(source)
    return adjacency


def _connected_component_ids(
    nodes: Sequence[Any],
    adjacency: Mapping[Any, set[Any]],
) -> dict[Any, int]:
    """Assign a component id to each node."""

    community_map: dict[Any, int] = {}
    component_id = 0
    for node_id in nodes:
        if node_id in community_map:
            continue
        queue = [node_id]
        community_map[node_id] = component_id
        while queue:
            current = queue.pop()
            for neighbor in adjacency.get(current, set()):
                if neighbor in community_map:
                    continue
                community_map[neighbor] = component_id
                queue.append(neighbor)
        component_id += 1
    return community_map


def _extract_community_map(raw_result: Any) -> dict[Any, Any]:
    """Parse community assignments from a helper return value when possible."""

    community_map: dict[Any, Any] = {}
    if isinstance(raw_result, Mapping):
        for key, value in raw_result.items():
            if isinstance(value, Mapping):
                node_id = value.get("node_id", value.get("id", key))
                community_id = value.get("community_id")
                if community_id is not None:
                    community_map[node_id] = community_id
            elif isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
                for node_id in value:
                    community_map[node_id] = key
            else:
                community_map[key] = value
    elif isinstance(raw_result, Sequence) and not isinstance(raw_result, (str, bytes)):
        for item in raw_result:
            if isinstance(item, Mapping):
                node_id = item.get("node_id", item.get("id"))
                community_id = item.get("community_id")
                if node_id is not None and community_id is not None:
                    community_map[node_id] = community_id
            elif isinstance(item, Sequence) and not isinstance(item, (str, bytes)) and len(item) >= 2:
                community_map[item[0]] = item[1]
    return community_map


def _extract_score_map(raw_result: Any, score_key: str) -> dict[Any, float]:
    """Parse score-like helper output into a `node_id -> score` mapping."""

    score_map: dict[Any, float] = {}
    if isinstance(raw_result, Mapping):
        for key, value in raw_result.items():
            if isinstance(value, Mapping):
                node_id = value.get("node_id", value.get("id", key))
                score = value.get(score_key, value.get("score"))
            else:
                node_id = key
                score = value
            numeric_score = _safe_float(score)
            if node_id is not None and numeric_score is not None:
                score_map[node_id] = numeric_score
    elif isinstance(raw_result, Sequence) and not isinstance(raw_result, (str, bytes)):
        for item in raw_result:
            if isinstance(item, Mapping):
                node_id = item.get("node_id", item.get("id"))
                score = item.get(score_key, item.get("score"))
            elif isinstance(item, Sequence) and not isinstance(item, (str, bytes)) and len(item) >= 2:
                node_id = item[0]
                score = item[1]
            else:
                continue
            numeric_score = _safe_float(score)
            if node_id is not None and numeric_score is not None:
                score_map[node_id] = numeric_score
    return score_map


def _local_bridge_score(node_id: Any, adjacency: Mapping[Any, set[Any]]) -> float:
    """Approximate bridge-ness as `1 - local clustering` on an undirected graph."""

    neighbors = list(adjacency.get(node_id, set()))
    degree = len(neighbors)
    if degree < 2:
        return 0.0

    linked_pairs = 0
    possible_pairs = degree * (degree - 1) / 2
    for index, left in enumerate(neighbors):
        for right in neighbors[index + 1 :]:
            if right in adjacency.get(left, set()):
                linked_pairs += 1
    return 1.0 - (linked_pairs / possible_pairs if possible_pairs else 0.0)


def _safe_float(value: Any) -> float | None:
    """Convert a score-like value to float when possible."""

    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
