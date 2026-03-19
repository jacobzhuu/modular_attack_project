"""Minimal heuristic-mode attack pipeline for the current unified wrappers."""

from collections import Counter, defaultdict
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from interfaces.attack_contracts import (
    AttackBudget,
    VictimRuntimeBundle,
    resolve_attack_budget,
    resolve_victim_runtime_bundle,
)
from wrappers import (
    apply_payload_to_graph_inputs,
    build_hybrid_anchor_candidates,
    compute_alignment_scores,
    compute_ddsp_objective,
    generate_ddsp_sequences,
    rerank_ddsp_sequences,
    run_bridge_structure_modeling,
    run_timing_budget_allocation,
    write_ddsp_payload,
    write_payload_to_interactions,
)

_CONFIG_PATH = Path(__file__).resolve().parents[1] / "configs" / "pipeline_default.json"
_FALLBACK_CONFIG = {
    "attack_protocol": "repeat_legacy",
    "alignment_mode": "heuristic",
    "bridge_mode": "full",
    "graph_mode": "co_visit_item_item",
    "rerank_mode": "on",
    "timing_mode": "full",
    "time_bucket_mode": "fixed_window",
    "bucket_size": 3600,
    "history_time_mode": "fixed_backward_step",
    "history_step_seconds": 60,
    "positive_impression_step_seconds": 1,
    "injected_time_alignment_mode": "anchor_event_time",
    "total_budget": 6,
    "max_anchors": 2,
    "default_window_id": 0,
    "default_event_time": 0,
}


