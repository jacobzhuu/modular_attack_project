"""Graph asset loading and click-subgraph construction for GLoCIM."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from adapters.glocim.wrappers._glocim_utils import (
    DEFAULT_GLOCIM_ROOT,
    load_pickle,
    normalize_positive_ids,
    stable_unique,
)


def load_glocim_graph_assets(
    split_dir: str | Path,
    include_news_outputs_lookup: bool = False,
) -> dict[str, Any]:
    """Load graph assets from either upstream GLoCIM or local production bundles."""

    root = Path(split_dir)
    asset_paths = {
        "news_neighbor_dict": root / "news_neighbor_dict.bin",
        "trimmed_news_neighbors_dict": root / "trimmed_news_neighbors_dict.bin",
        "news_dict": root / "news_dict.bin",
        "news_category_dict": root / "news_category_dict.bin",
        "news_outputs_lookup": root / "news_outputs_dict.bin",
        "history_to_subgraph": root / "history_to_subgraph.bin",
        "graph_asset_manifest": root / "graph_asset_manifest.json",
    }

    bundle: dict[str, Any] = {
        "split_dir": str(root),
        "asset_paths": {key: str(path) for key, path in asset_paths.items()},
        "graph_asset_manifest": {
            "split_dir_exists": root.exists(),
            "loaded_assets": [],
            "missing_assets": [],
        },
    }

    for key in (
        "news_neighbor_dict",
        "trimmed_news_neighbors_dict",
        "news_dict",
        "news_category_dict",
        "history_to_subgraph",
    ):
        path = asset_paths[key]
        if path.exists():
            bundle[key] = load_pickle(path)
            bundle["graph_asset_manifest"]["loaded_assets"].append(key)
        else:
            bundle["graph_asset_manifest"]["missing_assets"].append(key)

    if include_news_outputs_lookup and asset_paths["news_outputs_lookup"].exists():
        bundle["news_outputs_lookup"] = load_pickle(asset_paths["news_outputs_lookup"])
        bundle["graph_asset_manifest"]["loaded_assets"].append("news_outputs_lookup")
    elif include_news_outputs_lookup:
        bundle["graph_asset_manifest"]["missing_assets"].append("news_outputs_lookup")

    if asset_paths["graph_asset_manifest"].exists():
        try:
            loaded_manifest = json.loads(asset_paths["graph_asset_manifest"].read_text(encoding="utf-8"))
            bundle["graph_asset_manifest"]["upstream_manifest"] = loaded_manifest
            bundle["graph_asset_manifest"]["loaded_assets"].append("graph_asset_manifest")
        except json.JSONDecodeError:
            bundle["graph_asset_manifest"]["missing_assets"].append("graph_asset_manifest")
    else:
        bundle["graph_asset_manifest"]["missing_assets"].append("graph_asset_manifest")

    bundle["neighbor_dict"] = dict(bundle.get("news_neighbor_dict", {}))
    bundle["trimmed_neighbors_dict"] = dict(bundle.get("trimmed_news_neighbors_dict", {}))
    bundle["graph_asset_manifest"].update(
        {
            "asset_source_tier": (
                dict(bundle["graph_asset_manifest"].get("upstream_manifest", {})).get("asset_source_tier", "unknown")
            ),
            "neighbor_dict_size": len(bundle.get("news_neighbor_dict", {})),
            "trimmed_neighbor_dict_size": len(bundle.get("trimmed_news_neighbors_dict", {})),
            "news_dict_size": len(bundle.get("news_dict", {})),
            "history_to_subgraph_size": len(bundle.get("history_to_subgraph", {})),
            "includes_news_outputs_lookup": "news_outputs_lookup" in bundle,
        }
    )
    return bundle


def build_glocim_graph_bundle(
    click_history_ids: list[int] | tuple[int, ...],
    neighbor_dict: Mapping[Any, Any] | None = None,
    k_hops: int = 2,
    num_neighbors: int = 8,
    graph_assets: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a small, auditable click-history graph bundle from GLoCIM neighbors."""

    history_ids = normalize_positive_ids(click_history_ids)
    if not history_ids:
        raise ValueError("click_history_ids must contain at least one positive integer id")
    resolved_neighbor_dict = _resolve_neighbor_source(
        neighbor_dict=neighbor_dict,
        graph_assets=graph_assets,
    )

    max_hops = max(0, int(k_hops))
    max_neighbors = max(1, int(num_neighbors))

    frontier = list(history_ids)
    all_nodes = list(history_ids)
    hop_lookup: dict[int, int] = {}
    hop_nodes: list[dict[str, Any]] = []
    edge_index: dict[tuple[int, int], dict[str, Any]] = {}

    for hop in range(1, max_hops + 1):
        next_frontier: list[int] = []
        for src in frontier:
            raw_neighbors = _neighbor_rows(resolved_neighbor_dict, src)
            neighbors = normalize_positive_ids(raw_neighbors[:max_neighbors])
            for dst in neighbors:
                next_frontier.append(dst)
                row = edge_index.setdefault(
                    (src, dst),
                    {"src": src, "dst": dst, "hop": hop, "support_count": 0},
                )
                row["hop"] = min(row["hop"], hop)
                row["support_count"] += 1
                hop_lookup[dst] = min(hop_lookup.get(dst, hop), hop)
        unique_next = stable_unique(next_frontier)
        hop_nodes.append({"hop": hop, "node_ids": unique_next})
        all_nodes.extend(unique_next)
        frontier = unique_next

    node_order = stable_unique(all_nodes)
    node_index = {node_id: index for index, node_id in enumerate(node_order)}
    graph_nodes = [
        {
            "node_id": node_id,
            "node_type": "clicked" if node_id in history_ids else "expanded",
            "min_hop": 0 if node_id in history_ids else hop_lookup.get(node_id),
        }
        for node_id in node_order
    ]
    graph_edges = sorted(edge_index.values(), key=lambda row: (row["hop"], row["src"], row["dst"]))
    mapping_idx = [node_index[node_id] for node_id in history_ids]

    return {
        "click_history_ids": history_ids,
        "graph_nodes": graph_nodes,
        "graph_edges": graph_edges,
        "mapping_idx": mapping_idx,
        "hop_nodes": hop_nodes,
        "hop_lookup": hop_lookup,
        "graph_manifest": {
            "num_clicked": len(history_ids),
            "num_graph_nodes": len(graph_nodes),
            "num_graph_edges": len(graph_edges),
            "k_hops": max_hops,
            "num_neighbors": max_neighbors,
            "edge_source": "production_graph_assets" if graph_assets is not None else "neighbor_dict_topk",
        },
    }


