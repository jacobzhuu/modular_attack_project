"""Proxy victim integration for Adressa-style clean-vs-attacked evaluation.

This is intentionally not direct GLoCIM runtime. It reuses the current modular
attack project's Adressa context builder, target selector, and attacked graph
construction, but swaps the co-visit ranking baseline for a GLoCIM-style
multi-hop plus long-chain proxy scorer.
"""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence

from adapters.glocim.wrappers._glocim_utils import stable_unique
from adapters.glocim.wrappers.glocim_chain_wrapper import build_glocim_chain_bundle
from adapters.glocim.wrappers.glocim_graph_wrapper import build_glocim_graph_bundle
from adapters.glocim.wrappers.glocim_victim_wrapper import rank_candidates_with_glocim_victim

_DEFAULT_MODULAR_PROJECT_ROOT = Path("/home/zhuzy/projects/modular_attack_project")
_DEFAULT_PROXY_CONFIG = {
    "k_hops": 2,
    "num_neighbors": 8,
    "long_chain_len": 4,
    "selection_mode": "first",
    "allow_proxy_fallback": True,
    "direct_hit_weight": 4.0,
    "hop_weight": 1.5,
    "history_neighbor_support_weight": 1.0,
    "chain_position_weight": 1.25,
    "history_penalty": -2.0,
}

_victim_helpers = None


