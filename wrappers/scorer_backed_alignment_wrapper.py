"""Scorer-backed target-anchor alignment estimator."""

from __future__ import annotations

from math import exp
from typing import Any, Mapping, Sequence


def compute_scorer_backed_alignment_scores(
    graph_inputs: Mapping[str, Any],
    objective_plan: Mapping[str, Any],
    bridge_candidates: Sequence[Mapping[str, Any]] | None = None,
    timing_allocations: Sequence[Mapping[str, Any]] | None = None,
    config: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Compute scorer-backed alignment scores from graph-side victim/surrogate signals."""

    config_map = dict(config or {})
    _validate_graph_inputs(graph_inputs)
    target_item = _validate_objective_plan(objective_plan)
    anchor_rows = _collect_anchor_rows(
        objective_plan=objective_plan,
        bridge_candidates=bridge_candidates,
    )
    anchor_rows = [
        row
        for row in anchor_rows
        if row.get("anchor_id") != target_item
        and row.get("source_anchor", row.get("anchor_id")) != target_item
    ]
    if not anchor_rows:
        raise ValueError("objective_plan or bridge_candidates must provide at least one anchor candidate")

    graph_stats = _graph_stats(graph_inputs)
    preferred_items = list(objective_plan.get("preferred_items", []))
    bridge_index = _index_rows(bridge_candidates)
    timing_index = _index_rows(list(timing_allocations or []) + list(objective_plan.get("budget_plan", [])))
    weights = _normalized_weights(config_map)

    rows: list[dict[str, Any]] = []
    for anchor_row in anchor_rows:
        anchor_item = anchor_row["anchor_id"]
        bridge_row = bridge_index.get(anchor_item)
        timing_row = timing_index.get(anchor_item)

        logit_lift = _target_anchor_logit_lift(
            target_item=target_item,
            anchor_item=anchor_item,
            graph_stats=graph_stats,
        )
        embedding_proximity = _embedding_proximity(
            target_item=target_item,
            anchor_item=anchor_item,
            graph_stats=graph_stats,
        )
        local_influence = _local_graph_influence(
            target_item=target_item,
            anchor_item=anchor_item,
            graph_stats=graph_stats,
        )
        context_prior = _context_prior(
            anchor_item=anchor_item,
            preferred_items=preferred_items,
            bridge_row=bridge_row,
            timing_row=timing_row,
        )

        alignment_score = (
            weights["logit_lift"] * logit_lift
            + weights["embedding"] * embedding_proximity
            + weights["influence"] * local_influence
            + weights["context"] * context_prior
        )
        rows.append(
            {
                "target_item": target_item,
                "anchor_item": anchor_item,
                "alignment_score": round(float(alignment_score), 6),
                "score_source": "scorer_backed_graph_estimator_v1",
                "score_breakdown": {
                    "mode": "scorer_backed",
                    "logit_lift_estimate": round(float(logit_lift), 6),
                    "embedding_proximity_estimate": round(float(embedding_proximity), 6),
                    "local_graph_influence_estimate": round(float(local_influence), 6),
                    "context_prior": round(float(context_prior), 6),
                    "weights": dict(weights),
                    "estimator_manifest": {
                        "model_family": "graph_signal_surrogate",
                        "signals": [
                            "target_anchor_logit_lift_estimate",
                            "target_embedding_proximity",
                            "local_graph_influence_estimate",
                        ],
                    },
                },
            }
        )

    rows.sort(key=lambda row: (-float(row["alignment_score"]), str(row["anchor_item"])))
    return rows


def _collect_anchor_rows(
    objective_plan: Mapping[str, Any],
    bridge_candidates: Sequence[Mapping[str, Any]] | None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[Any] = set()
    for source_row in list(objective_plan.get("anchor_rows", [])) + list(objective_plan.get("anchors", [])):
        normalized = _normalize_anchor_row(source_row)
        if normalized is None or normalized["anchor_id"] in seen:
            continue
        rows.append(normalized)
        seen.add(normalized["anchor_id"])

    for source_row in bridge_candidates or []:
        normalized = _normalize_anchor_row(source_row)
        if normalized is None or normalized["anchor_id"] in seen:
            continue
        rows.append(normalized)
        seen.add(normalized["anchor_id"])

    for item_id in objective_plan.get("preferred_items", []):
        normalized = _normalize_anchor_row({"anchor_id": item_id, "source_anchor": item_id})
        if normalized is None or normalized["anchor_id"] in seen:
            continue
        rows.append(normalized)
        seen.add(normalized["anchor_id"])
    return rows


def _validate_graph_inputs(graph_inputs: Mapping[str, Any]) -> None:
    required_fields = {"graph_edges", "graph_nodes", "graph_builder_manifest"}
    if not isinstance(graph_inputs, Mapping):
        raise ValueError("graph_inputs must be a mapping")
    missing = sorted(field for field in required_fields if field not in graph_inputs)
    if missing:
        raise ValueError(f"graph_inputs is missing required fields: {', '.join(missing)}")


def _validate_objective_plan(objective_plan: Mapping[str, Any]) -> Any:
    if not isinstance(objective_plan, Mapping):
        raise ValueError("objective_plan must be a mapping")
    if "target_item" not in objective_plan:
        raise ValueError("objective_plan must contain target_item")
    return objective_plan["target_item"]


def _normalize_anchor_row(row: Mapping[str, Any] | Any) -> dict[str, Any] | None:
    if isinstance(row, Mapping):
        anchor_id = row.get("anchor_id", row.get("node_id", row.get("item_id", row.get("source_anchor"))))
        if anchor_id is None:
            return None
        normalized = dict(row)
        normalized.setdefault("anchor_id", anchor_id)
        normalized.setdefault("source_anchor", anchor_id)
        return normalized
    if row is None:
        return None
    return {"anchor_id": row, "source_anchor": row}


def _graph_stats(graph_inputs: Mapping[str, Any]) -> dict[str, Any]:
    pair_weights: dict[tuple[Any, Any], float] = {}
    degree_weights: dict[Any, float] = {}
    neighbor_weights: dict[Any, dict[Any, float]] = {}
    max_pair_weight = 0.0
    max_degree_weight = 0.0

    for row in graph_inputs.get("graph_edges", []):
        if not isinstance(row, Mapping):
            continue
        src = row.get("src")
        dst = row.get("dst")
        if src is None or dst is None:
            continue
        weight = _safe_float(row.get("weight")) or 0.0
        pair_key = _ordered_pair(src, dst)
        pair_weights[pair_key] = pair_weights.get(pair_key, 0.0) + weight
        degree_weights[src] = degree_weights.get(src, 0.0) + weight
        degree_weights[dst] = degree_weights.get(dst, 0.0) + weight
        neighbor_weights.setdefault(src, {})[dst] = neighbor_weights.setdefault(src, {}).get(dst, 0.0) + weight
        neighbor_weights.setdefault(dst, {})[src] = neighbor_weights.setdefault(dst, {}).get(src, 0.0) + weight
        max_pair_weight = max(max_pair_weight, pair_weights[pair_key])
        max_degree_weight = max(max_degree_weight, degree_weights[src], degree_weights[dst])

    total_degree = sum(degree_weights.values())
    return {
        "pair_weights": pair_weights,
        "degree_weights": degree_weights,
        "neighbor_weights": neighbor_weights,
        "max_pair_weight": max_pair_weight,
        "max_degree_weight": max_degree_weight,
        "total_degree": total_degree,
    }


def _target_anchor_logit_lift(
    target_item: Any,
    anchor_item: Any,
    graph_stats: Mapping[str, Any],
) -> float:
    pair_weights = graph_stats["pair_weights"]
    degree_weights = graph_stats["degree_weights"]
    total_degree = max(1.0, float(graph_stats["total_degree"] or 0.0))

    pair_weight = float(pair_weights.get(_ordered_pair(target_item, anchor_item), 0.0) or 0.0)
    anchor_degree = max(1.0, float(degree_weights.get(anchor_item, 0.0) or 0.0))
    target_degree = max(0.0, float(degree_weights.get(target_item, 0.0) or 0.0))

    conditional_target_prob = pair_weight / anchor_degree
    baseline_target_prob = target_degree / total_degree
    lift = conditional_target_prob - baseline_target_prob
    return _sigmoid(5.0 * lift)


def _embedding_proximity(
    target_item: Any,
    anchor_item: Any,
    graph_stats: Mapping[str, Any],
) -> float:
    neighbors = graph_stats["neighbor_weights"]
    target_neighbors = dict(neighbors.get(target_item, {}))
    anchor_neighbors = dict(neighbors.get(anchor_item, {}))
    if not target_neighbors and not anchor_neighbors:
        pair_weight = float(graph_stats["pair_weights"].get(_ordered_pair(target_item, anchor_item), 0.0) or 0.0)
        max_pair = max(1.0, float(graph_stats["max_pair_weight"] or 0.0))
        return _clamp_01(pair_weight / max_pair)

    keys = set(target_neighbors.keys()) | set(anchor_neighbors.keys())
    intersection = sum(min(target_neighbors.get(key, 0.0), anchor_neighbors.get(key, 0.0)) for key in keys)
    union = sum(max(target_neighbors.get(key, 0.0), anchor_neighbors.get(key, 0.0)) for key in keys)
    if union <= 0.0:
        return 0.0
    return _clamp_01(intersection / union)


def _local_graph_influence(
    target_item: Any,
    anchor_item: Any,
    graph_stats: Mapping[str, Any],
) -> float:
    pair_weight = float(graph_stats["pair_weights"].get(_ordered_pair(target_item, anchor_item), 0.0) or 0.0)
    max_pair = max(1.0, float(graph_stats["max_pair_weight"] or 0.0))
    direct_reach = _clamp_01(pair_weight / max_pair)

    target_neighbors = set(dict(graph_stats["neighbor_weights"].get(target_item, {})).keys())
    anchor_neighbors = set(dict(graph_stats["neighbor_weights"].get(anchor_item, {})).keys())
    union_size = len(target_neighbors | anchor_neighbors)
    if union_size <= 0:
        overlap = 0.0
    else:
        overlap = len(target_neighbors & anchor_neighbors) / union_size
    overlap = _clamp_01(overlap)

    anchor_degree = float(graph_stats["degree_weights"].get(anchor_item, 0.0) or 0.0)
    max_degree = max(1.0, float(graph_stats["max_degree_weight"] or 0.0))
    centrality = _clamp_01(anchor_degree / max_degree)

    return _clamp_01(0.45 * direct_reach + 0.35 * overlap + 0.20 * centrality)


def _context_prior(
    anchor_item: Any,
    preferred_items: Sequence[Any],
    bridge_row: Mapping[str, Any] | None,
    timing_row: Mapping[str, Any] | None,
) -> float:
    bridge_score = _safe_float((bridge_row or {}).get("bridge_score")) or 0.0
    structural_score = _safe_float((bridge_row or {}).get("structural_score")) or 0.0
    temporal_score = _safe_float((timing_row or {}).get("temporal_score")) or 0.0
    planning_score = _safe_float((timing_row or {}).get("planning_score")) or 0.0

    preference_score = 0.0
    preferred = list(preferred_items or [])
    if anchor_item in preferred and preferred:
        preference_score = 1.0 - (preferred.index(anchor_item) / max(1, len(preferred)))

    return _clamp_01(
        0.30 * _clamp_01(bridge_score)
        + 0.25 * _clamp_01(structural_score)
        + 0.25 * _clamp_01(temporal_score)
        + 0.10 * _clamp_01(planning_score)
        + 0.10 * _clamp_01(preference_score)
    )


def _index_rows(rows: Sequence[Mapping[str, Any]] | None) -> dict[Any, dict[str, Any]]:
    indexed: dict[Any, dict[str, Any]] = {}
    for row in rows or []:
        if not isinstance(row, Mapping):
            continue
        key = row.get("source_anchor", row.get("anchor_id", row.get("node_id", row.get("item_id"))))
        if key is None:
            continue
        indexed[key] = dict(row)
    return indexed


def _normalized_weights(config: Mapping[str, Any]) -> dict[str, float]:
    raw_weights = {
        "logit_lift": _safe_float(config.get("scorer_backed_logit_weight")) or 0.4,
        "embedding": _safe_float(config.get("scorer_backed_embedding_weight")) or 0.3,
        "influence": _safe_float(config.get("scorer_backed_influence_weight")) or 0.2,
        "context": _safe_float(config.get("scorer_backed_context_weight")) or 0.1,
    }
    safe_weights = {key: max(0.0, value) for key, value in raw_weights.items()}
    total = sum(safe_weights.values()) or 1.0
    return {
        key: round(float(value / total), 6)
        for key, value in safe_weights.items()
    }


def _sigmoid(value: float) -> float:
    return _clamp_01(1.0 / (1.0 + exp(-float(value))))


def _ordered_pair(left: Any, right: Any) -> tuple[Any, Any]:
    if str(left) <= str(right):
        return left, right
    return right, left


def _safe_float(value: Any) -> float | None:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _clamp_01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))
