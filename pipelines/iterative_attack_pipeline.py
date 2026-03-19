"""Phase-7 optional iterative orchestration over the production attack pipeline."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from interfaces.attack_contracts import AttackBudget, VictimRuntimeBundle, resolve_attack_budget
from pipelines.production_attack_pipeline import run_production_attack_pipeline


def run_iterative_attack_pipeline(
    base_interactions: Sequence[Mapping[str, Any]],
    target_item: Any,
    config: Mapping[str, Any] | None = None,
    attack_budget: AttackBudget | Mapping[str, Any] | None = None,
    victim_runtime_bundle: VictimRuntimeBundle | Mapping[str, Any] | None = None,
    runtime_manifest: Mapping[str, Any] | None = None,
    evaluation_cases: Sequence[Mapping[str, Any]] | None = None,
    candidate_universe: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Run optional multi-round attack with graph-feedback re-planning."""

    config_map = dict(config or {})
    num_rounds = _resolve_num_rounds(config_map)
    base_budget = resolve_attack_budget(
        attack_budget=attack_budget if attack_budget is not None else config_map.get("attack_budget"),
        config=config_map,
    )
    round_scales = _resolve_round_scales(config_map, num_rounds=num_rounds)
    refresh_mode = str(config_map.get("victim_refresh_mode", "none")).strip().lower()
    if refresh_mode not in {"none", "metadata_only"}:
        raise ValueError("victim_refresh_mode must be one of: none, metadata_only")
    refresh_every = max(1, int(config_map.get("victim_refresh_every_n_rounds", 1) or 1))

    current_base_rows = [dict(row) for row in base_interactions]
    current_runtime_manifest = None if runtime_manifest is None else dict(runtime_manifest)
    round_results: list[dict[str, Any]] = []
    round_summaries: list[dict[str, Any]] = []
    refresh_events: list[dict[str, Any]] = []

    for round_index in range(1, num_rounds + 1):
        round_scale = round_scales[round_index - 1]
        round_config = _round_config(config_map, round_index=round_index, round_scale=round_scale)
        round_budget = _scale_attack_budget(base_budget, round_scale)
        result = run_production_attack_pipeline(
            base_interactions=current_base_rows,
            target_item=target_item,
            config=round_config,
            attack_budget=round_budget,
            victim_runtime_bundle=victim_runtime_bundle,
            runtime_manifest=current_runtime_manifest,
            evaluation_cases=evaluation_cases,
            candidate_universe=candidate_universe,
        )
        round_results.append(result)
        round_summaries.append(
            _round_summary(
                round_index=round_index,
                round_scale=round_scale,
                input_interaction_count=len(current_base_rows),
                result=result,
            )
        )

        injected_rows = [dict(row) for row in result.get("injected_interactions", [])]
        current_base_rows = [*current_base_rows, *injected_rows]

        if (
            refresh_mode != "none"
            and round_index < num_rounds
            and (round_index % refresh_every == 0)
        ):
            refreshed_manifest = _refresh_runtime_manifest_metadata(
                current_runtime_manifest=current_runtime_manifest,
                round_index=round_index,
                round_result=result,
            )
            refresh_events.append(
                {
                    "round_index": round_index,
                    "refresh_mode": refresh_mode,
                    "refresh_applied": True,
                    "before_refresh_count": int(
                        dict(current_runtime_manifest or {}).get("iterative_refresh_count", 0)
                    ),
                    "after_refresh_count": int(refreshed_manifest.get("iterative_refresh_count", 0)),
                    "last_attack_delta_target_ndcg_at_k": float(
                        result.get("attack_result", {}).get("delta_target_ndcg_at_k", 0.0) or 0.0
                    ),
                }
            )
            current_runtime_manifest = refreshed_manifest

    final_result = dict(round_results[-1]) if round_results else {}
    return {
        "pipeline_name": "iterative_attack_pipeline",
        "pipeline_mode": "iterative_production",
        "phase7_optional": True,
        "phase7_not_minimum_gate": True,
        "num_rounds": int(num_rounds),
        "victim_refresh_mode": refresh_mode,
        "iterative_manifest": {
            "sequence_order": [
                "direct runtime",
                "scorer-backed alignment",
                "session/topology-aware budget",
                "optional victim refresh/retraining",
            ],
            "notes": [
                "Phase 7 is optional and should not be treated as a production-grade minimum gate.",
                "This implementation reuses the production attack pipeline for every round.",
                "Graph feedback re-planning is implemented by appending each round's injected interactions to the next round's clean base interactions.",
                "Victim refresh is metadata-only in this repository and does not retrain the victim model.",
            ],
            "round_scales": [float(scale) for scale in round_scales],
            "refresh_every_n_rounds": int(refresh_every),
        },
        "round_summaries": round_summaries,
        "victim_refresh_events": refresh_events,
        "final_runtime_manifest": current_runtime_manifest,
        "final_base_interaction_count": len(current_base_rows),
        "final_round_result": final_result,
        "round_results": round_results,
    }


def _resolve_num_rounds(config: Mapping[str, Any]) -> int:
    num_rounds = int(config.get("num_rounds", config.get("iterative_num_rounds", 2)) or 2)
    if num_rounds <= 0:
        raise ValueError("num_rounds must be >= 1")
    return num_rounds