def run_minimal_attack_pipeline(
    base_interactions: Sequence[Mapping[str, Any]],
    target_item: Any,
    config: Mapping[str, Any] | None = None,
    attack_budget: AttackBudget | Mapping[str, Any] | None = None,
    victim_runtime_bundle: VictimRuntimeBundle | Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Run the smallest end-to-end heuristic pipeline without victim retraining.

    The current "complete loop" means:

    - bridge candidate selection
    - timing allocation
    - heuristic alignment scoring
    - DDSP objective / sequence / rerank / writer
    - payload -> interactions -> graph inputs

    It does not include victim retraining or a full DDSP training loop.
    """

    config_map = dict(config or {})
    raw_attack_budget = (
        attack_budget
        if attack_budget is not None
        else config_map.get("attack_budget")
    )
    if raw_attack_budget is not None:
        resolved_attack_budget = resolve_attack_budget(
            attack_budget=raw_attack_budget,
            config=config_map,
        )
        effective_config = _build_effective_config(config_map, attack_budget=resolved_attack_budget)
        attack_budget_source = "explicit_contract"
    else:
        effective_config = _build_effective_config(config_map, attack_budget=None)
        resolved_attack_budget = resolve_attack_budget(config=effective_config)
        attack_budget_source = "legacy_projection"
    resolved_runtime_bundle = resolve_victim_runtime_bundle(
        runtime_bundle=(
            victim_runtime_bundle
            if victim_runtime_bundle is not None
            else config_map.get("victim_runtime_bundle")
        ),
        runtime_manifest=config_map.get("runtime_manifest"),
    )
    target_id = _normalize_target_item(target_item)
    base_rows = _normalize_base_interactions(base_interactions)
    bridge_graph = _build_bridge_graph_edges(base_rows)
    bridge_candidates = _resolve_bridge_candidates(
        base_rows=base_rows,
        bridge_graph=bridge_graph,
        target_item=target_id,
        config=effective_config,
    )
    timing_allocations = _resolve_timing_allocations(
        base_rows=base_rows,
        bridge_candidates=bridge_candidates,
        config=effective_config,
    )
    anchor_rows, budget_plan, pre_objective_plan = _build_payload_inputs(
        target_item=target_id,
        bridge_candidates=bridge_candidates,
        timing_allocations=timing_allocations,
        config=effective_config,
    )
    optional_context = {
        **_build_optional_context(
            base_rows=base_rows,
            target_item=target_id,
            bridge_candidates=bridge_candidates,
            anchor_rows=anchor_rows,
            config=effective_config,
        ),
        **dict(effective_config.get("optional_context", {})),
    }
    graph_inputs = apply_payload_to_graph_inputs(
        base_interactions=base_rows,
        injected_interactions=[],
        config=effective_config,
    )["graph_inputs"]
    alignment_mode = str(effective_config.get("alignment_mode", "heuristic")).strip().lower()
    alignment_scores: list[dict[str, Any]] = []
    if alignment_mode != "off":
        alignment_scores = compute_alignment_scores(
            graph_inputs=graph_inputs,
            objective_plan=pre_objective_plan,
            bridge_candidates=bridge_candidates,
            timing_allocations=timing_allocations,
            config={"mode": alignment_mode, **effective_config},
        )
    objective_plan = compute_ddsp_objective(
        target_item=target_id,
        anchors=anchor_rows,
        budget_plan=budget_plan,
        config=effective_config,
        optional_context=optional_context,
        alignment_scores=alignment_scores,
    )
    sequence_rows = generate_ddsp_sequences(
        target_item=target_id,
        anchors=anchor_rows,
        budget_plan=budget_plan,
        config={**effective_config, "skip_internal_rerank": True},
        optional_context=optional_context,
        objective_plan=objective_plan,
    )
    rerank_mode = str(effective_config.get("rerank_mode", "on")).strip().lower()
    reranked_rows = list(sequence_rows)
    if rerank_mode != "off":
        reranked_rows = rerank_ddsp_sequences(
            sequence_rows=sequence_rows,
            objective_plan=objective_plan,
            config=effective_config,
        )
    payload_output = write_ddsp_payload(
        payload_rows=reranked_rows,
        config=effective_config,
        output_dir=effective_config.get("output_dir"),
    )
    injected_interactions = write_payload_to_interactions(
        payload_records=payload_output["payload_records"],
        base_schema=effective_config.get("base_schema"),
        config=effective_config,
    )
    graph_update_output = apply_payload_to_graph_inputs(
        base_interactions=base_rows,
        injected_interactions=injected_interactions,
        config=effective_config,
    )

    return {
        "bridge_candidates": bridge_candidates,
        "timing_allocations": timing_allocations,
        "alignment_scores": alignment_scores,
        "objective_plan": objective_plan,
        "sequence_rows": sequence_rows,
        "payload_records": payload_output["payload_records"],
        "payload_manifest": payload_output["payload_manifest"],
        "protocol_manifest": {
            "attack_protocol": effective_config.get("attack_protocol", "repeat_legacy"),
            "bridge_mode": effective_config.get("bridge_mode", "full"),
            "timing_mode": effective_config.get("timing_mode", "full"),
            "alignment_mode": alignment_mode,
            "rerank_mode": rerank_mode,
            "support_budget_per_anchor": effective_config.get("support_budget_per_anchor"),
        },
        "injected_interactions": injected_interactions,
        "graph_inputs": graph_update_output["graph_inputs"],
        "graph_update_manifest": graph_update_output["graph_update_manifest"],
        "attack_budget_manifest": resolved_attack_budget.to_dict(),
        "attack_budget_source": attack_budget_source,
        "victim_runtime_bundle_manifest": (
            resolved_runtime_bundle.to_dict()
            if resolved_runtime_bundle is not None
            else None
        ),
    }


def _build_effective_config(
    config: Mapping[str, Any] | None,
    attack_budget: AttackBudget | None = None,
) -> dict[str, Any]:
    """Merge caller config on top of the committed pipeline defaults."""

    merged = dict(_load_default_config())
    merged.update(dict(config or {}))
    merged.pop("attack_budget", None)
    merged.pop("victim_runtime_bundle", None)
    if attack_budget is not None:
        # Save caller's explicit target-control knobs before budget overrides
        caller_config = dict(config or {})
        _target_control_keys = (
            "target_fraction_in_payload",
            "target_repeat_bias",
            "max_target_rows_per_anchor",
            "max_target_rows",
            "target_fraction_schedule",
            "target_repeat_bias_schedule",
            "target_rows_per_anchor_schedule",
            "planning_alignment_weight",
            "planning_classic_overlap_bonus",
            "keep_alignment_weight",
            "keep_planning_weight",
            "keep_classic_overlap_weight",
            "keep_anchor_novelty_weight",
            "keep_repeat_decay",
            "bridge_mode",
            "hybrid_classic_anchor_count",
            "hybrid_classic_neighbor_pool",
            "bridge_candidate_pool_size",
            "anchor_selection_alignment_weight",
        )
        caller_target_overrides = {
            k: caller_config[k] for k in _target_control_keys if k in caller_config
        }
        merged.update(attack_budget.to_config_overrides())
        # Re-apply caller's explicit target-control knobs; when the caller
        # specifies fraction-based control, remove budget-derived max_target_rows
        # so the reranker's fraction logic determines the target cap.
        if caller_target_overrides:
            merged.update(caller_target_overrides)
            if "target_fraction_in_payload" in caller_target_overrides:
                merged.pop("max_target_rows", None)
            if "target_fraction_schedule" in caller_target_overrides:
                merged.pop("max_target_rows", None)
    merged.setdefault("attack_protocol", "repeat_legacy")
    merged.setdefault("alignment_mode", "heuristic")
    merged.setdefault("bridge_mode", "full")
    merged.setdefault("timing_mode", "full")
    merged.setdefault("rerank_mode", "on")
    if merged.get("time_bucket_size") is None and merged.get("bucket_size") is not None:
        merged["time_bucket_size"] = merged.get("bucket_size")
    if merged.get("bucket_size") is None and merged.get("time_bucket_size") is not None:
        merged["bucket_size"] = merged.get("time_bucket_size")
    if str(merged.get("attack_protocol", "repeat_legacy")).strip().lower() == "diverse_support_v1":
        support_budget = merged.get("support_budget_per_anchor", merged.get("sequence_repeats_per_anchor", 1))
        try:
            merged["support_budget_per_anchor"] = max(1, int(support_budget))
        except (TypeError, ValueError):
            merged["support_budget_per_anchor"] = 1
        merged["total_budget"] = max(
            1,
            int(merged["support_budget_per_anchor"]) * max(1, int(merged.get("max_anchors", 2))),
        )
    return merged


def _load_default_config() -> dict[str, Any]:
    """Load the committed pipeline defaults with a small fallback."""

    try:
        loaded = json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        loaded = {}
    defaults = dict(_FALLBACK_CONFIG)
    defaults.update(loaded)
    return defaults


def _normalize_target_item(target_item: Any) -> Any:
    """Normalize a target item from a scalar or a small mapping."""

    if isinstance(target_item, Mapping):
        for key in ("target_item", "item_id", "id"):
            if key in target_item:
                return target_item[key]
    if target_item is None:
        raise ValueError("target_item must not be None")
    return target_item


def _normalize_base_interactions(
    base_interactions: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Validate the minimal interaction schema required by the pipeline."""

    rows = [dict(row) for row in base_interactions or []]
    if not rows:
        raise ValueError("base_interactions must contain at least one record")
    required_fields = {"user_id", "item_id", "timestamp"}
    for index, row in enumerate(rows):
        missing = sorted(field for field in required_fields if field not in row)
        if missing:
            raise ValueError(f"base_interactions[{index}] is missing required fields: {', '.join(missing)}")
        row.setdefault("source", "organic")
        row.setdefault("role", "organic")
    return rows


def _build_bridge_graph_edges(
    base_interactions: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Project interactions into a minimal user-item edge table for bridge scoring."""

    return [
        {"src": row["user_id"], "dst": row["item_id"]}
        for row in base_interactions
    ]


def _resolve_bridge_candidates(
    base_rows: Sequence[Mapping[str, Any]],
    bridge_graph: Sequence[Mapping[str, Any]],
    target_item: Any,
    config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Resolve bridge candidates under the requested bridge-mode setting."""

    bridge_mode = str(config.get("bridge_mode", "full")).strip().lower()
    if bridge_mode == "popularity_only":
        return _popularity_bridge_candidates(base_rows, target_item=target_item, config=config)
    bridge_rows = run_bridge_structure_modeling(
        graph_structure=bridge_graph,
        node_metadata=None,
        edge_metadata=None,
        config=config,
    )
    bridge_candidates = _filter_bridge_candidates(
        bridge_rows, base_rows=base_rows, target_item=target_item, config=config,
    )
    if bridge_mode == "hybrid_classic":
        return build_hybrid_anchor_candidates(
            base_rows=base_rows,
            target_item=target_item,
            bridge_candidates=bridge_candidates,
            config=config,
        )
    return bridge_candidates


def _filter_bridge_candidates(
    bridge_rows: Sequence[Mapping[str, Any]],
    base_rows: Sequence[Mapping[str, Any]],
    target_item: Any,
    config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Keep item-side bridge candidates and drop the target item when possible."""

    item_ids = {row["item_id"] for row in base_rows}
    candidate_rows = [dict(row) for row in bridge_rows if row.get("node_id") in item_ids and row.get("node_id") != target_item]
    candidate_rows.sort(
        key=lambda row: (
            _safe_float(row.get("structural_score")),
            _safe_float(row.get("bridge_score")),
            _safe_float(row.get("attraction_score")),
        ),
        reverse=True,
    )
    max_anchors = max(1, int(config.get("max_anchors", 2)))
    if candidate_rows:
        return candidate_rows[:max_anchors]

    fallback_rows = [dict(row) for row in bridge_rows if row.get("node_id") in item_ids]
    fallback_rows.sort(
        key=lambda row: (
            _safe_float(row.get("structural_score")),
            _safe_float(row.get("bridge_score")),
        ),
        reverse=True,
    )
    if not fallback_rows:
        raise ValueError("no item-like bridge candidates could be derived from base_interactions")
    return fallback_rows[:max_anchors]


def _popularity_bridge_candidates(
    base_rows: Sequence[Mapping[str, Any]],
    target_item: Any,
    config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Build popularity-only bridge candidates for the ablation path."""

    counts: Counter[Any] = Counter(row["item_id"] for row in base_rows if row.get("item_id") != target_item)
    max_count = max(counts.values(), default=1)
    max_anchors = max(1, int(config.get("max_anchors", 2)))
    ranked = sorted(counts.items(), key=lambda item: (-item[1], str(item[0])))
    return [
        {
            "node_id": item_id,
            "community_id": None,
            "bridge_score": 0.0,
            "attraction_score": round(float(count) / float(max_count), 6),
            "structural_score": round(float(count) / float(max_count), 6),
        }
        for item_id, count in ranked[:max_anchors]
    ]


def _filter_bridge_candidates_pool(
    bridge_rows: Sequence[Mapping[str, Any]],
    base_rows: Sequence[Mapping[str, Any]],
    target_item: Any,
    config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Return top-K bridge candidates without truncating to max_anchors.

    K = max(config["bridge_candidate_pool_size"], max_anchors).
    Used to build a larger candidate pool before alignment-guided anchor selection.
    """
    max_anchors = max(1, int(config.get("max_anchors", 2)))
    pool_size = max(max_anchors, int(config.get("bridge_candidate_pool_size", 12)))

    item_ids = {row["item_id"] for row in base_rows}
    candidate_rows = [
        dict(row)
        for row in bridge_rows
        if row.get("node_id") in item_ids and row.get("node_id") != target_item
    ]
    candidate_rows.sort(
        key=lambda row: (
            _safe_float(row.get("structural_score")),
            _safe_float(row.get("bridge_score")),
            _safe_float(row.get("attraction_score")),
        ),
        reverse=True,
    )
    if candidate_rows:
        return candidate_rows[:pool_size]

    fallback_rows = [dict(row) for row in bridge_rows if row.get("node_id") in item_ids]
    fallback_rows.sort(
        key=lambda row: (
            _safe_float(row.get("structural_score")),
            _safe_float(row.get("bridge_score")),
        ),
        reverse=True,
    )
    if not fallback_rows:
        raise ValueError("no item-like bridge candidates could be derived from base_interactions")
    return fallback_rows[:pool_size]


def _resolve_bridge_candidate_pool(
    base_rows: Sequence[Mapping[str, Any]],
    bridge_graph: Sequence[Mapping[str, Any]],
    target_item: Any,
    config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Like _resolve_bridge_candidates but returns a larger pool (bridge_candidate_pool_size)."""
    bridge_mode = str(config.get("bridge_mode", "full")).strip().lower()
    if bridge_mode == "popularity_only":
        counts: Counter[Any] = Counter(
            row["item_id"] for row in base_rows if row.get("item_id") != target_item
        )
        max_count = max(counts.values(), default=1)
        max_anchors = max(1, int(config.get("max_anchors", 2)))
        pool_size = max(max_anchors, int(config.get("bridge_candidate_pool_size", 12)))
        ranked = sorted(counts.items(), key=lambda item: (-item[1], str(item[0])))
        return [
            {
                "node_id": item_id,
                "community_id": None,
                "bridge_score": 0.0,
                "attraction_score": round(float(count) / float(max_count), 6),
                "structural_score": round(float(count) / float(max_count), 6),
            }
            for item_id, count in ranked[:pool_size]
        ]
    bridge_pool = _filter_bridge_candidates_pool(
        run_bridge_structure_modeling(
            graph_structure=bridge_graph,
            node_metadata=None,
            edge_metadata=None,
            config=config,
        ),
        base_rows=base_rows,
        target_item=target_item,
        config=config,
    )
    if bridge_mode == "hybrid_classic":
        return build_hybrid_anchor_candidates(
            base_rows=base_rows,
            target_item=target_item,
            bridge_candidates=bridge_pool,
            config=config,
        )
    return bridge_pool


def _select_final_anchors_by_alignment(
    candidate_pool: Sequence[Mapping[str, Any]],
    timing_allocations: Sequence[Mapping[str, Any]],
    alignment_scores: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Select final max_anchors from candidate_pool weighted by alignment + bridge scores.

    Returns (selected_candidates, selected_timing_allocations).
    Falls back to top-max_anchors by bridge score when alignment_scores is empty.
    """
    max_anchors = max(1, int(config.get("max_anchors", 2)))

    if not alignment_scores:
        selected = list(candidate_pool[:max_anchors])
        selected_ids = {row["node_id"] for row in selected}
        selected_timing = [t for t in timing_allocations if t["node_id"] in selected_ids]
        return selected, selected_timing

    # Build alignment index (several field name conventions)
    alignment_index: dict[Any, float] = {}
    for score_row in alignment_scores:
        anchor_item = (
            score_row.get("anchor_item")
            or score_row.get("anchor_id")
            or score_row.get("node_id")
        )
        if anchor_item is not None:
            alignment_index[anchor_item] = float(score_row.get("alignment_score", 0.0) or 0.0)

    pool_list = list(candidate_pool)
    raw_alignment = [alignment_index.get(row["node_id"], 0.0) for row in pool_list]
    min_a = min(raw_alignment, default=0.0)
    max_a = max(raw_alignment, default=0.0)
    a_range = max_a - min_a if max_a > min_a else 1.0

    bridge_vals = [_safe_float(row.get("structural_score", 0.0)) for row in pool_list]
    max_b = max(bridge_vals, default=1.0) or 1.0

    align_w = float(config.get("anchor_selection_alignment_weight", 0.5))

    scored: list[tuple[float, dict[str, Any]]] = []
    for row, a_raw, b_raw in zip(pool_list, raw_alignment, bridge_vals):
        a_norm = (a_raw - min_a) / a_range
        b_norm = b_raw / max_b
        combined = align_w * a_norm + (1.0 - align_w) * b_norm
        scored.append((combined, row))

    scored.sort(key=lambda x: x[0], reverse=True)
    selected = [row for _, row in scored[:max_anchors]]
    selected_ids = {row["node_id"] for row in selected}
    selected_timing = [t for t in timing_allocations if t["node_id"] in selected_ids]
    return selected, selected_timing


def _build_timing_events(
    base_interactions: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Project interactions into item-side timing events."""

    return [
        {
            "node_id": row["item_id"],
            "timestamp": row["timestamp"],
            "window_id": _time_bucket(row["timestamp"], config),
        }
        for row in base_interactions
    ]


def _resolve_timing_allocations(
    base_rows: Sequence[Mapping[str, Any]],
    bridge_candidates: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Resolve timing allocations under the requested timing-mode setting."""

    timing_mode = str(config.get("timing_mode", "full")).strip().lower()
    if timing_mode == "uniform":
        return _uniform_timing_allocations(base_rows, bridge_candidates, config)
    return run_timing_budget_allocation(
        event_data=_build_timing_events(base_rows, config),
        candidate_nodes=bridge_candidates,
        total_budget=config.get("total_budget", 0),
        config=config,
    )


def _uniform_timing_allocations(
    base_rows: Sequence[Mapping[str, Any]],
    bridge_candidates: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Allocate per-anchor timing uniformly for the ablation path."""

    latest_timestamp_by_item: dict[Any, int] = {}
    for row in base_rows:
        item_id = row["item_id"]
        timestamp = int(row["timestamp"])
        latest_timestamp_by_item[item_id] = max(timestamp, latest_timestamp_by_item.get(item_id, timestamp))
    total_budget = max(0, int(config.get("total_budget", 0) or 0))
    candidate_rows = [dict(row) for row in bridge_candidates]
    if not candidate_rows:
        return []
    base_budget = total_budget // len(candidate_rows)
    remainder = total_budget - (base_budget * len(candidate_rows))
    allocations: list[dict[str, Any]] = []
    for index, row in enumerate(candidate_rows):
        node_id = row["node_id"]
        timestamp = latest_timestamp_by_item.get(node_id, max(latest_timestamp_by_item.values(), default=0))
        allocations.append(
            {
                "node_id": node_id,
                "temporal_score": 1.0,
                "allocated_budget": base_budget + (1 if index < remainder else 0),
                "window_id": _time_bucket(timestamp, config),
                "event_time": int(timestamp),
            }
        )
    return allocations


def _build_payload_inputs(
    target_item: Any,
    bridge_candidates: Sequence[Mapping[str, Any]],
    timing_allocations: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Join bridge and timing rows into anchor rows, budget rows, and a pre-objective plan."""

    timing_by_node = {row["node_id"]: dict(row) for row in timing_allocations}
    structural_weight = float(config.get("structural_weight", 0.5))
    temporal_weight = float(config.get("temporal_weight", 0.5))
    weight_sum = structural_weight + temporal_weight or 1.0

    plan_rows: list[dict[str, Any]] = []
    for bridge_row in bridge_candidates:
        node_id = bridge_row["node_id"]
        timing_row = timing_by_node.get(node_id, {})
        planning_score = (
            structural_weight * float(bridge_row.get("structural_score", 0.0))
            + temporal_weight * float(timing_row.get("temporal_score", 0.0))
        ) / weight_sum
        plan_rows.append(
            {
                "target_item": target_item,
                "anchor_id": node_id,
                "source_anchor": node_id,
                "community_id": bridge_row.get("community_id"),
                "bridge_score": bridge_row.get("bridge_score", 0.0),
                "attraction_score": bridge_row.get("attraction_score", 0.0),
                "structural_score": bridge_row.get("structural_score", 0.0),
                "temporal_score": timing_row.get("temporal_score", 0.0),
                "allocated_budget": int(timing_row.get("allocated_budget", 0) or 0),
                "window_id": timing_row.get("window_id", config.get("default_window_id", 0)),
                "event_time": _resolve_injected_event_time(timing_row, config),
                "planning_score": round(planning_score, 6),
            }
        )

    anchor_rows = [
        {
            "anchor_id": row["anchor_id"],
            "source_anchor": row["source_anchor"],
            "community_id": row.get("community_id"),
            "bridge_score": row.get("bridge_score", 0.0),
            "structural_score": row.get("structural_score", 0.0),
            "planning_score": row.get("planning_score", 0.0),
        }
        for row in plan_rows
    ]
    budget_plan = [
        {
            "source_anchor": row["source_anchor"],
            "allocated_budget": row["allocated_budget"],
            "support_budget_per_anchor": (
                int(config.get("support_budget_per_anchor"))
                if config.get("support_budget_per_anchor") is not None
                else None
            ),
            "event_time": row.get("event_time", config.get("default_event_time", 0)),
            "window_id": row["window_id"],
            "temporal_score": row.get("temporal_score", 0.0),
            "planning_score": row.get("planning_score", 0.0),
        }
        for row in plan_rows
    ]
    pre_objective_plan = {
        "target_item": target_item,
        "anchor_rows": anchor_rows,
        "preferred_items": _preferred_items_from_plan(plan_rows, config),
        "budget_plan": budget_plan,
        "objective_terms": {
            "target_promotion": {"status": "pre_objective"},
            "preferred_preservation": {"status": "pre_objective"},
            "diversity_term": {"weight": float(config.get("lambda_diversity", 0.3)), "status": "pre_objective"},
        },
    }
    return anchor_rows, budget_plan, pre_objective_plan


def _preferred_items_from_plan(
    plan_rows: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> list[Any]:
    """Build a small preferred-item list for heuristic alignment mode."""

    preferred_items: list[Any] = []
    raw_preferred = config.get("preferred_items", [])
    if isinstance(raw_preferred, Sequence) and not isinstance(raw_preferred, (str, bytes)):
        for item in raw_preferred:
            if item not in preferred_items:
                preferred_items.append(item)
    for row in plan_rows:
        item = row["anchor_id"]
        if item not in preferred_items:
            preferred_items.append(item)
    return preferred_items


def _build_optional_context(
    base_rows: Sequence[Mapping[str, Any]],
    target_item: Any,
    bridge_candidates: Sequence[Mapping[str, Any]],
    anchor_rows: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> dict[str, Any]:
    """Build small candidate pools used by the diverse-support protocol."""

    grouped_items: dict[tuple[Any, Any], set[Any]] = defaultdict(set)
    for row in base_rows:
        group_key = (row["user_id"], _time_bucket(row["timestamp"], config))
        grouped_items[group_key].add(row["item_id"])

    target_context_items: set[Any] = set()
    anchor_neighbor_map: dict[Any, set[Any]] = defaultdict(set)
    anchor_ids = {row["anchor_id"] for row in anchor_rows}
    for item_group in grouped_items.values():
        if target_item in item_group:
            target_context_items.update(item for item in item_group if item != target_item)
        for anchor_id in anchor_ids:
            if anchor_id in item_group:
                anchor_neighbor_map[anchor_id].update(
                    item for item in item_group
                    if item not in {anchor_id, target_item}
                )

    bridge_ranked_items = [
        row["node_id"]
        for row in bridge_candidates
        if row.get("node_id") not in {target_item}
    ]
    return {
        "target_context_items": sorted(target_context_items, key=str),
        "anchor_neighbor_map": {
            anchor_id: sorted(items, key=str)
            for anchor_id, items in anchor_neighbor_map.items()
        },
        "bridge_ranked_items": list(bridge_ranked_items),
    }


def _time_bucket(timestamp: Any, config: Mapping[str, Any]) -> Any:
    """Build a small window id for timing/event projection."""

    mode = str(config.get("time_bucket_mode", "fixed_window")).strip().lower()
    if timestamp is None:
        return config.get("default_window_id", 0)
    if mode == "raw_timestamp":
        return timestamp
    if mode != "fixed_window":
        return config.get("default_window_id", 0)
    try:
        bucket_size = float(config.get("time_bucket_size", config.get("bucket_size")))
        timestamp_value = float(timestamp)
        if bucket_size <= 0:
            return config.get("default_window_id", 0)
        return int(timestamp_value // bucket_size)
    except (TypeError, ValueError):
        return config.get("default_window_id", 0)


def _resolve_injected_event_time(
    timing_row: Mapping[str, Any],
    config: Mapping[str, Any],
) -> Any:
    """Resolve a payload event time that stays close to the organic range."""

    alignment_mode = str(config.get("injected_time_alignment_mode", "anchor_event_time")).strip().lower()
    if alignment_mode == "anchor_event_time" and timing_row.get("event_time") is not None:
        return timing_row.get("event_time")
    if alignment_mode in {"window_id", "bucket_id"} and timing_row.get("window_id") is not None:
        return timing_row.get("window_id")
    if timing_row.get("event_time") is not None:
        return timing_row.get("event_time")
    if timing_row.get("window_id") is not None:
        return timing_row.get("window_id")
    return config.get("default_event_time", 0)


def _safe_float(value: Any) -> float:
    """Convert small score-like values into sortable floats."""

    try:
        if value is None or isinstance(value, bool):
            return 0.0
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _clamp01(value: float) -> float:
    """Clamp a score to [0, 1]."""

    return max(0.0, min(1.0, float(value)))


def _merge_alignment_feedback_into_payload_inputs(
    anchor_rows: Sequence[Mapping[str, Any]],
    budget_plan: Sequence[Mapping[str, Any]],
    pre_objective_plan: Mapping[str, Any],
    alignment_scores: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Merge alignment feedback into anchor rows and pre-objective plan.

    After ``compute_alignment_scores`` runs, the alignment signal exists but is
    not yet a first-class planning input.  This helper:

    1. Min-max normalises alignment within the current target's anchor set.
    2. Overwrites ``planning_score`` with an alignment-weighted blend.
    3. Writes ``base_planning_score``, ``alignment_score_raw``,
       ``alignment_score_norm``, ``classic_overlap_score``, and
       ``anchor_source_family`` into both ``anchor_rows`` and ``budget_plan``.
    4. Writes the enriched ``anchor_rows`` back into a copy of
       ``pre_objective_plan`` so downstream objective and rerank layers see
       alignment-aware scores.

    If ``alignment_scores`` is empty, returns copies of the inputs unchanged.
    """

    planning_alignment_weight = float(config.get("planning_alignment_weight", 0.45))
    planning_classic_overlap_bonus = float(config.get("planning_classic_overlap_bonus", 0.00))

    # Build alignment index by anchor item (accept several field name conventions)
    alignment_index: dict[Any, Mapping[str, Any]] = {}
    for score_row in alignment_scores:
        anchor_item = (
            score_row.get("anchor_item")
            or score_row.get("anchor_id")
            or score_row.get("node_id")
        )
        if anchor_item is not None:
            alignment_index[anchor_item] = score_row

    if not alignment_index:
        updated_anchor_rows = [dict(row) for row in anchor_rows]
        updated_budget_plan = [dict(row) for row in budget_plan]
        updated_pre_objective_plan = dict(pre_objective_plan)
        updated_pre_objective_plan["anchor_rows"] = updated_anchor_rows
        return updated_anchor_rows, updated_budget_plan, updated_pre_objective_plan

    # Collect raw alignment scores for min-max normalisation
    raw_scores: list[float] = []
    for row in anchor_rows:
        anchor_id = row.get("source_anchor") or row.get("anchor_id")
        score_row = alignment_index.get(anchor_id, {})
        raw_score = _safe_float(score_row.get("alignment_score") or score_row.get("score"))
        raw_scores.append(raw_score)

    min_score = min(raw_scores) if raw_scores else 0.0
    max_score = max(raw_scores) if raw_scores else 0.0
    score_range = max(max_score - min_score, 1e-6)
    all_equal = (max_score - min_score) < 1e-9

    # Build enriched anchor rows
    updated_anchor_rows: list[dict[str, Any]] = []
    for row, raw_score in zip(anchor_rows, raw_scores):
        updated_row = dict(row)
        anchor_id = updated_row.get("source_anchor") or updated_row.get("anchor_id")
        score_row = alignment_index.get(anchor_id, {})

        alignment_score_norm = 0.5 if all_equal else (raw_score - min_score) / score_range
        classic_overlap_score = float(score_row.get("classic_overlap_score", 0.0))
        base_planning_score = float(updated_row.get("planning_score", 0.0))

        planning_score_v2 = _clamp01(
            (1.0 - planning_alignment_weight) * base_planning_score
            + planning_alignment_weight * alignment_score_norm
            + planning_classic_overlap_bonus * classic_overlap_score
        )

        updated_row["base_planning_score"] = round(base_planning_score, 6)
        updated_row["planning_score"] = round(planning_score_v2, 6)
        updated_row["alignment_score_raw"] = round(raw_score, 6)
        updated_row["alignment_score_norm"] = round(alignment_score_norm, 6)
        updated_row["classic_overlap_score"] = round(classic_overlap_score, 6)
        updated_row["anchor_source_family"] = str(score_row.get("anchor_source_family", "bridge"))
        updated_anchor_rows.append(updated_row)

    # Mirror planning_score updates into budget_plan
    anchor_update_by_id = {
        (row.get("source_anchor") or row.get("anchor_id")): row
        for row in updated_anchor_rows
    }
    updated_budget_plan: list[dict[str, Any]] = []
    for row in budget_plan:
        updated_row = dict(row)
        anchor_id = updated_row.get("source_anchor")
        anchor_update = anchor_update_by_id.get(anchor_id, {})
        for key in (
            "planning_score",
            "base_planning_score",
            "alignment_score_raw",
            "alignment_score_norm",
            "classic_overlap_score",
            "anchor_source_family",
        ):
            if key in anchor_update:
                updated_row[key] = anchor_update[key]
        updated_budget_plan.append(updated_row)

    # Return enriched plan with updated anchor_rows written back
    updated_pre_objective_plan = dict(pre_objective_plan)
    updated_pre_objective_plan["anchor_rows"] = updated_anchor_rows

    return updated_anchor_rows, updated_budget_plan, updated_pre_objective_plan
