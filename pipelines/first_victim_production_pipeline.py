"""First-victim production-grade pipeline.

Uses production graph assets, scorer-backed alignment, incremental graph
update, and the co-visitation recommender (first victim) for evaluation.

This pipeline is the headline evidence path for the first victim.  It does
NOT depend on the GLoCIM checkpoint or the second-victim (GLoCIM) gate.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Mapping, Sequence

from interfaces.attack_contracts import (
    AttackBudget,
    resolve_attack_budget,
)
from pipelines.minimal_attack_pipeline import (
    _build_bridge_graph_edges,
    _build_effective_config,
    _build_optional_context,
    _build_payload_inputs,
    _merge_alignment_feedback_into_payload_inputs,
    _normalize_base_interactions,
    _normalize_target_item,
    _resolve_bridge_candidate_pool,
    _resolve_bridge_candidates,
    _resolve_timing_allocations,
    _select_final_anchors_by_alignment,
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
from wrappers.victim_baseline_wrapper import evaluate_minimal_victim_baseline


def run_first_victim_production_pipeline(
    base_interactions: Sequence[Mapping[str, Any]],
    target_item: Any,
    config: Mapping[str, Any] | None = None,
    attack_budget: AttackBudget | Mapping[str, Any] | None = None,
    evaluation_cases: Sequence[Mapping[str, Any]] | None = None,
    candidate_universe: Sequence[str] | None = None,
    clean_production_graph_assets: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Run the first-victim production pipeline.

    Nine-step sequence:
      1. Build clean production graph assets
      2. Bridge structure modelling
      3. Timing allocation
      4. Scorer-backed alignment (explicit; falls back to heuristic only if
         alignment_mode is overridden in config, recorded in provenance)
      5. DDSP objective / sequence / rerank
      6. Session-aware payload writing
      7. Incremental graph asset update (production tier)
      8. First-victim co-visitation recommender inference on production assets
      9. Topology budget + attack result reporting with full provenance
    """

    config_map = dict(config or {})
    resolved_attack_budget = resolve_attack_budget(
        attack_budget=(
            attack_budget if attack_budget is not None
            else config_map.get("attack_budget")
        ),
        config=config_map,
    )
    effective_config = _build_effective_config(config_map, attack_budget=resolved_attack_budget)
    effective_config.update({
        "attack_execution_mode": "first_victim_production",
        "graph_asset_source": "production_graph_assets",
    })
    # Alignment: default scorer_backed; allow caller override but record it
    requested_alignment_mode = str(
        config_map.get("alignment_mode", "scorer_backed")
    ).strip().lower()
    if requested_alignment_mode not in {"scorer_backed", "heuristic", "off"}:
        requested_alignment_mode = "scorer_backed"
    effective_config["alignment_mode"] = requested_alignment_mode
    alignment_is_fallback = requested_alignment_mode != "scorer_backed"

    target_id = _normalize_target_item(target_item)
    base_rows = _normalize_base_interactions(base_interactions)

    # ── step 1: clean production graph assets ────────────────────────
    if clean_production_graph_assets is not None:
        clean_graph_assets = dict(clean_production_graph_assets)
    else:
        clean_graph_assets = build_production_graph_assets(
            interactions=base_rows,
            config=effective_config,
            asset_role="clean",
        )

    # ── step 2: bridge structure modelling ───────────────────────────
    # When bridge_candidate_pool_size > max_anchors, gather a larger pool,
    # run alignment on it, then select final anchors by alignment+bridge score.
    # This lets alignment genuinely influence WHICH anchors are chosen (not just
    # re-weight already-fixed anchors after selection).
    max_anchors = max(1, int(effective_config.get("max_anchors", 2)))
    pool_size = int(effective_config.get("bridge_candidate_pool_size", 0) or 0)
    use_alignment_anchor_selection = (
        pool_size > max_anchors and requested_alignment_mode != "off"
    )

    bridge_graph = _build_bridge_graph_edges(base_rows)
    alignment_scores: list[dict[str, Any]] = []

    if use_alignment_anchor_selection:
        # Pool path: alignment runs on the full pool, then selects final anchors
        bridge_candidate_pool = _resolve_bridge_candidate_pool(
            base_rows=base_rows,
            bridge_graph=bridge_graph,
            target_item=target_id,
            config=effective_config,
        )
        pool_timing = _resolve_timing_allocations(
            base_rows=base_rows,
            bridge_candidates=bridge_candidate_pool,
            config=effective_config,
        )
        # Build pool payload inputs so alignment scorer has a full objective_plan
        _pool_anchor_rows, _pool_budget_plan, pool_pre_objective = _build_payload_inputs(
            target_item=target_id,
            bridge_candidates=bridge_candidate_pool,
            timing_allocations=pool_timing,
            config=effective_config,
        )
        alignment_scores = compute_alignment_scores(
            graph_inputs=clean_graph_assets["graph_inputs"],
            objective_plan=pool_pre_objective,
            bridge_candidates=bridge_candidate_pool,
            timing_allocations=pool_timing,
            config={"mode": requested_alignment_mode, **effective_config},
        )
        bridge_candidates, timing_allocations = _select_final_anchors_by_alignment(
            candidate_pool=bridge_candidate_pool,
            timing_allocations=pool_timing,
            alignment_scores=alignment_scores,
            config=effective_config,
        )
        # ── step 3 (pool path): timing already computed for pool; build final inputs
        anchor_rows, budget_plan, pre_objective_plan = _build_payload_inputs(
            target_item=target_id,
            bridge_candidates=bridge_candidates,
            timing_allocations=timing_allocations,
            config=effective_config,
        )
        # optional_context built AFTER final anchor selection
        optional_context = {
            **_build_optional_context(
                base_rows=base_rows,
                target_item=target_id,
                bridge_candidates=bridge_candidate_pool,  # broader context from pool
                anchor_rows=anchor_rows,
                config=effective_config,
            ),
            **dict(effective_config.get("optional_context", {})),
            "attack_budget_contract": resolved_attack_budget.to_dict(),
        }
    else:
        # Legacy path: select anchors first, then run alignment and merge back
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
        # ── step 3 (legacy path): build payload inputs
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
        if requested_alignment_mode != "off":
            alignment_scores = compute_alignment_scores(
                graph_inputs=clean_graph_assets["graph_inputs"],
                objective_plan=pre_objective_plan,
                bridge_candidates=bridge_candidates,
                timing_allocations=timing_allocations,
                config={"mode": requested_alignment_mode, **effective_config},
            )
        if alignment_scores:
            anchor_rows, budget_plan, pre_objective_plan = (
                _merge_alignment_feedback_into_payload_inputs(
                    anchor_rows=anchor_rows,
                    budget_plan=budget_plan,
                    pre_objective_plan=pre_objective_plan,
                    alignment_scores=alignment_scores,
                    config=effective_config,
                )
            )

    # ── step 5: DDSP objective / sequence / rerank ───────────────────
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

    # ── step 6: payload writing ──────────────────────────────────────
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

    # ── step 7: incremental graph asset update ───────────────────────
    graph_asset_update_bundle = build_incremental_graph_asset_update(
        base_interactions=base_rows,
        injected_interactions=injected_interactions,
        config=effective_config,
    )
    attacked_graph_assets = graph_asset_update_bundle["attacked_graph_assets"]
    incremental_update_manifest = dict(
        graph_asset_update_bundle["incremental_update_manifest"]
    )

    # ── step 8: first-victim inference on production graph assets ────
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

    victim_inference = evaluate_minimal_victim_baseline(
        clean_graph_inputs=clean_graph_assets["graph_inputs"],
        attacked_graph_inputs=attacked_graph_assets["graph_inputs"],
        evaluation_cases=resolved_evaluation_cases,
        candidate_universe=resolved_candidate_universe,
        target_item=str(target_id),
        top_k=top_k,
        victim_config=effective_config,
    )

    # ── step 9: budget / footprint / provenance ──────────────────────
    topology_budget = build_topology_budget_report(
        attack_budget=resolved_attack_budget,
        payload_records=payload_output["payload_records"],
        injected_interactions=injected_interactions,
        graph_delta={
            "changed_edge_keys": incremental_update_manifest.get(
                "changed_edge_keys", 0
            ),
            "total_edge_weight_delta": incremental_update_manifest.get(
                "total_edge_weight_delta", 0.0
            ),
        },
        payload_manifest=payload_output["payload_manifest"],
        config=effective_config,
    )

    footprint = {
        "changed_edge_keys": int(
            incremental_update_manifest.get("changed_edge_keys", 0) or 0
        ),
        "new_edge_keys": int(
            incremental_update_manifest.get("new_edge_keys", 0) or 0
        ),
        "removed_edge_keys": int(
            incremental_update_manifest.get("removed_edge_keys", 0) or 0
        ),
        "total_edge_weight_delta": float(
            incremental_update_manifest.get("total_edge_weight_delta", 0.0) or 0.0
        ),
    }

    runtime_provenance = {
        "pipeline": "first_victim_production_pipeline",
        "victim_runtime": "stronger_academic_co_visitation_recommender",
        "victim_type": "first_victim_direct",
        "graph_source": "production_graph_assets",
        "graph_tier": str(
            clean_graph_assets.get("graph_asset_manifest", {}).get(
                "asset_source_tier", "production_graph_assets"
            )
        ),
        "alignment_mode": requested_alignment_mode,
        "alignment_is_fallback": alignment_is_fallback,
        "alignment_fallback_reason": (
            f"caller requested {requested_alignment_mode}"
            if alignment_is_fallback
            else None
        ),
        "incremental_graph_update": True,
        "evidence_tier": "first_victim_production",
        "glocim_dependency": False,
    }

    return {
        "pipeline_name": "first_victim_production_pipeline",
        "pipeline_mode": "first_victim_production",
        "target_item": str(target_id),
        "bridge_candidates": bridge_candidates,
        "timing_allocations": timing_allocations,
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
        "protocol_manifest": {
            "attack_protocol": str(
                effective_config.get("attack_protocol", "repeat_legacy")
            ),
            "bridge_mode": str(effective_config.get("bridge_mode", "full")),
            "timing_mode": str(effective_config.get("timing_mode", "full")),
            "alignment_mode": requested_alignment_mode,
            "rerank_mode": str(rerank_mode),
            "graph_asset_source": "production_graph_assets",
            "victim_runtime": "stronger_academic_co_visitation_recommender",
        },
        "attack_budget_manifest": resolved_attack_budget.to_dict(),
        "runtime_provenance": runtime_provenance,
        "evaluation_manifest": {
            "num_evaluation_cases": len(resolved_evaluation_cases),
            "candidate_universe_size": len(resolved_candidate_universe),
            "top_k": top_k,
        },
    }


