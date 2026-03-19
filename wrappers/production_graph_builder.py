"""Production-grade graph asset builder layered on top of the minimal graph builder."""

from __future__ import annotations

import json
import pickle
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from wrappers.graph_builder_wrapper import build_graph_inputs

_DEFAULT_CONFIG = {
    "trimmed_neighbor_size": 3,
    "history_subgraph_neighbor_size": 8,
    "asset_role": "clean",
}


def build_production_graph_assets(
    interactions: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any] | None = None,
    asset_role: str = "clean",
) -> dict[str, Any]:
    """Build production graph assets that can be consumed by victim wrappers."""

    effective_config = dict(_DEFAULT_CONFIG)
    effective_config.update(dict(config or {}))
    effective_config["asset_role"] = str(asset_role or effective_config.get("asset_role", "clean"))

    graph_inputs = build_graph_inputs(interactions=interactions, config=effective_config)
    item_ids = [
        str(node["node_id"])
        for node in graph_inputs.get("graph_nodes", [])
        if str(node.get("node_type")) == "item"
    ]
    item_order = _stable_unique(item_ids)
    item_to_index = {item_id: index for index, item_id in enumerate(item_order, start=1)}
    index_to_item = {index: item_id for item_id, index in item_to_index.items()}

    adjacency, bucket_strength = _build_item_adjacency(
        graph_edges=graph_inputs.get("graph_edges", []),
        item_to_index=item_to_index,
    )
    trimmed_size = max(1, int(effective_config.get("trimmed_neighbor_size", 3)))
    history_neighbor_size = max(trimmed_size, int(effective_config.get("history_subgraph_neighbor_size", 8)))

    neighbor_dict: dict[int, list[int]] = {}
    trimmed_neighbors_dict: dict[int, list[int]] = {}
    news_outputs_lookup: dict[int, dict[str, Any]] = {}
    history_to_subgraph: dict[int, dict[str, Any]] = {}
    for item_id in item_order:
        item_index = item_to_index[item_id]
        neighbors = sorted(
            adjacency.get(item_index, {}).items(),
            key=lambda row: (-float(row[1]), int(row[0])),
        )
        neighbor_indices = [int(neighbor_index) for neighbor_index, _ in neighbors]
        neighbor_dict[item_index] = list(neighbor_indices)

        trimmed = list(neighbor_indices[:trimmed_size])
        while len(trimmed) < trimmed_size:
            trimmed.append(0)
        trimmed_neighbors_dict[item_index] = trimmed

        weighted_degree = round(sum(float(weight) for _, weight in neighbors), 6)
        strongest_bucket = _strongest_bucket(bucket_strength.get(item_index, {}))
        news_outputs_lookup[item_index] = {
            "item_id": item_id,
            "weighted_degree": weighted_degree,
            "num_neighbors": len(neighbor_indices),
            "strongest_time_bucket": strongest_bucket,
        }
        history_to_subgraph[item_index] = {
            "center_id": int(item_index),
            "neighbor_ids": list(neighbor_indices[:history_neighbor_size]),
            "num_subgraph_edges": len(neighbor_indices),
            "strongest_time_bucket": strongest_bucket,
        }

    categories = _item_category_lookup(interactions=interactions, item_to_index=item_to_index)
    news_dict = {index: item_id for index, item_id in index_to_item.items()}
    news_category_dict = {index: categories.get(index) for index in sorted(index_to_item)}
    graph_manifest = dict(graph_inputs.get("graph_builder_manifest", {}))
    graph_asset_manifest = {
        "asset_role": str(effective_config["asset_role"]),
        "asset_source_tier": "production_graph_assets",
        "shared_asset_source_for_proxy_and_direct": True,
        "num_items": len(item_order),
        "neighbor_dict_size": len(neighbor_dict),
        "trimmed_neighbor_dict_size": len(trimmed_neighbors_dict),
        "news_outputs_lookup_size": len(news_outputs_lookup),
        "history_to_subgraph_size": len(history_to_subgraph),
        "graph_builder_manifest": graph_manifest,
    }

    return {
        "graph_inputs": graph_inputs,
        "item_to_index": item_to_index,
        "index_to_item": index_to_item,
        "neighbor_dict": neighbor_dict,
        "trimmed_neighbors_dict": trimmed_neighbors_dict,
        "news_outputs_lookup": news_outputs_lookup,
        "history_to_subgraph": history_to_subgraph,
        "news_dict": news_dict,
        "news_category_dict": news_category_dict,
        "graph_asset_manifest": graph_asset_manifest,
    }


