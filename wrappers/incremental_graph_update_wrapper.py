"""Incremental production graph-asset update wrapper."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from wrappers.production_graph_builder import (
    build_production_graph_assets,
    export_production_graph_assets,
)


def build_incremental_graph_asset_update(
    base_interactions: Sequence[Mapping[str, Any]],
    injected_interactions: Sequence[Mapping[str, Any]] | None = None,
    attacked_interactions: Sequence[Mapping[str, Any]] | None = None,
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build clean/attacked production assets and one incremental update manifest."""

    clean_rows = [dict(row) for row in base_interactions or []]
    if attacked_interactions is not None:
        attacked_rows = [dict(row) for row in attacked_interactions]
        injected_rows = [dict(row) for row in injected_interactions or []]
    else:
        injected_rows = [dict(row) for row in injected_interactions or []]
        attacked_rows = clean_rows + injected_rows

    clean_assets = build_production_graph_assets(
        interactions=clean_rows,
        config=config,
        asset_role="clean",
    )
    attacked_assets = build_production_graph_assets(
        interactions=attacked_rows,
        config=config,
        asset_role="attacked",
    )

    edge_delta = _edge_delta(
        clean_graph_inputs=clean_assets["graph_inputs"],
        attacked_graph_inputs=attacked_assets["graph_inputs"],
    )
    history_delta = _history_delta(
        clean_history=clean_assets["history_to_subgraph"],
        attacked_history=attacked_assets["history_to_subgraph"],
    )
    incremental_update_manifest = {
        "asset_source_tier": "production_graph_assets",
        "base_num_records": len(clean_rows),
        "injected_num_records": len(injected_rows),
        "attacked_num_records": len(attacked_rows),
        "clean_graph_asset_manifest": dict(clean_assets["graph_asset_manifest"]),
        "attacked_graph_asset_manifest": dict(attacked_assets["graph_asset_manifest"]),
        "changed_edge_keys": edge_delta["changed_edge_keys"],
        "new_edge_keys": edge_delta["new_edge_keys"],
        "removed_edge_keys": edge_delta["removed_edge_keys"],
        "total_edge_weight_delta": edge_delta["total_edge_weight_delta"],
        "changed_history_nodes": history_delta["changed_history_nodes"],
        "new_history_nodes": history_delta["new_history_nodes"],
        "removed_history_nodes": history_delta["removed_history_nodes"],
        "proxy_and_direct_share_asset_source": True,
    }
    return {
        "clean_graph_assets": clean_assets,
        "attacked_graph_assets": attacked_assets,
        "incremental_update_manifest": incremental_update_manifest,
    }


def export_incremental_graph_asset_update(
    update_bundle: Mapping[str, Any],
    output_dir: str | Path,
) -> dict[str, Any]:
    """Export clean/attacked graph assets plus one incremental update manifest."""

    root = Path(output_dir)
    clean_dir = root / "clean"
    attacked_dir = root / "attacked"
    clean_export = export_production_graph_assets(
        asset_bundle=update_bundle["clean_graph_assets"],
        output_dir=clean_dir,
    )
    attacked_export = export_production_graph_assets(
        asset_bundle=update_bundle["attacked_graph_assets"],
        output_dir=attacked_dir,
    )
    manifest_path = root / "incremental_graph_update_manifest.json"
    _write_json(manifest_path, update_bundle["incremental_update_manifest"])
    return {
        "output_dir": str(root),
        "clean_assets": clean_export,
        "attacked_assets": attacked_export,
        "incremental_update_manifest_path": str(manifest_path),
    }


def _edge_delta(
    clean_graph_inputs: Mapping[str, Any],
    attacked_graph_inputs: Mapping[str, Any],
) -> dict[str, Any]:
    clean_edges = _edge_weight_index(clean_graph_inputs.get("graph_edges", []))
    attacked_edges = _edge_weight_index(attacked_graph_inputs.get("graph_edges", []))
    all_keys = set(clean_edges.keys()) | set(attacked_edges.keys())
    changed = 0
    new_edges = 0
    removed_edges = 0
    total_delta = 0.0
    for key in all_keys:
        clean_weight = float(clean_edges.get(key, 0.0))
        attacked_weight = float(attacked_edges.get(key, 0.0))
        if attacked_weight > 0.0 and clean_weight == 0.0:
            new_edges += 1
        if clean_weight > 0.0 and attacked_weight == 0.0:
            removed_edges += 1
        if attacked_weight != clean_weight:
            changed += 1
            total_delta += attacked_weight - clean_weight
    return {
        "changed_edge_keys": int(changed),
        "new_edge_keys": int(new_edges),
        "removed_edge_keys": int(removed_edges),
        "total_edge_weight_delta": round(total_delta, 6),
    }


def _history_delta(
    clean_history: Mapping[Any, Any],
    attacked_history: Mapping[Any, Any],
) -> dict[str, Any]:
    clean_keys = {int(key) for key in clean_history.keys()}
    attacked_keys = {int(key) for key in attacked_history.keys()}
    changed = 0
    for key in sorted(clean_keys & attacked_keys):
        clean_neighbors = list(dict(clean_history[key]).get("neighbor_ids", []))
        attacked_neighbors = list(dict(attacked_history[key]).get("neighbor_ids", []))
        if clean_neighbors != attacked_neighbors:
            changed += 1
    return {
        "changed_history_nodes": int(changed),
        "new_history_nodes": len(attacked_keys - clean_keys),
        "removed_history_nodes": len(clean_keys - attacked_keys),
    }


def _edge_weight_index(edges: Sequence[Mapping[str, Any]]) -> dict[tuple[str, str, Any], float]:
    weights: dict[tuple[str, str, Any], float] = {}
    for edge in edges:
        src = str(edge.get("src"))
        dst = str(edge.get("dst"))
        bucket = edge.get("time_bucket")
        key = (src, dst, bucket)
        weights[key] = weights.get(key, 0.0) + float(edge.get("weight", 0.0) or 0.0)
    return weights


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(payload), ensure_ascii=False, indent=2), encoding="utf-8")