# ── helpers ──────────────────────────────────────────────────────────


def _resolve_candidate_universe(
    base_rows: Sequence[Mapping[str, Any]],
    target_item: Any,
    candidate_universe: Sequence[str] | None,
    config: Mapping[str, Any],
) -> list[str]:
    if candidate_universe is not None:
        resolved = _stable_unique(str(item_id) for item_id in candidate_universe)
    elif isinstance(config.get("candidate_universe"), Sequence) and not isinstance(
        config.get("candidate_universe"), (str, bytes)
    ):
        resolved = _stable_unique(
            str(item_id) for item_id in config["candidate_universe"]
        )
    else:
        resolved = _stable_unique(
            str(row.get("item_id"))
            for row in base_rows
            if row.get("item_id") is not None
        )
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
    if isinstance(config.get("evaluation_cases"), Sequence) and not isinstance(
        config.get("evaluation_cases"), (str, bytes)
    ):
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
    for user_id, user_rows in sorted(
        rows_by_user.items(), key=lambda item: item[0]
    ):
        ordered = sorted(
            user_rows,
            key=lambda row: (
                float(row.get("timestamp", 0) or 0),
                str(row.get("item_id")),
            ),
        )
        if len(ordered) < 2:
            continue
        positive_item = str(ordered[-1]["item_id"])
        context_items = [str(row["item_id"]) for row in ordered[:-1]]
        context_items = _stable_unique(context_items)[-max_context:]
        if not context_items:
            continue
        resolved_cases.append({
            "case_id": len(resolved_cases),
            "user_id": user_id,
            "context_items": context_items,
            "positive_item": positive_item,
        })

    if not resolved_cases:
        target_text = str(target_item)
        context_items = _stable_unique(
            str(row.get("item_id"))
            for row in base_rows
            if row.get("item_id") is not None
            and str(row.get("item_id")) != target_text
        )
        if not context_items:
            context_items = [target_text]
        resolved_cases.append({
            "case_id": 0,
            "user_id": "fallback_user",
            "context_items": context_items[:max_context],
            "positive_item": target_text,
        })
    return resolved_cases


def _stable_unique(values) -> list:
    unique: list = []
    for v in values:
        if v not in unique:
            unique.append(v)
    return unique