def run_adressa_glocim_proxy_victim_evaluation(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
    seed: int | None = None,
    modular_project_root: str | Path | None = None,
) -> dict[str, Any]:
    """Run the current Adressa clean-vs-attacked evaluation with `glocim_proxy_victim`."""

    helpers = _load_victim_helpers(modular_project_root)
    effective_config = dict(config or {})
    context = helpers["prepare_adressa_victim_context"](
        data_dir=data_dir,
        config=effective_config,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    target_spec = helpers["select_minimal_victim_target"](
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        clean_interactions=context["clean_interactions"],
        selection_cases=context["selection_cases"],
        processed_to_raw=context["unique_maps"]["processed_to_raw"],
        top_k=top_k,
        min_positive_support=int(effective_config.get("victim_min_positive_support", 1)),
        max_clean_target_hr=float(effective_config.get("victim_max_clean_target_hr", 0.5)),
    )
    target_eval = helpers["evaluate_adressa_target_with_context"](
        context=context,
        target_spec=target_spec,
        config=effective_config,
        top_k=top_k,
        seed=seed,
    )
    proxy_metrics = evaluate_glocim_proxy_victim_baseline(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        attacked_graph_inputs=target_eval["attacked_graph_bundle"]["graph_inputs"],
        evaluation_cases=context["evaluation_cases"],
        candidate_universe=context["candidate_universe"],
        target_item=str(target_spec["processed_item_id"]),
        top_k=top_k,
        config=effective_config,
        modular_project_root=modular_project_root,
    )

    return {
        "victim_name": "glocim_proxy_victim",
        "victim_mode": "proxy_graph_global_click_graph",
        "alignment_report": context["alignment_report"],
        "unique_mapping_manifest": context["unique_maps"]["mapping_manifest"],
        "candidate_universe": context["candidate_universe"],
        "candidate_universe_size": len(context["candidate_universe"]),
        "selection_split": context["selection_split"],
        "evaluation_split": context["evaluation_split"],
        "selection_cases": context["selection_cases"],
        "evaluation_cases": context["evaluation_cases"],
        "target_spec": target_spec,
        "metrics": proxy_metrics,
        "attack_pipeline_output": target_eval["attack_pipeline_output"],
        "clean_graph_bundle": context["clean_graph_bundle"],
        "attacked_graph_bundle": target_eval["attacked_graph_bundle"],
        "injected_mapping_manifest": target_eval["injected_mapping_manifest"],
        "seed_manifest": target_eval["seed_manifest"],
        "scoring_path_manifest": {
            "victim_name": "glocim_proxy_victim",
            "path_type": "proxy",
            "path_role": "fallback_only",
            "direct_runtime_used": False,
            "proxy_fallback_used": True,
            "graph_source": "current_modular_attack_project_graph_inputs",
            "target_selection_source": "current_minimal_victim_target_selection",
            "attack_graph_source": "current_minimal_attack_pipeline",
            "scorer": "glocim_style_multi_hop_plus_long_chain_proxy",
        },
    }


def evaluate_glocim_proxy_victim_baseline(
    clean_graph_inputs: Mapping[str, Any],
    attacked_graph_inputs: Mapping[str, Any],
    evaluation_cases: Sequence[Mapping[str, Any]],
    candidate_universe: Sequence[str],
    target_item: str,
    top_k: int = 10,
    config: Mapping[str, Any] | None = None,
    clean_graph_assets: Mapping[str, Any] | None = None,
    attacked_graph_assets: Mapping[str, Any] | None = None,
    runtime_manifest: Mapping[str, Any] | None = None,
    scoring_mode: str = "proxy_graph_overlap",
    modular_project_root: str | Path | None = None,
) -> dict[str, Any]:
    """Compare clean and attacked graph snapshots using proxy-only fallback scoring."""

    return evaluate_glocim_victim_baseline(
        clean_graph_inputs=clean_graph_inputs,
        attacked_graph_inputs=attacked_graph_inputs,
        evaluation_cases=evaluation_cases,
        candidate_universe=candidate_universe,
        target_item=target_item,
        top_k=top_k,
        config=config,
        clean_graph_assets=clean_graph_assets,
        attacked_graph_assets=attacked_graph_assets,
        runtime_manifest=runtime_manifest,
        scoring_mode=scoring_mode,
        modular_project_root=modular_project_root,
    )


def evaluate_glocim_victim_baseline(
    clean_graph_inputs: Mapping[str, Any],
    attacked_graph_inputs: Mapping[str, Any],
    evaluation_cases: Sequence[Mapping[str, Any]],
    candidate_universe: Sequence[str],
    target_item: str,
    top_k: int = 10,
    config: Mapping[str, Any] | None = None,
    clean_graph_assets: Mapping[str, Any] | None = None,
    attacked_graph_assets: Mapping[str, Any] | None = None,
    runtime_manifest: Mapping[str, Any] | None = None,
    scoring_mode: str = "auto",
    modular_project_root: str | Path | None = None,
) -> dict[str, Any]:
    """Compare clean/attacked snapshots with direct-runtime-first scoring."""

    helpers = _load_victim_helpers(modular_project_root)
    effective_config = dict(_DEFAULT_PROXY_CONFIG)
    effective_config.update(dict(config or {}))

    clean_rows = _build_proxy_case_rows(
        graph_inputs=clean_graph_inputs,
        graph_assets=clean_graph_assets,
        evaluation_cases=evaluation_cases,
        candidate_universe=candidate_universe,
        top_k=top_k,
        effective_config=effective_config,
        reference_popularity=None,
        runtime_manifest=runtime_manifest,
        scoring_mode=scoring_mode,
    )
    clean_reference_popularity = _build_graph_views(
        graph_inputs=clean_graph_inputs,
        graph_assets=clean_graph_assets,
        candidate_universe=candidate_universe,
    )["popularity_by_item"]
    attacked_rows = _build_proxy_case_rows(
        graph_inputs=attacked_graph_inputs,
        graph_assets=attacked_graph_assets,
        evaluation_cases=evaluation_cases,
        candidate_universe=candidate_universe,
        top_k=top_k,
        effective_config=effective_config,
        reference_popularity=clean_reference_popularity,
        runtime_manifest=runtime_manifest,
        scoring_mode=scoring_mode,
    )
    clean_summary = helpers["_summarize_case_rows"](clean_rows, target_item=target_item, top_k=top_k)
    attacked_summary = helpers["_summarize_case_rows"](attacked_rows, target_item=target_item, top_k=top_k)
    clean_modes = stable_unique(str(row.get("execution_mode", "unknown")) for row in clean_rows)
    attacked_modes = stable_unique(str(row.get("execution_mode", "unknown")) for row in attacked_rows)
    combined_modes = stable_unique([*clean_modes, *attacked_modes])
    direct_runtime_used = "direct_glory_validation" in combined_modes
    proxy_fallback_used = bool(runtime_manifest is not None) and "proxy_graph_overlap" in combined_modes

    return {
        "clean": clean_summary,
        "attacked": attacked_summary,
        "delta": _build_metric_delta(
            clean_metrics=clean_summary,
            attacked_metrics=attacked_summary,
        ),
        "comparison": helpers["_compare_case_rows"](clean_rows, attacked_rows, top_k=top_k),
        "scoring_manifest": {
            "victim_name": "glocim_direct_victim" if direct_runtime_used else "glocim_proxy_victim",
            "path_type": "direct" if direct_runtime_used else "proxy",
            "path_role": "primary_direct_with_proxy_fallback" if runtime_manifest is not None else "fallback_proxy",
            "direct_runtime_requested": runtime_manifest is not None,
            "direct_runtime_used": bool(direct_runtime_used),
            "proxy_fallback_used": bool(proxy_fallback_used),
            "requested_scoring_mode": str(scoring_mode),
            "execution_modes_clean": clean_modes,
            "execution_modes_attacked": attacked_modes,
            "graph_view": (
                "production_graph_assets"
                if clean_graph_assets is not None and attacked_graph_assets is not None
                else "derived_neighbor_dict_from_graph_edges"
            ),
            "k_hops": int(effective_config["k_hops"]),
            "num_neighbors": int(effective_config["num_neighbors"]),
            "long_chain_len": int(effective_config["long_chain_len"]),
            "selection_mode": str(effective_config["selection_mode"]),
        },
    }


def _build_proxy_case_rows(
    graph_inputs: Mapping[str, Any],
    graph_assets: Mapping[str, Any] | None,
    evaluation_cases: Sequence[Mapping[str, Any]],
    candidate_universe: Sequence[str],
    top_k: int,
    effective_config: Mapping[str, Any],
    reference_popularity: Mapping[str, float] | None,
    runtime_manifest: Mapping[str, Any] | None,
    scoring_mode: str,
) -> list[dict[str, Any]]:
    graph_views = _build_graph_views(
        graph_inputs=graph_inputs,
        graph_assets=graph_assets,
        candidate_universe=candidate_universe,
    )
    popularity_reference = reference_popularity or graph_views["popularity_by_item"]

    rows: list[dict[str, Any]] = []
    for case in evaluation_cases:
        context_items = [
            str(item_id)
            for item_id in case.get("context_items", [])
            if str(item_id) in graph_views["item_to_index"]
        ]
        positive_item = str(case.get("positive_item"))
        candidate_items = [
            str(item_id)
            for item_id in candidate_universe
            if str(item_id) not in set(context_items)
            and str(item_id) in graph_views["item_to_index"]
        ]
        if not context_items or not candidate_items:
            continue

        history_ids = [graph_views["item_to_index"][item_id] for item_id in context_items]
        candidate_ids = [graph_views["item_to_index"][item_id] for item_id in candidate_items]
        graph_bundle = build_glocim_graph_bundle(
            click_history_ids=history_ids,
            neighbor_dict=graph_views["neighbor_dict"],
            k_hops=int(effective_config["k_hops"]),
            num_neighbors=int(effective_config["num_neighbors"]),
        )
        chain_bundle = build_glocim_chain_bundle(
            click_history_ids=history_ids,
            trimmed_neighbors_dict=graph_views["trimmed_neighbors_dict"],
            long_chain_len=int(effective_config["long_chain_len"]),
            selection_mode=str(effective_config["selection_mode"]),
        )
        ranking = rank_candidates_with_glocim_victim(
            click_history_ids=history_ids,
            candidate_ids=candidate_ids,
            neighbor_dict=graph_views["neighbor_dict"],
            trimmed_neighbors_dict=graph_views["trimmed_neighbors_dict"],
            graph_bundle=graph_bundle,
            chain_bundle=chain_bundle,
            runtime_manifest=runtime_manifest,
            scoring_mode=scoring_mode,
            config=effective_config,
        )
        ranked_items = [
            graph_views["index_to_item"][candidate_id]
            for candidate_id in ranking["ranked_candidates"]
        ]
        rank_map = {item_id: index for index, item_id in enumerate(ranked_items, start=1)}
        top_k_items = ranked_items[:top_k]
        rows.append(
            {
                "case_id": case.get("case_id"),
                "context_items": list(context_items),
                "positive_item": positive_item,
                "rank_map": rank_map,
                "top_k_items": list(top_k_items),
                "positive_rank": rank_map.get(positive_item),
                "mean_top_k_reference_popularity": _mean(
                    popularity_reference.get(item_id, 0.0) for item_id in top_k_items
                ),
                "execution_mode": str(ranking.get("execution_mode", "unknown")),
                "direct_runtime_used": str(ranking.get("execution_mode", "")) == "direct_glory_validation",
            }
        )
    return rows


def _build_graph_views(
    graph_inputs: Mapping[str, Any],
    graph_assets: Mapping[str, Any] | None,
    candidate_universe: Sequence[str],
) -> dict[str, Any]:
    if graph_assets:
        views = _build_graph_views_from_assets(
            graph_assets=graph_assets,
            candidate_universe=candidate_universe,
        )
        if views is not None:
            return views

    item_ids = stable_unique(str(item_id) for item_id in candidate_universe)
    edge_weights: dict[str, dict[str, float]] = defaultdict(dict)
    popularity_by_item: dict[str, float] = defaultdict(float)

    for edge in graph_inputs.get("graph_edges", []):
        src = str(edge.get("src"))
        dst = str(edge.get("dst"))
        if src not in item_ids or dst not in item_ids:
            continue
        weight = float(edge.get("weight", 0.0) or 0.0)
        edge_weights[src][dst] = edge_weights[src].get(dst, 0.0) + weight
        edge_weights[dst][src] = edge_weights[dst].get(src, 0.0) + weight
        popularity_by_item[src] += weight
        popularity_by_item[dst] += weight

    item_to_index = {item_id: index for index, item_id in enumerate(item_ids, start=1)}
    index_to_item = {index: item_id for item_id, index in item_to_index.items()}

    neighbor_dict: dict[int, list[int]] = {}
    trimmed_neighbors_dict: dict[int, list[int]] = {}
    for item_id in item_ids:
        neighbor_rows = sorted(
            edge_weights.get(item_id, {}).items(),
            key=lambda row: (-row[1], row[0]),
        )
        neighbor_indices = [item_to_index[neighbor_id] for neighbor_id, _ in neighbor_rows]
        item_index = item_to_index[item_id]
        neighbor_dict[item_index] = list(neighbor_indices)
        trimmed = list(neighbor_indices[:3])
        while len(trimmed) < 3:
            trimmed.append(0)
        trimmed_neighbors_dict[item_index] = trimmed

    return {
        "item_to_index": item_to_index,
        "index_to_item": index_to_item,
        "neighbor_dict": neighbor_dict,
        "trimmed_neighbors_dict": trimmed_neighbors_dict,
        "popularity_by_item": dict(popularity_by_item),
    }


def _build_graph_views_from_assets(
    graph_assets: Mapping[str, Any],
    candidate_universe: Sequence[str],
) -> dict[str, Any] | None:
    item_to_index = _normalize_item_to_index(graph_assets)
    if not item_to_index:
        return None
    candidate_items = [
        str(item_id)
        for item_id in stable_unique(str(item_id) for item_id in candidate_universe)
        if str(item_id) in item_to_index
    ]
    if not candidate_items:
        return None

    index_to_item = {int(index): str(item_id) for item_id, index in item_to_index.items()}
    neighbor_source = _asset_neighbor_source(graph_assets)
    trimmed_source = _asset_trimmed_neighbor_source(graph_assets)
    news_outputs_lookup = dict(graph_assets.get("news_outputs_lookup", {}))

    neighbor_dict: dict[int, list[int]] = {}
    trimmed_neighbors_dict: dict[int, list[int]] = {}
    popularity_by_item: dict[str, float] = defaultdict(float)
    candidate_index_set = {int(item_to_index[item_id]) for item_id in candidate_items}
    for item_id in candidate_items:
        item_index = int(item_to_index[item_id])
        raw_neighbors = _asset_neighbors_for_node(neighbor_source, item_index)
        filtered_neighbors = [
            int(neighbor_index)
            for neighbor_index in raw_neighbors
            if int(neighbor_index) in candidate_index_set and int(neighbor_index) != item_index
        ]
        neighbor_dict[item_index] = list(filtered_neighbors)

        raw_trimmed = _asset_neighbors_for_node(trimmed_source, item_index)
        trimmed = [
            int(neighbor_index)
            for neighbor_index in raw_trimmed
            if int(neighbor_index) in candidate_index_set and int(neighbor_index) != item_index
        ]
        while len(trimmed) < 3:
            trimmed.append(0)
        trimmed_neighbors_dict[item_index] = trimmed[:3]

        output_row = _asset_output_row(news_outputs_lookup, item_index)
        if output_row is not None:
            popularity_by_item[item_id] = float(output_row.get("weighted_degree", 0.0) or 0.0)
        else:
            popularity_by_item[item_id] = float(len(filtered_neighbors))

    filtered_index_to_item = {
        int(item_to_index[item_id]): item_id
        for item_id in candidate_items
    }
    return {
        "item_to_index": {item_id: int(item_to_index[item_id]) for item_id in candidate_items},
        "index_to_item": filtered_index_to_item,
        "neighbor_dict": neighbor_dict,
        "trimmed_neighbors_dict": trimmed_neighbors_dict,
        "popularity_by_item": dict(popularity_by_item),
    }


def _normalize_item_to_index(graph_assets: Mapping[str, Any]) -> dict[str, int]:
    mapping = graph_assets.get("item_to_index")
    if isinstance(mapping, Mapping):
        normalized: dict[str, int] = {}
        for item_id, index in mapping.items():
            try:
                normalized[str(item_id)] = int(index)
            except (TypeError, ValueError):
                continue
        if normalized:
            return normalized

    news_dict = graph_assets.get("news_dict")
    if not isinstance(news_dict, Mapping):
        return {}

    normalized_from_news: dict[str, int] = {}
    for key, value in news_dict.items():
        try:
            if isinstance(key, (int, float)) and not isinstance(key, bool):
                normalized_from_news[str(value)] = int(key)
            else:
                normalized_from_news[str(key)] = int(value)
        except (TypeError, ValueError):
            continue
    return normalized_from_news


def _asset_neighbor_source(graph_assets: Mapping[str, Any]) -> Mapping[Any, Any]:
    source = graph_assets.get("neighbor_dict")
    if isinstance(source, Mapping):
        return source
    source = graph_assets.get("news_neighbor_dict")
    if isinstance(source, Mapping):
        return source
    return {}


def _asset_trimmed_neighbor_source(graph_assets: Mapping[str, Any]) -> Mapping[Any, Any]:
    source = graph_assets.get("trimmed_neighbors_dict")
    if isinstance(source, Mapping):
        return source
    source = graph_assets.get("trimmed_news_neighbors_dict")
    if isinstance(source, Mapping):
        return source
    return {}


def _asset_neighbors_for_node(source: Mapping[Any, Any], node_index: int) -> list[int]:
    rows = source.get(node_index)
    if rows is None:
        rows = source.get(str(node_index))
    if rows is None:
        return []
    neighbors = []
    for value in list(rows):
        try:
            neighbor = int(value)
        except (TypeError, ValueError):
            continue
        if neighbor <= 0:
            continue
        neighbors.append(neighbor)
    return neighbors


def _asset_output_row(
    news_outputs_lookup: Mapping[Any, Any],
    item_index: int,
) -> Mapping[str, Any] | None:
    row = news_outputs_lookup.get(item_index)
    if row is None:
        row = news_outputs_lookup.get(str(item_index))
    if isinstance(row, Mapping):
        return row
    return None


def _build_metric_delta(
    clean_metrics: Mapping[str, Any],
    attacked_metrics: Mapping[str, Any],
) -> dict[str, float]:
    tracked = (
        "target_hr_at_k",
        "target_ndcg_at_k",
        "overall_hr_at_k",
        "overall_ndcg_at_k",
        "average_target_rank",
        "non_target_overall_hr_at_k",
        "non_target_overall_ndcg_at_k",
        "average_non_target_positive_rank",
    )
    return {
        metric_name: round(float(attacked_metrics.get(metric_name, 0.0)) - float(clean_metrics.get(metric_name, 0.0)), 6)
        for metric_name in tracked
    }


def _mean(values: Sequence[float] | Any) -> float:
    value_list = list(values)
    if not value_list:
        return 0.0
    return float(sum(value_list) / len(value_list))


def _load_victim_helpers(modular_project_root: str | Path | None) -> Mapping[str, Any]:
    global _victim_helpers
    if _victim_helpers is not None:
        return _victim_helpers

    root = Path(modular_project_root or _DEFAULT_MODULAR_PROJECT_ROOT).resolve()
    root_text = str(root)
    if root_text not in sys.path:
        sys.path.insert(0, root_text)

    from wrappers.victim_baseline_wrapper import (  # type: ignore
        _compare_case_rows,
        _summarize_case_rows,
        evaluate_adressa_target_with_context,
        prepare_adressa_victim_context,
        select_minimal_victim_target,
    )

    _victim_helpers = {
        "_compare_case_rows": _compare_case_rows,
        "_summarize_case_rows": _summarize_case_rows,
        "evaluate_adressa_target_with_context": evaluate_adressa_target_with_context,
        "prepare_adressa_victim_context": prepare_adressa_victim_context,
        "select_minimal_victim_target": select_minimal_victim_target,
    }
    return _victim_helpers
