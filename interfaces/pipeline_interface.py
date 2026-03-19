from typing import Any, Mapping, Sequence

from interfaces.attack_contracts import AttackBudget, VictimRuntimeBundle
from pipelines.first_victim_production_pipeline import run_first_victim_production_pipeline
from pipelines.iterative_attack_pipeline import run_iterative_attack_pipeline
from pipelines.minimal_attack_pipeline import run_minimal_attack_pipeline
from pipelines.production_attack_pipeline import run_production_attack_pipeline


def run_minimal_pipeline(
    base_interactions: Sequence[Mapping[str, Any]],
    target_item: Any,
    config: Mapping[str, Any] | None = None,
    attack_budget: AttackBudget | Mapping[str, Any] | None = None,
    victim_runtime_bundle: VictimRuntimeBundle | Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Explicit minimal-path entry point."""

    return run_minimal_attack_pipeline(
        base_interactions=base_interactions,
        target_item=target_item,
        config=config,
        attack_budget=attack_budget,
        victim_runtime_bundle=victim_runtime_bundle,
    )


def run_production_pipeline(
    base_interactions: Sequence[Mapping[str, Any]],
    target_item: Any,
    config: Mapping[str, Any] | None = None,
    attack_budget: AttackBudget | Mapping[str, Any] | None = None,
    victim_runtime_bundle: VictimRuntimeBundle | Mapping[str, Any] | None = None,
    runtime_manifest: Mapping[str, Any] | None = None,
    evaluation_cases: Sequence[Mapping[str, Any]] | None = None,
    candidate_universe: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Explicit production-path entry point."""

    return run_production_attack_pipeline(
        base_interactions=base_interactions,
        target_item=target_item,
        config=config,
        attack_budget=attack_budget,
        victim_runtime_bundle=victim_runtime_bundle,
        runtime_manifest=runtime_manifest,
        evaluation_cases=evaluation_cases,
        candidate_universe=candidate_universe,
    )


def run_iterative_production_pipeline(
    base_interactions: Sequence[Mapping[str, Any]],
    target_item: Any,
    config: Mapping[str, Any] | None = None,
    attack_budget: AttackBudget | Mapping[str, Any] | None = None,
    victim_runtime_bundle: VictimRuntimeBundle | Mapping[str, Any] | None = None,
    runtime_manifest: Mapping[str, Any] | None = None,
    evaluation_cases: Sequence[Mapping[str, Any]] | None = None,
    candidate_universe: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Explicit phase-7 iterative production-path entry point."""

    return run_iterative_attack_pipeline(
        base_interactions=base_interactions,
        target_item=target_item,
        config=config,
        attack_budget=attack_budget,
        victim_runtime_bundle=victim_runtime_bundle,
        runtime_manifest=runtime_manifest,
        evaluation_cases=evaluation_cases,
        candidate_universe=candidate_universe,
    )


def run_attack_pipeline(
    base_interactions: Sequence[Mapping[str, Any]],
    target_item: Any,
    config: Mapping[str, Any] | None = None,
    attack_budget: AttackBudget | Mapping[str, Any] | None = None,
    victim_runtime_bundle: VictimRuntimeBundle | Mapping[str, Any] | None = None,
    pipeline_mode: str = "minimal",
    runtime_manifest: Mapping[str, Any] | None = None,
    evaluation_cases: Sequence[Mapping[str, Any]] | None = None,
    candidate_universe: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Unified interface exposing minimal and production pipeline modes."""

    mode = str(pipeline_mode or (dict(config or {}).get("pipeline_mode", "minimal"))).strip().lower()
    if mode == "first_victim_production":
        return run_first_victim_production_pipeline(
            base_interactions=base_interactions,
            target_item=target_item,
            config=config,
            attack_budget=attack_budget,
            evaluation_cases=evaluation_cases,
            candidate_universe=candidate_universe,
        )
    if mode == "production":
        return run_production_pipeline(
            base_interactions=base_interactions,
            target_item=target_item,
            config=config,
            attack_budget=attack_budget,
            victim_runtime_bundle=victim_runtime_bundle,
            runtime_manifest=runtime_manifest,
            evaluation_cases=evaluation_cases,
            candidate_universe=candidate_universe,
        )
    if mode == "iterative":
        return run_iterative_production_pipeline(
            base_interactions=base_interactions,
            target_item=target_item,
            config=config,
            attack_budget=attack_budget,
            victim_runtime_bundle=victim_runtime_bundle,
            runtime_manifest=runtime_manifest,
            evaluation_cases=evaluation_cases,
            candidate_universe=candidate_universe,
        )
    if mode != "minimal":
        raise ValueError(f"unsupported pipeline_mode: {mode}")
    return run_minimal_pipeline(
        base_interactions=base_interactions,
        target_item=target_item,
        config=config,
        attack_budget=attack_budget,
        victim_runtime_bundle=victim_runtime_bundle,
    )