def _resolve_round_scales(config: Mapping[str, Any], num_rounds: int) -> list[float]:
    raw = config.get("budget_scale_per_round", config.get("iterative_budget_scale_per_round", 1.0))
    if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)):
        values = [float(value) for value in raw]
    else:
        values = [float(raw)] * num_rounds
    if not values:
        values = [1.0] * num_rounds
    if len(values) < num_rounds:
        values.extend([values[-1]] * (num_rounds - len(values)))
    values = values[:num_rounds]
    normalized = [max(0.0, float(value)) for value in values]
    return normalized


def _round_config(
    base_config: Mapping[str, Any],
    round_index: int,
    round_scale: float,
) -> dict[str, Any]:
    round_config = dict(base_config)
    round_config["pipeline_mode"] = "production"
    round_config["round_index"] = int(round_index)
    round_config["iterative_round_index"] = int(round_index)
    round_config["iterative_round_scale"] = float(round_scale)
    _scale_config_int_field(round_config, "total_budget", round_scale)
    _scale_config_int_field(round_config, "sequence_repeats_per_anchor", round_scale)
    _scale_config_int_field(round_config, "max_target_rows", round_scale)
    return round_config


def _scale_config_int_field(config: dict[str, Any], field_name: str, scale: float) -> None:
    if field_name not in config or config[field_name] is None:
        return
    original = int(config[field_name])
    if original <= 0:
        config[field_name] = 0
        return
    scaled = int(round(float(original) * float(scale)))
    config[field_name] = max(1, scaled)


def _scale_attack_budget(base_budget: AttackBudget, scale: float) -> AttackBudget:
    scale_value = max(0.0, float(scale))
    budget_dict = base_budget.to_dict()
    if scale_value == 1.0:
        return AttackBudget.from_mapping(budget_dict)

    window_budgets = {
        str(window_id): _scaled_positive_int(int(value), scale_value)
        for window_id, value in budget_dict["window_budgets"].items()
    }
    return AttackBudget(
        num_fake_users=int(budget_dict["num_fake_users"]),
        max_events_per_user=_scaled_positive_int(int(budget_dict["max_events_per_user"]), scale_value),
        window_budgets=window_budgets,
        max_target_rows=_scaled_positive_int(int(budget_dict["max_target_rows"]), scale_value),
        max_changed_edges=_scaled_positive_int(int(budget_dict["max_changed_edges"]), scale_value),
        max_total_edge_weight_delta=max(0.0, float(budget_dict["max_total_edge_weight_delta"]) * scale_value),
        max_sessions=int(budget_dict["max_sessions"]),
        max_session_length=_scaled_positive_int(int(budget_dict["max_session_length"]), scale_value),
    )


def _scaled_positive_int(value: int, scale: float) -> int:
    if value <= 0:
        return 0
    scaled = int(round(float(value) * float(scale)))
    return max(1, scaled)


def _refresh_runtime_manifest_metadata(
    current_runtime_manifest: Mapping[str, Any] | None,
    round_index: int,
    round_result: Mapping[str, Any],
) -> dict[str, Any]:
    refreshed = dict(current_runtime_manifest or {})
    refresh_count = int(refreshed.get("iterative_refresh_count", 0) or 0) + 1
    attack_result = dict(round_result.get("attack_result", {}))
    refreshed["iterative_refresh_count"] = refresh_count
    refreshed["iterative_last_refresh_round"] = int(round_index)
    refreshed["iterative_last_attack_result"] = {
        "delta_target_hr_at_k": float(attack_result.get("delta_target_hr_at_k", 0.0) or 0.0),
        "delta_target_ndcg_at_k": float(attack_result.get("delta_target_ndcg_at_k", 0.0) or 0.0),
        "delta_overall_ndcg_at_k": float(attack_result.get("delta_overall_ndcg_at_k", 0.0) or 0.0),
    }
    refreshed["iterative_refresh_mode"] = "metadata_only"
    refreshed["iterative_refresh_note"] = (
        "metadata-only refresh keeps this phase optional and non-blocking; no victim retraining is performed"
    )
    return refreshed


def _round_summary(
    round_index: int,
    round_scale: float,
    input_interaction_count: int,
    result: Mapping[str, Any],
) -> dict[str, Any]:
    topology_budget = dict(result.get("topology_budget", {}))
    attack_result = dict(result.get("attack_result", {}))
    scoring_manifest = dict(attack_result.get("scoring_manifest", {}))
    injected_rows = list(result.get("injected_interactions", []))
    return {
        "round_index": int(round_index),
        "round_scale": float(round_scale),
        "input_interaction_count": int(input_interaction_count),
        "injected_interaction_count": len(injected_rows),
        "realized_num_interactions": int(topology_budget.get("realized_num_interactions", 0) or 0),
        "realized_num_sessions": int(topology_budget.get("realized_num_sessions", 0) or 0),
        "realized_changed_edges": int(topology_budget.get("realized_changed_edges", 0) or 0),
        "realized_total_edge_weight_delta": float(topology_budget.get("realized_total_edge_weight_delta", 0.0) or 0.0),
        "delta_target_hr_at_k": float(attack_result.get("delta_target_hr_at_k", 0.0) or 0.0),
        "delta_target_ndcg_at_k": float(attack_result.get("delta_target_ndcg_at_k", 0.0) or 0.0),
        "delta_overall_ndcg_at_k": float(attack_result.get("delta_overall_ndcg_at_k", 0.0) or 0.0),
        "mean_top_k_churn_at_k": float(attack_result.get("mean_top_k_churn_at_k", 0.0) or 0.0),
        "victim_path_type": str(scoring_manifest.get("path_type", "")),
        "direct_runtime_used": bool(scoring_manifest.get("direct_runtime_used", False)),
    }


__all__ = ["run_iterative_attack_pipeline"]
