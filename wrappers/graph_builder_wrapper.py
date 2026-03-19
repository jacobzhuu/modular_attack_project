"""Minimal/proxy graph builder for interaction-format inputs.

This module intentionally stays as the low-risk prototype builder. Production
graph assets are built by `wrappers/production_graph_builder.py`.
"""

import json
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

_REQUIRED_FIELDS = ("user_id", "item_id", "timestamp")
_EDGE_FIELDS = ("src", "dst", "weight", "time_bucket")
_NODE_FIELDS = ("node_id", "node_type")
_CONFIG_PATH = Path(__file__).resolve().parents[1] / "configs" / "graph_builder_default.json"
_FALLBACK_CONFIG = {
    "graph_mode": "co_visit_item_item",
    "time_bucket_mode": "fixed_window",
    "bucket_size": 3600,
    "deduplicate": True,
    "symmetric": True,
    "allow_self_loops": False,
    "min_edge_weight": 1,
    "injected_time_alignment_mode": "anchor_event_time",
}


def build_graph_inputs(
    interactions: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build minimal graph inputs from interaction-format rows.

    The current graph builder is a small prototype for proxy/debug paths, not a
    production graph-asset rebuild path.
    If `config` is omitted, defaults are loaded from
    `configs/graph_builder_default.json`. The current default behavior is:

    - `graph_mode="co_visit_item_item"`
    - `time_bucket_mode="fixed_window"` with `bucket_size=3600`
    - de-duplicate repeated item clicks within the same user/time bucket
    - build symmetric item-item edges
    - drop self-loops
    - filter edges with `weight < min_edge_weight`
    - keep per-node `weight` as raw visit count for formal co-visitation scoring

    For MIND-like organic logs this is more reasonable than `placeholder_zero`,
    because it prevents all clicks from collapsing into one giant co-visit
    bucket.

    Supported modes:

    - `co_visit_item_item`: item-item co-occurrence edges grouped by user
    - `bipartite`: user-item edges directly from interactions

    Future replacement point:
    - swap this wrapper for the real global click graph builder once its input
      contract and time-bucketing rules are finalized
    """

    config = _build_effective_config(config)
    normalized_rows = _normalize_interactions(interactions)
    graph_mode = _normalize_graph_mode(config.get("graph_mode"))

    if graph_mode == "bipartite":
        graph_edges, graph_nodes = _build_bipartite_graph(normalized_rows, config)
    else:
        graph_edges, graph_nodes = _build_co_visit_graph(normalized_rows, config)

    manifest = {
        "builder_tier": "minimal_proxy",
        "num_input_records": len(normalized_rows),
        "num_nodes": len(graph_nodes),
        "num_edges": len(graph_edges),
        "unique_users": _stable_unique(row["user_id"] for row in normalized_rows),
        "unique_items": _stable_unique(row["item_id"] for row in normalized_rows),
        "time_range": _time_range(row["timestamp"] for row in normalized_rows),
        "graph_mode": graph_mode,
        "node_weight_type": "visit_count",
        "time_bucket_mode": config.get("time_bucket_mode"),
        "bucket_size": config.get("time_bucket_size"),
        "num_time_buckets": len(_stable_unique(row["time_bucket"] for row in graph_edges)),
        "time_bucket_range": _time_range(row["time_bucket"] for row in graph_edges),
        "edge_density": _edge_density(graph_nodes, graph_edges, graph_mode),
        "average_degree": _average_degree(graph_nodes, graph_edges),
    }
    return {
        "graph_edges": graph_edges,
        "graph_nodes": graph_nodes,
        "graph_builder_manifest": manifest,
    }


def _normalize_interactions(interactions: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Validate the minimum interaction schema consumed by the graph builder."""

    rows = list(interactions or [])
    if not rows:
        raise ValueError("interactions must contain at least one record")

    normalized_rows: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        if not isinstance(row, Mapping):
            raise ValueError(f"interactions[{index}] must be a mapping")
        missing = sorted(field for field in _REQUIRED_FIELDS if field not in row)
        if missing:
            raise ValueError(f"interactions[{index}] is missing required fields: {', '.join(missing)}")
        normalized_rows.append(dict(row))
    return normalized_rows


def _build_co_visit_graph(
    interactions: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Build a minimal item-item co-visit graph from interaction rows."""

    interactions_by_user_bucket: dict[tuple[Any, Any], list[dict[str, Any]]] = defaultdict(list)
    item_visit_counts: dict[Any, int] = defaultdict(int)
    for row in interactions:
        time_bucket = _time_bucket(row.get("timestamp"), config)
        bucketed_row = dict(row)
        bucketed_row["time_bucket"] = time_bucket
        interactions_by_user_bucket[(row["user_id"], time_bucket)].append(bucketed_row)
        item_visit_counts[row["item_id"]] += 1

    edge_weights: dict[tuple[Any, Any, Any], int] = defaultdict(int)
    for user_rows in interactions_by_user_bucket.values():
        ordered_rows = sorted(user_rows, key=lambda row: _timestamp_sort_key(row["timestamp"]))
        pair_rows = _deduplicate_bucket_rows(ordered_rows) if _as_bool(config.get("deduplicate"), True) else ordered_rows
        for left_row, right_row in combinations(pair_rows, 2):
            src, dst = _resolve_edge_endpoints(left_row["item_id"], right_row["item_id"], config)
            if not _allow_edge(src, dst, config):
                continue
            time_bucket = left_row.get("time_bucket", config.get("time_bucket_default", 0))
            edge_weights[(src, dst, time_bucket)] += 1

    graph_edges = [
        {"src": src, "dst": dst, "weight": weight, "time_bucket": time_bucket}
        for (src, dst, time_bucket), weight in edge_weights.items()
        if weight >= _min_edge_weight(config)
    ]
    graph_edges.sort(key=lambda row: (str(row["src"]), str(row["dst"]), _timestamp_sort_key(row["time_bucket"])))

    graph_nodes = [
        {"node_id": item_id, "node_type": "item", "weight": item_visit_counts.get(item_id, 0)}
        for item_id in _stable_unique(row["item_id"] for row in interactions)
    ]
    return graph_edges, graph_nodes


def _build_bipartite_graph(
    interactions: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Build a minimal user-item bipartite graph from interaction rows."""

    edge_weights: dict[tuple[Any, Any, Any], int] = defaultdict(int)
    seen_edges: set[tuple[Any, Any, Any]] = set()
    user_visit_counts: dict[Any, int] = defaultdict(int)
    item_visit_counts: dict[Any, int] = defaultdict(int)
    for row in interactions:
        time_bucket = _time_bucket(row.get("timestamp"), config)
        user_visit_counts[row["user_id"]] += 1
        item_visit_counts[row["item_id"]] += 1
        edge_key = (row["user_id"], row["item_id"], time_bucket)
        if _as_bool(config.get("deduplicate"), True):
            if edge_key in seen_edges:
                continue
            seen_edges.add(edge_key)
        edge_weights[edge_key] += 1

    graph_edges = [
        {"src": src, "dst": dst, "weight": weight, "time_bucket": time_bucket}
        for (src, dst, time_bucket), weight in edge_weights.items()
        if weight >= _min_edge_weight(config)
    ]
    graph_edges.sort(key=lambda row: (str(row["src"]), str(row["dst"]), _timestamp_sort_key(row["time_bucket"])))

    graph_nodes: list[dict[str, Any]] = []
    for user_id in _stable_unique(row["user_id"] for row in interactions):
        graph_nodes.append({"node_id": user_id, "node_type": "user", "weight": user_visit_counts.get(user_id, 0)})
    for item_id in _stable_unique(row["item_id"] for row in interactions):
        graph_nodes.append({"node_id": item_id, "node_type": "item", "weight": item_visit_counts.get(item_id, 0)})
    return graph_edges, graph_nodes


def _build_effective_config(config: Mapping[str, Any] | None) -> dict[str, Any]:
    """Merge caller config on top of the committed graph-builder defaults."""

    merged = dict(_load_default_config())
    merged.update(dict(config or {}))
    merged["graph_mode"] = _normalize_graph_mode(merged.get("graph_mode"))
    if merged.get("time_bucket_size") is None and merged.get("bucket_size") is not None:
        merged["time_bucket_size"] = merged.get("bucket_size")
    if merged.get("bucket_size") is None and merged.get("time_bucket_size") is not None:
        merged["bucket_size"] = merged.get("time_bucket_size")
    merged.setdefault("time_bucket_default", 0)
    return merged


def _load_default_config() -> dict[str, Any]:
    """Load the committed graph-builder defaults with a small fallback."""

    try:
        loaded = json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        loaded = {}
    defaults = dict(_FALLBACK_CONFIG)
    defaults.update(loaded)
    return defaults


def _normalize_graph_mode(value: Any) -> str:
    """Normalize graph-mode aliases into the stable first-version names."""

    raw_value = str(value or _FALLBACK_CONFIG["graph_mode"]).strip().lower()
    if raw_value in {"co_visit", "co_visit_item_item"}:
        return "co_visit_item_item"
    if raw_value == "bipartite":
        return "bipartite"
    return "co_visit_item_item"


def _deduplicate_bucket_rows(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Keep the first click per item inside one user/time bucket."""

    deduplicated: list[dict[str, Any]] = []
    seen_items: set[Any] = set()
    for row in rows:
        item_id = row["item_id"]
        if item_id in seen_items:
            continue
        seen_items.add(item_id)
        deduplicated.append(dict(row))
    return deduplicated


def _resolve_edge_endpoints(left: Any, right: Any, config: Mapping[str, Any]) -> tuple[Any, Any]:
    """Build item-item endpoints using the configured symmetry rule."""

    if _as_bool(config.get("symmetric"), True):
        return _ordered_pair(left, right)
    return left, right


def _ordered_pair(left: Any, right: Any) -> tuple[Any, Any]:
    """Return a stable undirected pair ordering."""

    if str(left) <= str(right):
        return left, right
    return right, left


def _allow_edge(src: Any, dst: Any, config: Mapping[str, Any]) -> bool:
    """Decide whether one candidate edge should be kept."""

    if _as_bool(config.get("allow_self_loops"), False):
        return True
    return src != dst


def _min_edge_weight(config: Mapping[str, Any]) -> int:
    """Return the minimum retained edge weight with a safe fallback."""

    try:
        return max(1, int(config.get("min_edge_weight", 1)))
    except (TypeError, ValueError):
        return 1


def _as_bool(value: Any, default: bool) -> bool:
    """Normalize light-weight bool-like config values."""

    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off"}:
        return False
    return default


def _time_bucket(timestamp: Any, config: Mapping[str, Any]) -> Any:
    """Build a small time-bucket value or return a placeholder when unavailable."""

    mode = str(config.get("time_bucket_mode", "placeholder_zero")).strip().lower()
    if timestamp is None:
        return config.get("time_bucket_default", 0)
    if mode == "raw_timestamp":
        return timestamp
    if mode != "fixed_window":
        return config.get("time_bucket_default", 0)
    bucket_size = config.get("time_bucket_size", config.get("bucket_size"))
    if bucket_size is None:
        return config.get("time_bucket_default", 0)
    try:
        bucket = float(bucket_size)
        if bucket <= 0:
            return config.get("time_bucket_default", 0)
        value = float(timestamp)
        return int(value // bucket)
    except (TypeError, ValueError):
        return config.get("time_bucket_default", 0)


def _stable_unique(values: Iterable[Any]) -> list[Any]:
    """Return unique values in first-seen order without sorting dependencies."""

    unique_values: list[Any] = []
    for value in values:
        if value not in unique_values:
            unique_values.append(value)
    return unique_values


def _timestamp_sort_key(value: Any) -> tuple[int, Any]:
    """Build a stable sort key for mixed timestamp-like values."""

    if isinstance(value, bool):
        return (0, int(value))
    if isinstance(value, (int, float)):
        return (0, value)
    try:
        return (0, float(value))
    except (TypeError, ValueError):
        return (1, str(value))


def _time_range(values: Iterable[Any]) -> dict[str, Any]:
    """Build a small time-range summary from interaction timestamps."""

    timestamps = list(values)
    if not timestamps:
        return {"start": None, "end": None}
    ordered = sorted(timestamps, key=_timestamp_sort_key)
    return {"start": ordered[0], "end": ordered[-1]}


def _edge_density(
    graph_nodes: Sequence[Mapping[str, Any]],
    graph_edges: Sequence[Mapping[str, Any]],
    graph_mode: str,
) -> float:
    """Build a lightweight edge-density summary for stable reporting."""

    num_edges = len(graph_edges)
    if graph_mode == "bipartite":
        user_count = sum(1 for node in graph_nodes if node.get("node_type") == "user")
        item_count = sum(1 for node in graph_nodes if node.get("node_type") == "item")
        denominator = user_count * item_count
    else:
        item_count = sum(1 for node in graph_nodes if node.get("node_type") == "item")
        denominator = (item_count * (item_count - 1)) / 2 if item_count > 1 else 0
    if denominator <= 0:
        return 0.0
    return round(num_edges / denominator, 6)


def _average_degree(
    graph_nodes: Sequence[Mapping[str, Any]],
    graph_edges: Sequence[Mapping[str, Any]],
) -> float:
    """Build a small average-degree summary from current graph inputs."""

    num_nodes = len(graph_nodes)
    if num_nodes <= 0:
        return 0.0
    return round((2 * len(graph_edges)) / num_nodes, 6)