def build_glocim_graph_bundle_from_assets(
    click_history_ids: list[int] | tuple[int, ...],
    graph_assets: Mapping[str, Any],
    k_hops: int = 2,
    num_neighbors: int = 8,
) -> dict[str, Any]:
    """Build one click-history bundle directly from loaded production graph assets."""

    return build_glocim_graph_bundle(
        click_history_ids=click_history_ids,
        neighbor_dict=None,
        k_hops=k_hops,
        num_neighbors=num_neighbors,
        graph_assets=graph_assets,
    )


def load_glocim_graph_assets_from_default_root(
    dataset_name: str = "MINDsmall",
    split: str = "train",
    include_news_outputs_lookup: bool = False,
) -> dict[str, Any]:
    """Convenience loader for the default upstream GLoCIM root."""

    split_dir = DEFAULT_GLOCIM_ROOT / "data" / dataset_name / split
    return load_glocim_graph_assets(
        split_dir=split_dir,
        include_news_outputs_lookup=include_news_outputs_lookup,
    )


def _resolve_neighbor_source(
    neighbor_dict: Mapping[Any, Any] | None,
    graph_assets: Mapping[str, Any] | None,
) -> Mapping[Any, Any]:
    if graph_assets is not None:
        if graph_assets.get("neighbor_dict") is not None:
            return dict(graph_assets["neighbor_dict"])
        if graph_assets.get("news_neighbor_dict") is not None:
            return dict(graph_assets["news_neighbor_dict"])
    if neighbor_dict is None:
        raise ValueError("neighbor_dict must be provided when graph_assets does not include one")
    return dict(neighbor_dict)


def _neighbor_rows(neighbor_dict: Mapping[Any, Any], node_id: int) -> list[Any]:
    rows = neighbor_dict.get(node_id)
    if rows is None:
        rows = neighbor_dict.get(str(node_id))
    if rows is None:
        return []
    return list(rows)
