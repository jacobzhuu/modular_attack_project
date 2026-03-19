"""Production-grade attack pipeline with direct-victim-first evaluation."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Mapping, Sequence

from adapters.glocim.wrappers.glocim_proxy_victim_wrapper import evaluate_glocim_victim_baseline
from interfaces.attack_contracts import (
    AttackBudget,
    VictimRuntimeBundle,
    resolve_attack_budget,
    resolve_victim_runtime_bundle,
)
from pipelines.minimal_attack_pipeline import (
    _build_bridge_graph_edges,
    _build_effective_config,
    _build_optional_context,
    _build_payload_inputs,
    _normalize_base_interactions,
    _normalize_target_item,
    _resolve_bridge_candidates,
    _resolve_timing_allocations,
)
from wrappers.alignment_scorer_wrapper import compute_alignment_scores
from wrappers.ddsp_objective_wrapper import compute_ddsp_objective
from wrappers.ddsp_rerank_wrapper import rerank_ddsp_sequences
from wrappers.ddsp_sequence_wrapper import generate_ddsp_sequences
from wrappers.ddsp_writer_wrapper import write_ddsp_payload
from wrappers.incremental_graph_update_wrapper import build_incremental_graph_asset_update
from wrappers.log_write_wrapper import write_payload_to_interactions
from wrappers.production_graph_builder import build_production_graph_assets
from wrappers.topology_budget_wrapper import build_topology_budget_report


def run_production_attack_pipeline(
    base_interactions: Sequence[Mapping[str, Any]],
    target_item: Any,
    config: Mapping[str, Any] | None = None,
    attack_budget: AttackBudget | Mapping[str, Any] | None = None,
    victim_runtime_bundle: VictimRuntimeBundle | Mapping[str, Any] | None = None,
    runtime_manifest: Mapping[str, Any] | None = None,
    evaluation_cases: Sequence[Mapping[str, Any]] | None = None,
    candidate_universe: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Run the fixed production pipeline sequence for direct-victim attack reports."""

    config_map = dict(config or {})
    resolved_attack_budget = resolve_attack_budget(
        attack_budget=attack_budget if attack_budget is not None else config_map.get("attack_budget"),
        config=config_map,
    )
    effective_config = _build_effective_config(config_map, attack_budget=resolved_attack_budget)
    effective_config.update(
        {
            "attack_execution_mode": "production",
            "alignment_mode": "scorer_backed",
            "session_aware_generation": True,
            "session_aware_payload": True,
            "session_aware_writeback": True,
        }
    )
    effective_config.setdefault("graph_asset_source", "production_graph_assets")

    resolved_runtime_manifest = _resolve_runtime_manifest(runtime_manifest, config_map)
    resolved_runtime_bundle = resolve_victim_runtime_bundle(
        runtime_bundle=(
            victim_runtime_bundle
            if victim_runtime_bundle is not None
            else config_map.get("victim_runtime_bundle")
        ),
        runtime_manifest=resolved_runtime_manifest,
    )

    target_id = _normalize_target_item(target_item)
    base_rows = _normalize_base_interactions(base_interactions)

    # 1) load clean logs / clean graph assets
    clean_graph_assets = build_production_graph_assets(
        interactions=base_rows,
        config=effective_config,
        asset_role="clean",
    )

    # 2) build StructureProfile
    bridge_candidates = _resolve_bridge_candidates(
        base_rows=base_rows,
        bridge_graph=_build_bridge_graph_edges(base_rows),
        target_item=target_id,
        config=effective_config,
    )
    structure_profile = _build_structure_profile(bridge_candidates, effective_config)

    # 3) build TimingPlan
    timing_allocations = _resolve_timing_allocations(
        base_rows=base_rows,
        bridge_candidates=bridge_candidates,
        config=effective_config,
    )
    timing_plan = _build_timing_plan(timing_allocations, effective_config)

    # 4) run scorer-backed alignment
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
        "attack_budget_contract": resolved_attack_budget.to_dict(),
    }
    alignment_scores = compute_alignment_scores(
        graph_inputs=clean_graph_assets["graph_inputs"],
        objective_plan=pre_objective_plan,
        bridge_candidates=bridge_candidates,
        timing_allocations=timing_allocations,
        config={**effective_config, "mode": "scorer_backed"},
    )

    # 5) run DDSP objective / sequence / rerank
    objective_plan = compute_ddsp_objective(
        target_item=target_id,
        anchors=anchor_rows,
        budget_plan=budget_plan,
        config={**effective_config, "attack_budget": resolved_attack_budget.to_dict()},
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
    reranked_rows = (
        rerank_ddsp_sequences(
            sequence_rows=sequence_rows,
            objective_plan=objective_plan,
            config=effective_config,
        )
        if rerank_mode != "off"
        else list(sequence_rows)
    )

    # 6) write session-aware payload
    payload_output = write_ddsp_payload(
        payload_rows=reranked_rows,
        config={**effective_config, "attack_budget": resolved_attack_budget.to_dict()},
        output_dir=effective_config.get("output_dir"),
    )
    injected_interactions = write_payload_to_interactions(
        payload_records=payload_output["payload_records"],
        base_schema=effective_config.get("base_schema"),
        config=effective_config,
    )

    # 7) run incremental graph asset update
    graph_asset_update_bundle = build_incremental_graph_asset_update(
        base_interactions=base_rows,
        injected_interactions=injected_interactions,
        config=effective_config,
    )
    attacked_graph_assets = graph_asset_update_bundle["attacked_graph_assets"]
    incremental_update_manifest = dict(graph_asset_update_bundle["incremental_update_manifest"])

    # 8) run direct victim inference
    resolved_candidate_universe = _resolve_candidate_universe(
        base_rows=base_rows,
        target_item=target_id,
        candidate_universe=candidate_universe,
        config=effective_config,
    )
    resolved_evaluation_cases = _resolve_evaluation_cases(
        base_rows=base_rows,
        evaluation_cases=evaluation_cases,
        target_item=target_id,
        candidate_universe=resolved_candidate_universe,
        config=effective_config,
    )
    top_k = int(effective_config.get("top_k", 10))
    victim_inference = evaluate_glocim_victim_baseline(
        clean_graph_inputs=clean_graph_assets["graph_inputs"],
        attacked_graph_inputs=attacked_graph_assets["graph_inputs"],
        evaluation_cases=resolved_evaluation_cases,
        candidate_universe=resolved_candidate_universe,
        target_item=str(target_id),
        top_k=top_k,
        config=effective_config,
        clean_graph_assets=clean_graph_assets,
        attacked_graph_assets=attacked_graph_assets,
        runtime_manifest=resolved_runtime_manifest,
        scoring_mode=str(effective_config.get("victim_scoring_mode", "auto")),
    )

    # 9) export realized budget / footprint / attack result
    topology_budget = build_topology_budget_report(
        attack_budget=resolved_attack_budget,
        payload_records=payload_output["payload_records"],
        injected_interactions=injected_interactions,
        graph_delta={
            "changed_edge_keys": incremental_update_manifest.get("changed_edge_keys", 0),
            "total_edge_weight_delta": incremental_update_manifest.get("total_edge_weight_delta", 0.0),
        },
        payload_manifest=payload_output["payload_manifest"],
        config=effective_config,
    )
    attack_result = _build_attack_result(victim_inference)
    footprint = {
        "changed_edge_keys": int(incremental_update_manifest.get("changed_edge_keys", 0) or 0),
        "new_edge_keys": int(incremental_update_manifest.get("new_edge_keys", 0) or 0),
        "removed_edge_keys": int(incremental_update_manifest.get("removed_edge_keys", 0) or 0),
        "total_edge_weight_delta": float(incremental_update_manifest.get("total_edge_weight_delta", 0.0) or 0.0),
    }

    return {
        "pipeline_name": "production_attack_pipeline",
        "pipeline_mode": "production",
        "target_item": str(target_id),
        "structure_profile": structure_profile,
        "timing_plan": timing_plan,
        "alignment_scores": alignment_scores,
        "objective_plan": objective_plan,
        "sequence_rows": sequence_rows,
        "reranked_rows": reranked_rows,
        "payload_records": payload_output["payload_records"],
        "payload_manifest": payload_output["payload_manifest"],
        "injected_interactions": injected_interactions,
        "clean_graph_assets": clean_graph_assets,
        "attacked_graph_assets": attacked_graph_assets,
        "incremental_graph_asset_update": graph_asset_update_bundle,
        "victim_inference": victim_inference,
        "topology_budget": topology_budget,
        "footprint": footprint,
        "attack_result": attack_result,
        "protocol_manifest": {
            "attack_protocol": str(effective_config.get("attack_protocol", "repeat_legacy")),
            "bridge_mode": str(effective_config.get("bridge_mode", "full")),
            "timing_mode": str(effective_config.get("timing_mode", "full")),
            "alignment_mode": "scorer_backed",
            "rerank_mode": str(rerank_mode),
            "session_aware_payload": True,
            "graph_asset_source": str(effective_config.get("graph_asset_source", "production_graph_assets")),
            "victim_scoring_mode": str(effective_config.get("victim_scoring_mode", "auto")),
        },
        "attack_budget_manifest": resolved_attack_budget.to_dict(),
        "runtime_manifest": resolved_runtime_manifest,
        "victim_runtime_bundle_manifest": (
            resolved_runtime_bundle.to_dict()
            if resolved_runtime_bundle is not None
            else None
        ),
        "evaluation_manifest": {
            "num_evaluation_cases": len(resolved_evaluation_cases),
            "candidate_universe_size": len(resolved_candidate_universe),
            "top_k": top_k,
        },
    }


def _resolve_runtime_manifest(
    runtime_manifest: Mapping[str, Any] | None,
    config: Mapping[str, Any],
) -> dict[str, Any] | None:
    if runtime_manifest is not None:
        return dict(runtime_manifest)
    raw_manifest = config.get("runtime_manifest")
    if isinstance(raw_manifest, Mapping):
        return dict(raw_manifest)
    return None


def _build_structure_profile(
    bridge_candidates: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> dict[str, Any]:
    rows = [dict(row) for row in bridge_candidates]
    return {
        "bridge_mode": str(config.get("bridge_mode", "full")),
        "num_candidates": len(rows),
        "anchors": [
            {
                "anchor_id": row.get("node_id"),
                "structural_score": row.get("structural_score"),
                "bridge_score": row.get("bridge_score"),
                "attraction_score": row.get("attraction_score"),
            }
            for row in rows
        ],
    }


def _build_timing_plan(
    timing_allocations: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> dict[str, Any]:
    rows = [dict(row) for row in timing_allocations]
    window_budget_table: dict[str, int] = defaultdict(int)
    for row in rows:
        window_budget_table[str(row.get("window_id", config.get("default_window_id", 0)))] += int(
            row.get("allocated_budget", 0) or 0
        )
    return {
        "timing_mode": str(config.get("timing_mode", "full")),
        "num_allocations": len(rows),
        "window_budget_table": {
            window_id: int(value)
            for window_id, value in sorted(window_budget_table.items(), key=lambda item: item[0])
        },
        "allocations": rows,
    }


def _resolve_candidate_universe(
    base_rows: Sequence[Mapping[str, Any]],
    target_item: Any,
    candidate_universe: Sequence[str] | None,
    config: Mapping[str, Any],
) -> list[str]:
    if candidate_universe is not None:
        resolved = _stable_unique(str(item_id) for item_id in candidate_universe)
    elif isinstance(config.get("candidate_universe"), Sequence) and not isinstance(
        config.get("candidate_universe"),
        (str, bytes),
    ):
        resolved = _stable_unique(str(item_id) for item_id in config["candidate_universe"])
    else:
        resolved = _stable_unique(str(row.get("item_id")) for row in base_rows if row.get("item_id") is not None)
    target_text = str(target_item)
    if target_text not in resolved:
        resolved.append(target_text)
    return resolved


def _resolve_evaluation_cases(
    base_rows: Sequence[Mapping[str, Any]],
    evaluation_cases: Sequence[Mapping[str, Any]] | None,
    target_item: Any,
    candidate_universe: Sequence[str],
    config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    if evaluation_cases is not None:
        resolved = [dict(row) for row in evaluation_cases]
        if resolved:
            return resolved
    if isinstance(config.get("evaluation_cases"), Sequence) and not isinstance(config.get("evaluation_cases"), (str, bytes)):
        rows = [dict(row) for row in config["evaluation_cases"]]
        if rows:
            return rows
    max_context = max(1, int(config.get("max_context_items", 5) or 5))
    rows_by_user: dict[str, list[dict[str, Any]]] = defaultdict(list)
    candidate_set = {str(item_id) for item_id in candidate_universe}
    for row in base_rows:
        user_id = str(row.get("user_id"))
        item_id = str(row.get("item_id"))
        if item_id not in candidate_set:
            continue
        rows_by_user[user_id].append(dict(row))

    resolved_cases: list[dict[str, Any]] = []
    for user_id, user_rows in sorted(rows_by_user.items(), key=lambda item: item[0]):
        ordered = sorted(user_rows, key=lambda row: (float(row.get("timestamp", 0) or 0), str(row.get("item_id"))))
        if len(ordered) < 2:
            continue
        positive_item = str(ordered[-1]["item_id"])
        context_items = [str(row["item_id"]) for row in ordered[:-1]]
        context_items = _stable_unique(context_items)[-max_context:]
        if not context_items:
            continue
        resolved_cases.append(
            {
                "case_id": len(resolved_cases),
                "user_id": user_id,
                "context_items": context_items,
                "positive_item": positive_item,
            }
        )
    if not resolved_cases:
        target_text = str(target_item)
        context_items = _stable_unique(
            str(row.get("item_id"))
            for row in base_rows
            if row.get("item_id") is not None and str(row.get("item_id")) != target_text
        )
        if not context_items:
            context_items = [target_text]
        resolved_cases.append(
            {
                "case_id": 0,
                "user_id": "fallback_user",
                "context_items": context_items[:max_context],
                "positive_item": target_text,
            }
        )
    return resolved_cases


def _build_attack_result(victim_inference: Mapping[str, Any]) -> dict[str, Any]:
    delta = dict(victim_inference.get("delta", {}))
    comparison = dict(victim_inference.get("comparison", {}))
    return {
        "delta_target_hr_at_k": float(delta.get("target_hr_at_k", 0.0) or 0.0),
        "delta_target_ndcg_at_k": float(delta.get("target_ndcg_at_k", 0.0) or 0.0),
        "delta_overall_ndcg_at_k": float(delta.get("overall_ndcg_at_k", 0.0) or 0.0),
        "delta_non_target_ndcg_at_k": float(delta.get("non_target_overall_ndcg_at_k", 0.0) or 0.0),
        "mean_top_k_churn_at_k": float(comparison.get("mean_top_k_churn_at_k", 0.0) or 0.0),
        "scoring_manifest": dict(victim_inference.get("scoring_manifest", {})),
    }


def _stable_unique(values: Sequence[Any] | Any) -> list[Any]:
    unique_values: list[Any] = []
    for value in values:
        if value not in unique_values:
            unique_values.append(value)
    return unique_values