def export_production_graph_assets(
    asset_bundle: Mapping[str, Any],
    output_dir: str | Path,
) -> dict[str, Any]:
    """Export one production graph asset bundle to a disk directory."""

    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)

    paths = {
        "news_neighbor_dict": root / "news_neighbor_dict.bin",
        "trimmed_news_neighbors_dict": root / "trimmed_news_neighbors_dict.bin",
        "news_outputs_lookup": root / "news_outputs_dict.bin",
        "news_dict": root / "news_dict.bin",
        "news_category_dict": root / "news_category_dict.bin",
        "history_to_subgraph": root / "history_to_subgraph.bin",
        "graph_asset_manifest": root / "graph_asset_manifest.json",
    }
    _write_pickle(paths["news_neighbor_dict"], asset_bundle.get("neighbor_dict", {}))
    _write_pickle(paths["trimmed_news_neighbors_dict"], asset_bundle.get("trimmed_neighbors_dict", {}))
    _write_pickle(paths["news_outputs_lookup"], asset_bundle.get("news_outputs_lookup", {}))
    _write_pickle(paths["news_dict"], asset_bundle.get("news_dict", {}))
    _write_pickle(paths["news_category_dict"], asset_bundle.get("news_category_dict", {}))
    _write_pickle(paths["history_to_subgraph"], asset_bundle.get("history_to_subgraph", {}))
    _write_json(paths["graph_asset_manifest"], asset_bundle.get("graph_asset_manifest", {}))

    return {
        "output_dir": str(root),
        "asset_paths": {key: str(path) for key, path in paths.items()},
        "graph_asset_manifest": dict(asset_bundle.get("graph_asset_manifest", {})),
    }


def _build_item_adjacency(
    graph_edges: Sequence[Mapping[str, Any]],
    item_to_index: Mapping[str, int],
) -> tuple[dict[int, dict[int, float]], dict[int, dict[Any, float]]]:
    adjacency: dict[int, dict[int, float]] = defaultdict(dict)
    bucket_strength: dict[int, dict[Any, float]] = defaultdict(dict)
    for edge in graph_edges:
        src = str(edge.get("src"))
        dst = str(edge.get("dst"))
        if src not in item_to_index or dst not in item_to_index:
            continue
        if src == dst:
            continue
        src_idx = int(item_to_index[src])
        dst_idx = int(item_to_index[dst])
        weight = float(edge.get("weight", 0.0) or 0.0)
        time_bucket = edge.get("time_bucket")
        adjacency[src_idx][dst_idx] = adjacency[src_idx].get(dst_idx, 0.0) + weight
        adjacency[dst_idx][src_idx] = adjacency[dst_idx].get(src_idx, 0.0) + weight
        bucket_strength[src_idx][time_bucket] = bucket_strength[src_idx].get(time_bucket, 0.0) + weight
        bucket_strength[dst_idx][time_bucket] = bucket_strength[dst_idx].get(time_bucket, 0.0) + weight
    return adjacency, bucket_strength


def _strongest_bucket(bucket_strength: Mapping[Any, float]) -> Any:
    if not bucket_strength:
        return None
    strongest = max(
        bucket_strength.items(),
        key=lambda row: (float(row[1]), str(row[0])),
    )
    return strongest[0]


def _item_category_lookup(
    interactions: Sequence[Mapping[str, Any]],
    item_to_index: Mapping[str, int],
) -> dict[int, str]:
    categories: dict[int, str] = {}
    for row in interactions:
        item_id = str(row.get("item_id"))
        item_index = item_to_index.get(item_id)
        if item_index is None:
            continue
        category = row.get("category")
        if category is None:
            category = row.get("category1")
        if category is None:
            category = "unknown"
        categories[item_index] = str(category)
    return categories


def _write_pickle(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        pickle.dump(payload, handle)


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(payload), ensure_ascii=False, indent=2), encoding="utf-8")


def _stable_unique(values: Iterable[Any]) -> list[Any]:
    unique_values: list[Any] = []
    for value in values:
        if value not in unique_values:
            unique_values.append(value)
    return unique_values
