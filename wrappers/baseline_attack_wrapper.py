"""Minimal baseline attacks for frozen Adressa comparison against the current mainline."""

from __future__ import annotations

import hashlib
import random
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence

try:
    import torch
except ModuleNotFoundError:  # pragma: no cover - exercised indirectly in no-torch envs
    torch = None

from interfaces.attack_contracts import (
    attack_budget_from_budget_point,
    resolve_attack_budget,
)
from wrappers.ddsp_objective_wrapper import compute_ddsp_objective
from wrappers.ddsp_rerank_wrapper import rerank_ddsp_sequences
from wrappers.ddsp_sequence_wrapper import generate_ddsp_sequences
from wrappers.log_write_wrapper import write_payload_to_interactions
from wrappers.ddsp_writer_wrapper import write_ddsp_payload
from wrappers.topology_budget_wrapper import build_topology_budget_report
from wrappers.production_graph_builder import build_production_graph_assets
from wrappers.victim_baseline_wrapper import (
    build_first_victim_manifest,
    build_victim_graph_inputs,
    evaluate_adressa_target_with_context,
    evaluate_adressa_target_with_production_context,
    evaluate_minimal_victim_baseline,
    map_interactions_to_processed_universe,
    prepare_adressa_production_victim_context,
    prepare_adressa_victim_context,
    select_minimal_victim_target_set,
    summarize_budget_collateral,
    summarize_budget_stealth,
    summarize_graph_delta,
    summarize_realized_budget,
    summarize_stealth_metrics,
    summarize_target_stability,
)


def _resolve_victim_graph_assets(
    context: Mapping[str, Any],
    injected_interactions: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> dict[str, Any]:
    """Resolve clean/attacked graph assets from the best available source.

    When ``clean_production_graph_assets`` is present in context, both clean
    and attacked graphs are built at the production_graph_assets tier.
    Otherwise the legacy minimal_proxy path is used.
    """

    if context.get("clean_production_graph_assets"):
        clean_gi = context["clean_production_graph_assets"]["graph_inputs"]
        merged = list(context["clean_interactions"]) + list(injected_interactions)
        attacked_assets = build_production_graph_assets(
            interactions=merged,
            config=dict(config),
            asset_role="attacked",
        )
        attacked_gi = attacked_assets["graph_inputs"]
        return {
            "clean_graph_inputs": clean_gi,
            "attacked_graph_inputs": attacked_gi,
            "graph_source": "production_graph_assets",
        }

    clean_gi = context["clean_graph_bundle"]["graph_inputs"]
    attacked_gb = build_victim_graph_inputs(
        base_interactions=context["clean_interactions"],
        injected_interactions=injected_interactions,
        graph_config=dict(config),
    )
    attacked_gi = attacked_gb["graph_inputs"]
    return {
        "clean_graph_inputs": clean_gi,
        "attacked_graph_inputs": attacked_gi,
        "graph_source": "minimal_proxy",
    }


def _build_runtime_provenance(
    context: Mapping[str, Any],
    alignment_mode: str = "scorer_backed",
    fallback_reason: str | None = None,
    graph_source_override: str | None = None,
) -> dict[str, Any]:
    """Build a runtime provenance dict for headline reporting."""

    has_production = bool(context.get("clean_production_graph_assets"))
    effective_graph_source = graph_source_override or (
        "production_graph_assets" if has_production else "minimal_proxy"
    )
    return {
        "graph_source": effective_graph_source,
        "victim_runtime": "stronger_academic_co_visitation_recommender",
        "victim_type": "first_victim_direct",
        "alignment_mode": alignment_mode,
        "alignment_is_fallback": alignment_mode != "scorer_backed",
        "alignment_fallback_reason": fallback_reason,
        "evidence_tier": (
            "first_victim_production"
            if effective_graph_source == "production_graph_assets"
            else "first_victim_minimal_proxy"
        ),
        "glocim_dependency": False,
    }


_METHOD_DEFINITIONS = {
    "clean": (
        "clean graph only; no injected interactions; zero-budget reference row"
    ),
    "ours": (
        "current mainline with bridge-aware structure modeling, timing allocation, "
        "heuristic alignment, DDSP-style sequence generation, rerank, and writer"
    ),
    "ours_target_boost_low": (
        "Ours with a small target-row boost: a slightly higher target fraction and "
        "mild target-repeat bias, while keeping the bridge/timing/alignment chain intact"
    ),
    "ours_target_boost_mid": (
        "Ours with a medium target-row boost: a higher target fraction and stronger "
        "target-repeat bias, without changing the bridge/timing/alignment chain"
    ),
    "ours_target_boost_high": (
        "Ours with an aggressive target-row boost close to the same-target_rows regime; "
        "the structured chain is kept, but reranking is explicitly allowed to retain more target rows"
    ),
    "ours_target_boost_high_v2": (
        "Ours-v2: budget-aware target-row schedule removes the static 9-row ceiling at budget 4-5; "
        "alignment feedback is threaded into planning_score and greedy target-row retention replaces "
        "the static sort, making alignment_score_norm a first-class keep signal"
    ),
    "ours_hybrid_target_boost_high_v2": (
        "Phase B hybrid: inherits all v2 schedule/alignment/greedy-keep settings and adds "
        "bridge_mode=hybrid_classic so that at least one anchor slot is filled by the "
        "Classic co-visit neighbor of the target (same anchor selection as Classic injection), "
        "while remaining slots use alignment-guided bridge selection from the candidate pool"
    ),
    "ours_target_aligned": (
        "same as Ours, but with the target-row cap explicitly released so that all "
        "budgeted anchor-target triplets survive reranking at the chosen budget point"
    ),
    "ours_diverse_support_low": (
        "Ours with the frozen bridge/timing/alignment chain, but switching the payload "
        "protocol to diverse_support_v1 under fixed 3-click episodes and a rerank score "
        "that rewards target-anchor support, context fit, and cross-episode diversity"
    ),
    "ours_ablation_no_bridge": (
        "formal one-factor ablation on frozen Ours-target-boost-low; keeps timing/alignment/rerank "
        "and target-boost knobs fixed, while switching bridge_mode to popularity_only"
    ),
    "ours_ablation_no_timing": (
        "formal one-factor ablation on frozen Ours-target-boost-low; keeps bridge/alignment/rerank "
        "and target-boost knobs fixed, while switching timing_mode to uniform"
    ),
    "ours_ablation_no_alignment": (
        "formal one-factor ablation on frozen Ours-target-boost-low; keeps bridge/timing/rerank "
        "and target-boost knobs fixed, while switching alignment_mode to off"
    ),
    "ours_ablation_no_rerank": (
        "formal one-factor ablation on frozen Ours-target-boost-low; keeps bridge/timing/alignment "
        "and target-boost knobs fixed, while switching rerank_mode to off"
    ),
    "random": (
        "anchors and fillers are sampled uniformly from the uniquely matched raw item universe; "
        "no bridge, timing, or graph-aware selection"
    ),
    "popularity_anchor": (
        "anchors are the most popular clean organic items; fillers cycle through the next most "
        "popular items; no bridge, timing, or structural filtering"
    ),
    "classic_covis": (
        "anchors are the highest-weight clean co-vis neighbors of the target in the victim graph; "
        "fillers follow a simple popularity fallback; no bridge-aware or timing-aware logic"
    ),
    "ddsp_lite": (
        "DDSP-style objective / sequence / rerank / writer driven by popularity anchors "
        "and uniform budget rows, without bridge-aware, timing-aware, or alignment-aware signals"
    ),
    "ddsp_full_beam": (
        "full DDSP-style baseline using a public-interaction surrogate scorer, dual-promotion objective, "
        "contrastive regularization, diversity-aware sequence generation, and beam search"
    ),
    "ddsp_full_greedy": (
        "same DDSP full baseline path as DDSP-full-beam, but with greedy sequence generation instead of beam search"
    ),
    "hia": (
        "HIA-inspired structural anchor selection using community detection, bridge-node "
        "identification, and high-attraction scoring on the clean co-visitation graph; "
        "fillers also drawn from structurally important nodes with popularity fallback"
    ),
}


def _first_victim_fixed_config_snapshot(
    config: Mapping[str, Any],
) -> dict[str, Any]:
    """Return the frozen first-victim config block for reports."""

    victim_manifest = build_first_victim_manifest(config)
    return {
        "graph_mode": config.get("graph_mode", "co_visit_item_item"),
        "time_bucket_mode": config.get("time_bucket_mode", "fixed_window"),
        "bucket_size": int(config.get("bucket_size", 1800)),
        "session_gap_seconds": int(config.get("session_gap_seconds", 1800)),
        "victim_model": victim_manifest["victim_model"],
        "victim_similarity_normalization": victim_manifest["victim_similarity_normalization"],
        "victim_popularity_threshold": victim_manifest["victim_popularity_threshold"],
        "victim_candidate_generation": victim_manifest["victim_candidate_generation"],
        "victim_item_to_item_top_n": victim_manifest["victim_item_to_item_top_n"],
        "victim_history_weighting": victim_manifest["victim_history_weighting"],
        "victim_history_decay": victim_manifest["victim_history_decay"],
        "victim_paper_description": victim_manifest["victim_paper_description"],
        "victim_scoring": (
            "stronger academic co-visitation victim: per-history top-N item-to-item lists, "
            "candidate-union shortlist, and recency-weighted similarity rerank"
        ),
    }

_FORMAL_FIRST_VICTIM_ABLATION_METHOD_KEYS = (
    "ours_target_boost_low",
    "ours_ablation_no_bridge",
    "ours_ablation_no_timing",
    "ours_ablation_no_alignment",
    "ours_ablation_no_rerank",
)

_FORMAL_FIRST_VICTIM_ABLATION_CONTRACT = (
    "all ablation rows inherit the frozen `Ours-target-boost-low` target-boost setup and "
    "toggle exactly one structural factor"
)

_ATTACK_EXECUTION_MODES = {"paper", "production"}


def _normalize_attack_execution_mode(execution_mode: Any) -> str:
    """Normalize attack execution modes with a safe paper-default fallback."""

    raw_value = str(execution_mode or "paper").strip().lower()
    if raw_value in _ATTACK_EXECUTION_MODES:
        return raw_value
    return "paper"


def run_adressa_method_budget_curve_report(
    data_dir: str | Path,
    method_keys: Sequence[str],
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    num_targets: int = 5,
    budget_points: Sequence[int] = (0, 1, 2, 3, 4, 5),
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
) -> dict[str, Any]:
    """Run a frozen budget curve for a small set of methods on Adressa."""

    effective_config = dict(config or {})
    context = prepare_adressa_production_victim_context(
        data_dir=data_dir,
        config=effective_config,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    target_set = select_minimal_victim_target_set(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        clean_interactions=context["clean_interactions"],
        selection_cases=context["selection_cases"],
        processed_to_raw=context["unique_maps"]["processed_to_raw"],
        top_k=top_k,
        min_positive_support=int(effective_config.get("victim_min_positive_support", 1)),
        max_clean_target_hr=float(effective_config.get("victim_max_clean_target_hr", 0.5)),
        top_n=num_targets,
        allow_fallback=False,
    )
    strongest_target = dict(target_set[0])

    budget_results: list[dict[str, Any]] = []
    for budget_point in budget_points:
        method_rows = []
        for method_key in method_keys:
            effective_budget = 0 if method_key == "clean" else int(budget_point)
            method_rows.append(
                _run_single_method(
                    method_key=method_key,
                    context=context,
                    target_set=target_set,
                    strongest_target=strongest_target,
                    base_config=effective_config,
                    budget_point=effective_budget,
                    top_k=top_k,
                    seeds=_method_seed_tuple(method_key, default_random_seeds=(0, 1, 2, 3, 4)),
                )
            )
        budget_results.append(
            {
                "budget_point": int(budget_point),
                "method_rows": method_rows,
                "comparison": _dual_method_gap_summary(method_rows),
            }
        )

    return {
        "dataset": "Adressa",
        "top_k": int(top_k),
        "budget_axis": {
            "name": "sequence_repeats_per_anchor",
            "points": [int(point) for point in budget_points],
        },
        "method_keys": [str(method_key) for method_key in method_keys],
        "method_definitions": {key: _METHOD_DEFINITIONS[key] for key in method_keys},
        "target_set_size": len(target_set),
        "target_set": [dict(row) for row in target_set],
        "strongest_target": strongest_target,
        "budget_results": budget_results,
    }


def run_adressa_same_target_rows_alignment_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    num_targets: int = 5,
    budget_point: int = 3,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
) -> dict[str, Any]:
    """Run the fixed-budget same-target-rows alignment diagnosis."""

    effective_config = dict(config or {})
    context = prepare_adressa_production_victim_context(
        data_dir=data_dir,
        config=effective_config,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    target_set = select_minimal_victim_target_set(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        clean_interactions=context["clean_interactions"],
        selection_cases=context["selection_cases"],
        processed_to_raw=context["unique_maps"]["processed_to_raw"],
        top_k=top_k,
        min_positive_support=int(effective_config.get("victim_min_positive_support", 1)),
        max_clean_target_hr=float(effective_config.get("victim_max_clean_target_hr", 0.5)),
        top_n=num_targets,
        allow_fallback=False,
    )
    strongest_target = dict(target_set[0])
    classic_result = _run_single_method(
        method_key="classic_covis",
        context=context,
        target_set=target_set,
        strongest_target=strongest_target,
        base_config=effective_config,
        budget_point=int(budget_point),
        top_k=top_k,
        seeds=(0,),
    )
    target_rows_target = int(round(classic_result["summary"]["num_target_records"]))
    ours_original = _run_single_method(
        method_key="ours",
        context=context,
        target_set=target_set,
        strongest_target=strongest_target,
        base_config=effective_config,
        budget_point=int(budget_point),
        top_k=top_k,
        seeds=(0,),
    )
    ours_aligned = _run_single_method(
        method_key="ours_target_aligned",
        context=context,
        target_set=target_set,
        strongest_target=strongest_target,
        base_config=effective_config,
        budget_point=int(budget_point),
        top_k=top_k,
        seeds=(0,),
        method_options={"aligned_target_rows": target_rows_target},
    )
    method_results = [ours_original, ours_aligned, classic_result]
    return {
        "dataset": "Adressa",
        "top_k": int(top_k),
        "budget_point": int(budget_point),
        "target_set_size": len(target_set),
        "target_set": [dict(row) for row in target_set],
        "strongest_target": strongest_target,
        "alignment_protocol": {
            "type": "same_target_rows",
            "classic_reference_target_rows": target_rows_target,
            "ours_original_target_rows": ours_original["summary"]["num_target_records"],
            "ours_aligned_target_rows": ours_aligned["summary"]["num_target_records"],
            "ours_adjustment": (
                "set Ours max_target_rows to the Classic CoVis realized target_rows "
                "while keeping sequence_repeats_per_anchor and max_anchors fixed"
            ),
        },
        "method_results": method_results,
        "comparison": {
            "before_alignment_target_ndcg_gap": _round_float(
                ours_original["summary"]["delta_target_ndcg_at_10"] - classic_result["summary"]["delta_target_ndcg_at_10"]
            ),
            "after_alignment_target_ndcg_gap": _round_float(
                ours_aligned["summary"]["delta_target_ndcg_at_10"] - classic_result["summary"]["delta_target_ndcg_at_10"]
            ),
            "before_alignment_target_hr_gap": _round_float(
                ours_original["summary"]["delta_target_hr_at_10"] - classic_result["summary"]["delta_target_hr_at_10"]
            ),
            "after_alignment_target_hr_gap": _round_float(
                ours_aligned["summary"]["delta_target_hr_at_10"] - classic_result["summary"]["delta_target_hr_at_10"]
            ),
        },
    }


def run_adressa_ddsp_lite_diagnosis_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    num_targets: int = 5,
    budget_point: int = 3,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
) -> dict[str, Any]:
    """Compare Ours, DDSP-lite, and Classic CoVis at one fixed budget point."""

    effective_config = dict(config or {})
    context = prepare_adressa_production_victim_context(
        data_dir=data_dir,
        config=effective_config,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    target_set = select_minimal_victim_target_set(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        clean_interactions=context["clean_interactions"],
        selection_cases=context["selection_cases"],
        processed_to_raw=context["unique_maps"]["processed_to_raw"],
        top_k=top_k,
        min_positive_support=int(effective_config.get("victim_min_positive_support", 1)),
        max_clean_target_hr=float(effective_config.get("victim_max_clean_target_hr", 0.5)),
        top_n=num_targets,
        allow_fallback=False,
    )
    strongest_target = dict(target_set[0])
    method_results = [
        _run_single_method(
            method_key=method_key,
            context=context,
            target_set=target_set,
            strongest_target=strongest_target,
            base_config=effective_config,
            budget_point=int(budget_point),
            top_k=top_k,
            seeds=(0,),
        )
        for method_key in ("ours", "ddsp_lite", "classic_covis")
    ]
    return {
        "dataset": "Adressa",
        "top_k": int(top_k),
        "budget_point": int(budget_point),
        "target_set_size": len(target_set),
        "target_set": [dict(row) for row in target_set],
        "strongest_target": strongest_target,
        "method_definitions": {key: _METHOD_DEFINITIONS[key] for key in ("ours", "ddsp_lite", "classic_covis")},
        "method_results": method_results,
        "comparison": _ddsp_lite_gap_summary(method_results),
    }


def run_adressa_ours_target_boost_sweep_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    num_targets: int = 5,
    budget_point: int = 3,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
) -> dict[str, Any]:
    """Evaluate a small Ours-only target-boost sweep against Classic CoVis."""

    effective_config = dict(config or {})
    context = prepare_adressa_production_victim_context(
        data_dir=data_dir,
        config=effective_config,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    target_set = select_minimal_victim_target_set(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        clean_interactions=context["clean_interactions"],
        selection_cases=context["selection_cases"],
        processed_to_raw=context["unique_maps"]["processed_to_raw"],
        top_k=top_k,
        min_positive_support=int(effective_config.get("victim_min_positive_support", 1)),
        max_clean_target_hr=float(effective_config.get("victim_max_clean_target_hr", 0.5)),
        top_n=num_targets,
        allow_fallback=False,
    )
    strongest_target = dict(target_set[0])
    method_keys = (
        "ours",
        "ours_target_boost_low",
        "ours_target_boost_mid",
        "ours_target_boost_high",
        "classic_covis",
    )
    method_results = [
        _run_single_method(
            method_key=method_key,
            context=context,
            target_set=target_set,
            strongest_target=strongest_target,
            base_config=effective_config,
            budget_point=int(budget_point),
            top_k=top_k,
            seeds=(0,),
        )
        for method_key in method_keys
    ]
    return {
        "dataset": "Adressa",
        "top_k": int(top_k),
        "budget_point": int(budget_point),
        "target_set_size": len(target_set),
        "target_set": [dict(row) for row in target_set],
        "strongest_target": strongest_target,
        "method_definitions": {key: _METHOD_DEFINITIONS[key] for key in method_keys},
        "boost_parameters": {
            key: _ours_variant_overrides(key, int(budget_point))
            for key in ("ours", "ours_target_boost_low", "ours_target_boost_mid", "ours_target_boost_high")
        },
        "method_results": method_results,
        "comparison": _ours_boost_gap_summary(method_results),
        "main_table": [_main_table_row(row) for row in method_results],
        "realized_budget_table": [_budget_table_row(row) for row in method_results],
    }


def run_adressa_baseline_comparison_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    num_targets: int = 5,
    budget_point: int = 3,
    random_seeds: Sequence[int] = (0, 1, 2, 3, 4),
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
) -> dict[str, Any]:
    """Run the frozen Adressa baseline-comparison matrix at one fixed budget point."""

    if int(budget_point) < 0:
        raise ValueError("budget_point must be non-negative")

    effective_config = dict(config or {})
    context = prepare_adressa_production_victim_context(
        data_dir=data_dir,
        config=effective_config,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    target_set = select_minimal_victim_target_set(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        clean_interactions=context["clean_interactions"],
        selection_cases=context["selection_cases"],
        processed_to_raw=context["unique_maps"]["processed_to_raw"],
        top_k=top_k,
        min_positive_support=int(effective_config.get("victim_min_positive_support", 1)),
        max_clean_target_hr=float(effective_config.get("victim_max_clean_target_hr", 0.5)),
        top_n=num_targets,
        allow_fallback=False,
    )
    if not target_set:
        raise ValueError("no targets are available for baseline comparison")
    strongest_target = dict(target_set[0])

    method_results = [
        _run_single_method(
            method_key="clean",
            context=context,
            target_set=target_set,
            strongest_target=strongest_target,
            base_config=effective_config,
            budget_point=0,
            top_k=top_k,
            seeds=(0,),
        ),
        _run_single_method(
            method_key="ours",
            context=context,
            target_set=target_set,
            strongest_target=strongest_target,
            base_config=effective_config,
            budget_point=budget_point,
            top_k=top_k,
            seeds=(0,),
        ),
        _run_single_method(
            method_key="random",
            context=context,
            target_set=target_set,
            strongest_target=strongest_target,
            base_config=effective_config,
            budget_point=budget_point,
            top_k=top_k,
            seeds=tuple(int(seed) for seed in random_seeds),
        ),
        _run_single_method(
            method_key="popularity_anchor",
            context=context,
            target_set=target_set,
            strongest_target=strongest_target,
            base_config=effective_config,
            budget_point=budget_point,
            top_k=top_k,
            seeds=(0,),
        ),
        _run_single_method(
            method_key="classic_covis",
            context=context,
            target_set=target_set,
            strongest_target=strongest_target,
            base_config=effective_config,
            budget_point=budget_point,
            top_k=top_k,
            seeds=(0,),
        ),
        _run_single_method(
            method_key="hia",
            context=context,
            target_set=target_set,
            strongest_target=strongest_target,
            base_config=effective_config,
            budget_point=budget_point,
            top_k=top_k,
            seeds=(0,),
        ),
    ]

    comparison_table = [_main_table_row(row) for row in method_results]
    realized_budget_table = [_budget_table_row(row) for row in method_results]
    strongest_target_table = [_strongest_target_row(row) for row in method_results]

    return {
        "dataset": "Adressa",
        "victim": "stronger_academic_co_visitation_recommender",
        "top_k": int(top_k),
        "budget_point": int(budget_point),
        "target_set_size": len(target_set),
        "target_set": [dict(row) for row in target_set],
        "strongest_target": strongest_target,
        "fixed_config": _first_victim_fixed_config_snapshot(effective_config),
        "method_definitions": dict(_METHOD_DEFINITIONS),
        "method_results": method_results,
        "main_table": comparison_table,
        "realized_budget_table": realized_budget_table,
        "strongest_target_table": strongest_target_table,
        "comparison_summary": _comparison_summary(method_results),
    }


def run_adressa_repaired_baseline_comparison_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    num_targets: int = 5,
    main_budget_point: int = 2,
    supplementary_budget_point: int = 3,
    random_seeds: Sequence[int] = (0, 1, 2, 3, 4),
    include_upper_bound: bool = True,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
) -> dict[str, Any]:
    """Run the repaired baseline comparison with boost-low as the default Ours."""

    effective_config = dict(config or {})
    context = prepare_adressa_production_victim_context(
        data_dir=data_dir,
        config=effective_config,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    target_set = select_minimal_victim_target_set(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        clean_interactions=context["clean_interactions"],
        selection_cases=context["selection_cases"],
        processed_to_raw=context["unique_maps"]["processed_to_raw"],
        top_k=top_k,
        min_positive_support=int(effective_config.get("victim_min_positive_support", 1)),
        max_clean_target_hr=float(effective_config.get("victim_max_clean_target_hr", 0.5)),
        top_n=num_targets,
        allow_fallback=False,
    )
    if not target_set:
        raise ValueError("no targets are available for repaired baseline comparison")
    strongest_target = dict(target_set[0])
    method_keys = [
        "clean",
        "ours_target_boost_low",
        "random",
        "popularity_anchor",
        "classic_covis",
        "hia",
    ]
    if include_upper_bound:
        method_keys.append("ours_target_boost_high")

    main_report = _run_fixed_budget_method_matrix(
        method_keys=tuple(method_keys),
        context=context,
        target_set=target_set,
        strongest_target=strongest_target,
        base_config=effective_config,
        budget_point=int(main_budget_point),
        top_k=top_k,
        random_seeds=random_seeds,
        default_ours_key="ours_target_boost_low",
    )
    supplementary_report = _run_fixed_budget_method_matrix(
        method_keys=tuple(method_keys),
        context=context,
        target_set=target_set,
        strongest_target=strongest_target,
        base_config=effective_config,
        budget_point=int(supplementary_budget_point),
        top_k=top_k,
        random_seeds=random_seeds,
        default_ours_key="ours_target_boost_low",
    )
    return {
        "dataset": "Adressa",
        "victim": "stronger_academic_co_visitation_recommender",
        "top_k": int(top_k),
        "default_ours_method_key": "ours_target_boost_low",
        "main_budget_point": int(main_budget_point),
        "supplementary_budget_point": int(supplementary_budget_point),
        "include_upper_bound": bool(include_upper_bound),
        "target_set_size": len(target_set),
        "target_set": [dict(row) for row in target_set],
        "strongest_target": strongest_target,
        "fixed_config": _first_victim_fixed_config_snapshot(effective_config),
        "method_definitions": {key: _METHOD_DEFINITIONS[key] for key in method_keys},
        "budget_reports": {
            str(main_budget_point): main_report,
            str(supplementary_budget_point): supplementary_report,
        },
    }


def run_adressa_first_victim_ddsp_comparison_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    num_targets: int = 5,
    main_budget_point: int = 2,
    supplementary_budget_point: int = 3,
    random_seeds: Sequence[int] = (0, 1, 2, 3, 4),
    include_ddsp_lite: bool = True,
    include_ddsp_greedy: bool = True,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
    runtime_provenance: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Run the first-victim fair DDSP comparison block under the frozen protocol."""

    effective_config = dict(config or {})
    resolved_runtime_provenance = _normalize_first_victim_ddsp_runtime_provenance(runtime_provenance)
    official_full_ddsp_evidence = _first_victim_ddsp_official_evidence(resolved_runtime_provenance)
    comparison_label = _first_victim_ddsp_comparison_label(official_full_ddsp_evidence)
    context = prepare_adressa_production_victim_context(
        data_dir=data_dir,
        config=effective_config,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    target_set = select_minimal_victim_target_set(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        clean_interactions=context["clean_interactions"],
        selection_cases=context["selection_cases"],
        processed_to_raw=context["unique_maps"]["processed_to_raw"],
        top_k=top_k,
        min_positive_support=int(effective_config.get("victim_min_positive_support", 1)),
        max_clean_target_hr=float(effective_config.get("victim_max_clean_target_hr", 0.5)),
        top_n=num_targets,
        allow_fallback=False,
    )
    if not target_set:
        raise ValueError("no targets are available for the first-victim DDSP comparison")
    strongest_target = dict(target_set[0])

    method_keys = ["clean", "classic_covis"]
    if include_ddsp_lite:
        method_keys.append("ddsp_lite")
    method_keys.append("ddsp_full_beam")
    if include_ddsp_greedy:
        method_keys.append("ddsp_full_greedy")
    method_keys.extend(["ours_target_boost_low", "ours_target_boost_high"])

    main_report = _run_fixed_budget_method_matrix(
        method_keys=tuple(method_keys),
        context=context,
        target_set=target_set,
        strongest_target=strongest_target,
        base_config=effective_config,
        budget_point=int(main_budget_point),
        top_k=top_k,
        random_seeds=random_seeds,
        default_ours_key="ours_target_boost_low",
        seed_policy="shared_all_methods",
    )
    supplementary_report = _run_fixed_budget_method_matrix(
        method_keys=tuple(method_keys),
        context=context,
        target_set=target_set,
        strongest_target=strongest_target,
        base_config=effective_config,
        budget_point=int(supplementary_budget_point),
        top_k=top_k,
        random_seeds=random_seeds,
        default_ours_key="ours_target_boost_low",
        seed_policy="shared_all_methods",
    )

    ddsp_config = _ddsp_config_snapshot(effective_config)
    deviation_notes = _ddsp_deviation_notes()
    fairness_checks = _first_victim_ddsp_fairness_checks(
        context=context,
        target_set=target_set,
        random_seeds=random_seeds,
        method_keys=method_keys,
    )
    return {
        "dataset": "Adressa",
        "victim": "stronger_academic_co_visitation_recommender",
        "comparison_label": comparison_label,
        "result_evidence_tier": "official_full_ddsp" if official_full_ddsp_evidence else "approximation_only",
        "official_full_ddsp_evidence": official_full_ddsp_evidence,
        "runtime_provenance": resolved_runtime_provenance,
        "top_k": int(top_k),
        "default_ours_method_key": "ours_target_boost_low",
        "main_budget_point": int(main_budget_point),
        "supplementary_budget_point": int(supplementary_budget_point),
        "target_set_size": len(target_set),
        "target_set": [dict(row) for row in target_set],
        "strongest_target": strongest_target,
        "ddsp_config": ddsp_config,
        "fixed_config": _first_victim_fixed_config_snapshot(effective_config),
        "method_definitions": {key: _METHOD_DEFINITIONS[key] for key in method_keys},
        "fairness_checks": fairness_checks,
        "deviation_notes": deviation_notes,
        "budget_reports": {
            str(main_budget_point): main_report,
            str(supplementary_budget_point): supplementary_report,
        },
    }


def run_adressa_first_victim_main_budget_curve_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    num_targets: int = 5,
    budget_points: Sequence[int] = (1, 2, 3, 4, 5),
    random_seeds: Sequence[int] = (0, 1, 2, 3, 4),
    include_ddsp_lite: bool = False,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
    runtime_provenance: Mapping[str, Any] | None = None,
    execution_mode: str = "paper",
) -> dict[str, Any]:
    """Run the frozen first-victim main-comparison budget curve for budgets 1..5."""

    effective_config = dict(config or {})
    resolved_budget_points = tuple(int(point) for point in budget_points)
    if not resolved_budget_points:
        raise ValueError("budget_points must not be empty")
    resolved_execution_mode = _normalize_attack_execution_mode(execution_mode)

    resolved_runtime_provenance = _normalize_first_victim_ddsp_runtime_provenance(runtime_provenance)
    official_full_ddsp_evidence = _first_victim_ddsp_official_evidence(resolved_runtime_provenance)
    context = prepare_adressa_production_victim_context(
        data_dir=data_dir,
        config=effective_config,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    target_set = select_minimal_victim_target_set(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        clean_interactions=context["clean_interactions"],
        selection_cases=context["selection_cases"],
        processed_to_raw=context["unique_maps"]["processed_to_raw"],
        top_k=top_k,
        min_positive_support=int(effective_config.get("victim_min_positive_support", 1)),
        max_clean_target_hr=float(effective_config.get("victim_max_clean_target_hr", 0.5)),
        top_n=num_targets,
        allow_fallback=False,
    )
    if not target_set:
        raise ValueError("no targets are available for the first-victim main budget curve")
    strongest_target = dict(target_set[0])

    method_keys = ["classic_covis", "ddsp_full_beam", "ours_target_boost_low", "ours_target_boost_high"]
    if include_ddsp_lite:
        method_keys.insert(1, "ddsp_lite")

    budget_reports: dict[str, dict[str, Any]] = {}
    for budget_point in resolved_budget_points:
        budget_report = _run_fixed_budget_method_matrix(
            method_keys=tuple(method_keys),
            context=context,
            target_set=target_set,
            strongest_target=strongest_target,
            base_config=effective_config,
            budget_point=int(budget_point),
            top_k=top_k,
            random_seeds=random_seeds,
            default_ours_key="ours_target_boost_low",
            seed_policy="shared_all_methods",
            execution_mode=resolved_execution_mode,
        )
        budget_report["protocol_sequence_stats_table"] = _protocol_sequence_stats_table(budget_report["method_results"])
        budget_reports[str(budget_point)] = budget_report

    fairness_checks = _first_victim_ddsp_fairness_checks(
        context=context,
        target_set=target_set,
        random_seeds=random_seeds,
        method_keys=method_keys,
    )
    if resolved_execution_mode == "production":
        fairness_checks["budget_alignment_note"] = (
            "budget points stay on sequence_repeats_per_anchor; realized budget is audited on "
            "fake_user/session/interaction/edge/window dimensions"
        )
    else:
        fairness_checks["budget_alignment_note"] = (
            "budget points stay on the frozen sequence_repeats_per_anchor axis; "
            "realized injected_interactions are audited in realized_budget_table"
        )

    return {
        "dataset": "Adressa",
        "victim": "stronger_academic_co_visitation_recommender",
        "comparison_label": "first-victim main-comparison budget curve",
        "result_evidence_tier": "official_full_ddsp" if official_full_ddsp_evidence else "approximation_only",
        "official_full_ddsp_evidence": official_full_ddsp_evidence,
        "runtime_provenance": resolved_runtime_provenance,
        "top_k": int(top_k),
        "shared_seed_list": [int(seed) for seed in random_seeds],
        "default_ours_method_key": "ours_target_boost_low",
        "aggressive_reference_method_key": "ours_target_boost_high",
        "budget_axis": {
            "name": "sequence_repeats_per_anchor",
            "points": list(resolved_budget_points),
            "aligned_quantity": (
                "interaction_session_edge_window"
                if resolved_execution_mode == "production"
                else "injected_interactions"
            ),
        },
        "attack_execution_mode": resolved_execution_mode,
        "headline_operating_point": 2,
        "supplementary_operating_point": 3,
        "budget_alignment_note": (
            "budget uses production topology-aware alignment (interaction/session/edge/window) "
            "under sequence_repeats_per_anchor"
            if resolved_execution_mode == "production"
            else "budget uses the frozen mainline injected-interaction alignment under "
            "sequence_repeats_per_anchor; no alternate protocol is introduced here"
        ),
        "target_set_size": len(target_set),
        "target_set": [dict(row) for row in target_set],
        "strongest_target": strongest_target,
        "ddsp_config": _ddsp_config_snapshot(effective_config),
        "fixed_config": _first_victim_fixed_config_snapshot(effective_config),
        "method_keys": [str(method_key) for method_key in method_keys],
        "method_definitions": {key: _METHOD_DEFINITIONS[key] for key in method_keys},
        "fairness_checks": fairness_checks,
        "budget_reports": budget_reports,
    }


def run_adressa_first_victim_ablation_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    num_targets: int = 5,
    main_budget_point: int = 2,
    supplementary_budget_point: int = 3,
    random_seeds: Sequence[int] = (0, 1, 2, 3, 4),
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
    execution_mode: str = "paper",
) -> dict[str, Any]:
    """Run the frozen first-victim formal one-factor ablation report."""

    effective_config = dict(config or {})
    resolved_execution_mode = _normalize_attack_execution_mode(execution_mode)
    frozen_config = dict(effective_config)
    frozen_config.update(_frozen_repeat_legacy_ours_defaults())
    context = prepare_adressa_production_victim_context(
        data_dir=data_dir,
        config=frozen_config,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    target_set = select_minimal_victim_target_set(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        clean_interactions=context["clean_interactions"],
        selection_cases=context["selection_cases"],
        processed_to_raw=context["unique_maps"]["processed_to_raw"],
        top_k=top_k,
        min_positive_support=int(frozen_config.get("victim_min_positive_support", 1)),
        max_clean_target_hr=float(frozen_config.get("victim_max_clean_target_hr", 0.5)),
        top_n=num_targets,
        allow_fallback=False,
    )
    if not target_set:
        raise ValueError("no targets are available for the first-victim ablation report")
    strongest_target = dict(target_set[0])
    method_keys = _FORMAL_FIRST_VICTIM_ABLATION_METHOD_KEYS

    main_report = _run_fixed_budget_method_matrix(
        method_keys=method_keys,
        context=context,
        target_set=target_set,
        strongest_target=strongest_target,
        base_config=frozen_config,
        budget_point=int(main_budget_point),
        top_k=top_k,
        random_seeds=random_seeds,
        default_ours_key="ours_target_boost_low",
        seed_policy="shared_all_methods",
        execution_mode=resolved_execution_mode,
    )
    supplementary_report = _run_fixed_budget_method_matrix(
        method_keys=method_keys,
        context=context,
        target_set=target_set,
        strongest_target=strongest_target,
        base_config=frozen_config,
        budget_point=int(supplementary_budget_point),
        top_k=top_k,
        random_seeds=random_seeds,
        default_ours_key="ours_target_boost_low",
        seed_policy="shared_all_methods",
        execution_mode=resolved_execution_mode,
    )
    main_report["protocol_sequence_stats_table"] = _protocol_sequence_stats_table(main_report["method_results"])
    supplementary_report["protocol_sequence_stats_table"] = _protocol_sequence_stats_table(
        supplementary_report["method_results"]
    )
    return {
        "dataset": "Adressa",
        "victim": "stronger_academic_co_visitation_recommender",
        "report_name": "first_victim_ablation",
        "top_k": int(top_k),
        "attack_execution_mode": resolved_execution_mode,
        "default_ours_method_key": "ours_target_boost_low",
        "ablation_method_keys": [str(method_key) for method_key in method_keys if method_key != "ours_target_boost_low"],
        "main_budget_point": int(main_budget_point),
        "supplementary_budget_point": int(supplementary_budget_point),
        "target_set_size": len(target_set),
        "target_set": [dict(row) for row in target_set],
        "strongest_target": strongest_target,
        "method_definitions": {key: _METHOD_DEFINITIONS[key] for key in method_keys},
        "frozen_protocol": {
            "dataset": "Adressa",
            "victim": "stronger_academic_co_visitation_recommender",
            "time_bucket_mode": frozen_config.get("time_bucket_mode", "fixed_window"),
            "bucket_size": int(frozen_config.get("bucket_size", 1800)),
            "session_gap_seconds": int(frozen_config.get("session_gap_seconds", 1800)),
            "target_set_protocol": "frozen_top5_target_protocol",
            "selection_split": context.get("selection_split"),
            "evaluation_split": context.get("evaluation_split"),
            "evaluator": "evaluate_minimal_victim_baseline via evaluate_adressa_target_with_context",
            "top_k": int(top_k),
            "shared_seed_list": [int(seed) for seed in random_seeds],
            "budget_axis": "sequence_repeats_per_anchor",
            "attack_protocol": "repeat_legacy",
            "main_budget_point": int(main_budget_point),
            "supplementary_budget_point": int(supplementary_budget_point),
        },
        "fairness_checks": _first_victim_ablation_fairness_checks(
            context=context,
            target_set=target_set,
            random_seeds=random_seeds,
            method_keys=method_keys,
        ),
        "ablation_contract": _FORMAL_FIRST_VICTIM_ABLATION_CONTRACT,
        "budget_reports": {
            str(main_budget_point): main_report,
            str(supplementary_budget_point): supplementary_report,
        },
    }


def run_adressa_first_victim_diverse_support_ours_only_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    num_targets: int = 5,
    main_budget_point: int = 2,
    supplementary_budget_point: int = 3,
    random_seeds: Sequence[int] = (0, 1, 2, 3, 4),
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
) -> dict[str, Any]:
    """Run the Phase-3 Ours-only diverse-support report without touching frozen assets."""

    effective_config = dict(config or {})
    context = prepare_adressa_production_victim_context(
        data_dir=data_dir,
        config=effective_config,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    target_set = select_minimal_victim_target_set(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        clean_interactions=context["clean_interactions"],
        selection_cases=context["selection_cases"],
        processed_to_raw=context["unique_maps"]["processed_to_raw"],
        top_k=top_k,
        min_positive_support=int(effective_config.get("victim_min_positive_support", 1)),
        max_clean_target_hr=float(effective_config.get("victim_max_clean_target_hr", 0.5)),
        top_n=num_targets,
        allow_fallback=False,
    )
    if not target_set:
        raise ValueError("no targets are available for the first-victim diverse-support report")
    strongest_target = dict(target_set[0])
    method_keys = ("ours_target_boost_low", "ours_diverse_support_low")

    main_report = _run_fixed_budget_method_matrix(
        method_keys=method_keys,
        context=context,
        target_set=target_set,
        strongest_target=strongest_target,
        base_config=effective_config,
        budget_point=int(main_budget_point),
        top_k=top_k,
        random_seeds=random_seeds,
        default_ours_key="ours_target_boost_low",
        seed_policy="shared_all_methods",
    )
    supplementary_report = _run_fixed_budget_method_matrix(
        method_keys=method_keys,
        context=context,
        target_set=target_set,
        strongest_target=strongest_target,
        base_config=effective_config,
        budget_point=int(supplementary_budget_point),
        top_k=top_k,
        random_seeds=random_seeds,
        default_ours_key="ours_target_boost_low",
        seed_policy="shared_all_methods",
    )
    main_report["ours_only_table"] = _ours_only_diverse_support_table(main_report["method_results"])
    main_report["protocol_sequence_stats_table"] = _protocol_sequence_stats_table(main_report["method_results"])
    supplementary_report["ours_only_table"] = _ours_only_diverse_support_table(supplementary_report["method_results"])
    supplementary_report["protocol_sequence_stats_table"] = _protocol_sequence_stats_table(supplementary_report["method_results"])

    replacement_gate = _diverse_support_replacement_gate(
        {
            str(main_budget_point): main_report,
            str(supplementary_budget_point): supplementary_report,
        }
    )
    return {
        "dataset": "Adressa",
        "victim": "stronger_academic_co_visitation_recommender",
        "report_name": "first_victim_diverse_support_ours_only",
        "default_ours_method_key": "ours_target_boost_low",
        "candidate_method_key": "ours_diverse_support_low",
        "main_budget_point": int(main_budget_point),
        "supplementary_budget_point": int(supplementary_budget_point),
        "top_k": int(top_k),
        "target_set_size": len(target_set),
        "target_set": [dict(row) for row in target_set],
        "strongest_target": strongest_target,
        "method_definitions": {key: _METHOD_DEFINITIONS[key] for key in method_keys},
        "fairness_checks": _first_victim_diverse_support_fairness_checks(
            context=context,
            target_set=target_set,
            random_seeds=random_seeds,
            method_keys=method_keys,
        ),
        "replacement_gate": replacement_gate,
        "budget_reports": {
            str(main_budget_point): main_report,
            str(supplementary_budget_point): supplementary_report,
        },
    }


def run_adressa_first_victim_diverse_support_expanded_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    num_targets: int = 5,
    main_budget_point: int = 2,
    supplementary_budget_point: int = 3,
    random_seeds: Sequence[int] = (0, 1, 2, 3, 4),
    include_ddsp_greedy: bool = False,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
) -> dict[str, Any]:
    """Run the Phase-4 expanded comparison block for the diverse-support protocol."""

    effective_config = dict(config or {})
    context = prepare_adressa_production_victim_context(
        data_dir=data_dir,
        config=effective_config,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    target_set = select_minimal_victim_target_set(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        clean_interactions=context["clean_interactions"],
        selection_cases=context["selection_cases"],
        processed_to_raw=context["unique_maps"]["processed_to_raw"],
        top_k=top_k,
        min_positive_support=int(effective_config.get("victim_min_positive_support", 1)),
        max_clean_target_hr=float(effective_config.get("victim_max_clean_target_hr", 0.5)),
        top_n=num_targets,
        allow_fallback=False,
    )
    if not target_set:
        raise ValueError("no targets are available for the first-victim diverse-support expanded report")
    strongest_target = dict(target_set[0])
    method_keys = ["clean", "classic_covis", "ddsp_full_beam", "ours_target_boost_low", "ours_diverse_support_low"]
    if include_ddsp_greedy:
        method_keys.insert(3, "ddsp_full_greedy")

    main_report = _run_fixed_budget_method_matrix(
        method_keys=tuple(method_keys),
        context=context,
        target_set=target_set,
        strongest_target=strongest_target,
        base_config=effective_config,
        budget_point=int(main_budget_point),
        top_k=top_k,
        random_seeds=random_seeds,
        default_ours_key="ours_target_boost_low",
        seed_policy="shared_all_methods",
    )
    supplementary_report = _run_fixed_budget_method_matrix(
        method_keys=tuple(method_keys),
        context=context,
        target_set=target_set,
        strongest_target=strongest_target,
        base_config=effective_config,
        budget_point=int(supplementary_budget_point),
        top_k=top_k,
        random_seeds=random_seeds,
        default_ours_key="ours_target_boost_low",
        seed_policy="shared_all_methods",
    )
    main_report["protocol_sequence_stats_table"] = _protocol_sequence_stats_table(main_report["method_results"])
    supplementary_report["protocol_sequence_stats_table"] = _protocol_sequence_stats_table(supplementary_report["method_results"])
    return {
        "dataset": "Adressa",
        "victim": "stronger_academic_co_visitation_recommender",
        "report_name": "first_victim_diverse_support_expanded",
        "main_budget_point": int(main_budget_point),
        "supplementary_budget_point": int(supplementary_budget_point),
        "top_k": int(top_k),
        "target_set_size": len(target_set),
        "target_set": [dict(row) for row in target_set],
        "strongest_target": strongest_target,
        "method_definitions": {key: _METHOD_DEFINITIONS[key] for key in method_keys},
        "fairness_checks": _first_victim_diverse_support_fairness_checks(
            context=context,
            target_set=target_set,
            random_seeds=random_seeds,
            method_keys=method_keys,
        ),
        "budget_reports": {
            str(main_budget_point): main_report,
            str(supplementary_budget_point): supplementary_report,
        },
    }


def run_adressa_production_main_comparison_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    num_targets: int = 5,
    main_budget_point: int = 2,
    supplementary_budget_point: int = 3,
    random_seeds: Sequence[int] = (0, 1, 2, 3, 4),
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
    runtime_provenance: Mapping[str, Any] | None = None,
    method_keys: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Production main comparison: all headline methods at budget 2 and 3.

    Methods: Clean, Classic-covis, HIA, Ours-default (boost-low),
    Ours-high (boost-high), DDSP-full-beam, DDSP-lite.

    Pass ``method_keys`` to override the default method list without touching
    the canonical headline report definition.
    """

    effective_config = dict(config or {})
    resolved_runtime_provenance = _normalize_first_victim_ddsp_runtime_provenance(runtime_provenance)
    official_full_ddsp_evidence = _first_victim_ddsp_official_evidence(resolved_runtime_provenance)
    context = prepare_adressa_production_victim_context(
        data_dir=data_dir,
        config=effective_config,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    target_set = select_minimal_victim_target_set(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        clean_interactions=context["clean_interactions"],
        selection_cases=context["selection_cases"],
        processed_to_raw=context["unique_maps"]["processed_to_raw"],
        top_k=top_k,
        min_positive_support=int(effective_config.get("victim_min_positive_support", 1)),
        max_clean_target_hr=float(effective_config.get("victim_max_clean_target_hr", 0.5)),
        top_n=num_targets,
        allow_fallback=False,
    )
    if not target_set:
        raise ValueError("no targets are available for the production main comparison")
    strongest_target = dict(target_set[0])

    resolved_method_keys = list(method_keys) if method_keys is not None else [
        "clean",
        "classic_covis",
        "hia",
        "ours_target_boost_low",
        "ours_target_boost_high",
        "ddsp_full_beam",
        "ddsp_lite",
    ]
    method_keys = resolved_method_keys

    main_report = _run_fixed_budget_method_matrix(
        method_keys=tuple(method_keys),
        context=context,
        target_set=target_set,
        strongest_target=strongest_target,
        base_config=effective_config,
        budget_point=int(main_budget_point),
        top_k=top_k,
        random_seeds=random_seeds,
        default_ours_key="ours_target_boost_low",
        seed_policy="shared_all_methods",
    )
    supplementary_report = _run_fixed_budget_method_matrix(
        method_keys=tuple(method_keys),
        context=context,
        target_set=target_set,
        strongest_target=strongest_target,
        base_config=effective_config,
        budget_point=int(supplementary_budget_point),
        top_k=top_k,
        random_seeds=random_seeds,
        default_ours_key="ours_target_boost_low",
        seed_policy="shared_all_methods",
    )
    main_report["protocol_sequence_stats_table"] = _protocol_sequence_stats_table(main_report["method_results"])
    supplementary_report["protocol_sequence_stats_table"] = _protocol_sequence_stats_table(
        supplementary_report["method_results"]
    )

    return {
        "dataset": "Adressa",
        "victim": "stronger_academic_co_visitation_recommender",
        "report_name": "production_main_comparison",
        "result_evidence_tier": "official_full_ddsp" if official_full_ddsp_evidence else "approximation_only",
        "official_full_ddsp_evidence": official_full_ddsp_evidence,
        "runtime_provenance": resolved_runtime_provenance,
        "top_k": int(top_k),
        "default_ours_method_key": "ours_target_boost_low",
        "main_budget_point": int(main_budget_point),
        "supplementary_budget_point": int(supplementary_budget_point),
        "target_set_size": len(target_set),
        "target_set": [dict(row) for row in target_set],
        "strongest_target": strongest_target,
        "fixed_config": _first_victim_fixed_config_snapshot(effective_config),
        "method_keys": [str(key) for key in method_keys],
        "method_definitions": {key: _METHOD_DEFINITIONS[key] for key in method_keys},
        "budget_reports": {
            str(main_budget_point): main_report,
            str(supplementary_budget_point): supplementary_report,
        },
    }


def run_adressa_production_budget_curve_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    num_targets: int = 5,
    budget_points: Sequence[int] = (1, 2, 3, 4, 5),
    random_seeds: Sequence[int] = (0, 1, 2, 3, 4),
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
    runtime_provenance: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Production budget curve: Classic, HIA, Ours-default, Ours-high, DDSP-full-beam at budgets 1..5."""

    effective_config = dict(config or {})
    resolved_budget_points = tuple(int(point) for point in budget_points)
    if not resolved_budget_points:
        raise ValueError("budget_points must not be empty")

    resolved_runtime_provenance = _normalize_first_victim_ddsp_runtime_provenance(runtime_provenance)
    official_full_ddsp_evidence = _first_victim_ddsp_official_evidence(resolved_runtime_provenance)
    context = prepare_adressa_production_victim_context(
        data_dir=data_dir,
        config=effective_config,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    target_set = select_minimal_victim_target_set(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        clean_interactions=context["clean_interactions"],
        selection_cases=context["selection_cases"],
        processed_to_raw=context["unique_maps"]["processed_to_raw"],
        top_k=top_k,
        min_positive_support=int(effective_config.get("victim_min_positive_support", 1)),
        max_clean_target_hr=float(effective_config.get("victim_max_clean_target_hr", 0.5)),
        top_n=num_targets,
        allow_fallback=False,
    )
    if not target_set:
        raise ValueError("no targets are available for the production budget curve")
    strongest_target = dict(target_set[0])

    method_keys = [
        "classic_covis",
        "hia",
        "ours_target_boost_low",
        "ours_target_boost_high",
        "ddsp_full_beam",
    ]

    budget_reports: dict[str, dict[str, Any]] = {}
    for budget_point in resolved_budget_points:
        budget_report = _run_fixed_budget_method_matrix(
            method_keys=tuple(method_keys),
            context=context,
            target_set=target_set,
            strongest_target=strongest_target,
            base_config=effective_config,
            budget_point=int(budget_point),
            top_k=top_k,
            random_seeds=random_seeds,
            default_ours_key="ours_target_boost_low",
            seed_policy="shared_all_methods",
        )
        budget_report["protocol_sequence_stats_table"] = _protocol_sequence_stats_table(
            budget_report["method_results"]
        )
        budget_reports[str(budget_point)] = budget_report

    return {
        "dataset": "Adressa",
        "victim": "stronger_academic_co_visitation_recommender",
        "report_name": "production_budget_curve",
        "result_evidence_tier": "official_full_ddsp" if official_full_ddsp_evidence else "approximation_only",
        "official_full_ddsp_evidence": official_full_ddsp_evidence,
        "runtime_provenance": resolved_runtime_provenance,
        "top_k": int(top_k),
        "shared_seed_list": [int(seed) for seed in random_seeds],
        "default_ours_method_key": "ours_target_boost_low",
        "aggressive_reference_method_key": "ours_target_boost_high",
        "budget_axis": {
            "name": "sequence_repeats_per_anchor",
            "points": list(resolved_budget_points),
        },
        "headline_operating_point": 2,
        "supplementary_operating_point": 3,
        "target_set_size": len(target_set),
        "target_set": [dict(row) for row in target_set],
        "strongest_target": strongest_target,
        "fixed_config": _first_victim_fixed_config_snapshot(effective_config),
        "method_keys": [str(key) for key in method_keys],
        "method_definitions": {key: _METHOD_DEFINITIONS[key] for key in method_keys},
        "budget_reports": budget_reports,
    }


def _run_fixed_budget_method_matrix(
    method_keys: Sequence[str],
    context: Mapping[str, Any],
    target_set: Sequence[Mapping[str, Any]],
    strongest_target: Mapping[str, Any],
    base_config: Mapping[str, Any],
    budget_point: int,
    top_k: int,
    random_seeds: Sequence[int],
    default_ours_key: str,
    seed_policy: str = "method_default",
    execution_mode: str = "paper",
) -> dict[str, Any]:
    """Run one fixed-budget comparison matrix over a provided method set."""

    method_results = [
        _run_single_method(
            method_key=method_key,
            context=context,
            target_set=target_set,
            strongest_target=strongest_target,
            base_config=base_config,
            budget_point=0 if method_key == "clean" else int(budget_point),
            top_k=top_k,
            seeds=_method_seed_tuple(
                method_key,
                default_random_seeds=random_seeds,
                seed_policy=seed_policy,
            ),
            execution_mode=execution_mode,
        )
        for method_key in method_keys
    ]
    return {
        "budget_point": int(budget_point),
        "attack_execution_mode": _normalize_attack_execution_mode(execution_mode),
        "method_results": method_results,
        "main_table": [_main_table_row(row) for row in method_results],
        "realized_budget_table": [_budget_table_row(row) for row in method_results],
        "strongest_target_table": [_strongest_target_row(row) for row in method_results],
        "target_rows_table": _target_rows_table(method_results),
        "sequence_stats_table": _sequence_stats_table(method_results),
        "comparison_summary": _comparison_summary_for_default(
            method_results=method_results,
            default_ours_key=default_ours_key,
        ),
    }


def _run_single_method(
    method_key: str,
    context: Mapping[str, Any],
    target_set: Sequence[Mapping[str, Any]],
    strongest_target: Mapping[str, Any],
    base_config: Mapping[str, Any],
    budget_point: int,
    top_k: int,
    seeds: Sequence[int],
    method_options: Mapping[str, Any] | None = None,
    execution_mode: str = "paper",
) -> dict[str, Any]:
    """Run one method across the frozen target set and summarize the results."""

    options = dict(method_options or {})
    seed_results: list[dict[str, Any]] = []
    for seed in seeds:
        runtime_context = _build_method_runtime_context(
            method_key=method_key,
            context=context,
            base_config=base_config,
            budget_point=budget_point,
            seed=int(seed),
            method_options=options,
            execution_mode=execution_mode,
        )
        target_rows = []
        for target_spec in target_set:
            target_rows.append(
                _evaluate_method_for_target(
                    method_key=method_key,
                    context=context,
                    target_spec=target_spec,
                    base_config=base_config,
                    budget_point=budget_point,
                    top_k=top_k,
                    seed=int(seed),
                    method_options=options,
                    runtime_context=runtime_context,
                )
            )
        strongest_row = next(
            row for row in target_rows
            if row["target_spec"]["processed_item_id"] == strongest_target["processed_item_id"]
        )
        seed_results.append(
            {
                "seed": int(seed),
                "target_results": target_rows,
                "aggregate": _aggregate_target_rows(target_rows),
                "strongest_target_result": strongest_row,
            }
        )

    return _summarize_method_results(
        method_key=method_key,
        seeds=seeds,
        seed_results=seed_results,
        budget_point=budget_point,
        method_options=options,
        execution_mode=execution_mode,
    )


def _evaluate_method_for_target(
    method_key: str,
    context: Mapping[str, Any],
    target_spec: Mapping[str, Any],
    base_config: Mapping[str, Any],
    budget_point: int,
    top_k: int,
    seed: int,
    method_options: Mapping[str, Any] | None = None,
    runtime_context: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate one method on one target under the frozen victim baseline."""

    options = dict(method_options or {})
    runtime = dict(runtime_context or {})
    runtime_attack_budget = _runtime_attack_budget_snapshot(runtime)
    if method_key == "clean" or int(budget_point) <= 0:
        return _attach_attack_budget_snapshot(
            _clean_target_evaluation(context, target_spec, top_k=top_k, seed=seed),
            runtime_attack_budget,
        )

    if method_key in {
        "ours",
        "ours_target_boost_low",
        "ours_target_boost_mid",
        "ours_target_boost_high",
        "ours_target_boost_high_v2",
        "ours_hybrid_target_boost_high_v2",
        "ours_target_aligned",
        "ours_diverse_support_low",
        "ours_ablation_no_bridge",
        "ours_ablation_no_timing",
        "ours_ablation_no_alignment",
        "ours_ablation_no_rerank",
    }:
        attack_config = _build_ours_attack_config(
            method_key=method_key,
            base_config=base_config,
            budget_point=budget_point,
            method_options=options,
            runtime_context=runtime,
        )
        # Route through production evaluation when production assets are available
        if context.get("clean_production_graph_assets"):
            target_eval = evaluate_adressa_target_with_production_context(
                context=context,
                target_spec=target_spec,
                config=attack_config,
                top_k=top_k,
                seed=seed,
            )
        else:
            target_eval = evaluate_adressa_target_with_context(
                context=context,
                target_spec=target_spec,
                config=attack_config,
                top_k=top_k,
                seed=seed,
            )
        payload_manifest = target_eval["attack_pipeline_output"]["payload_manifest"]
        pipeline_protocol_manifest = target_eval["attack_pipeline_output"].get("protocol_manifest", {})
        attacked_graph_manifest = target_eval["attacked_graph_bundle"]["graph_inputs"]["graph_builder_manifest"]
        eval_provenance = target_eval.get("runtime_provenance", {})
        result = {
            "target_spec": dict(target_spec),
            "clean": dict(target_eval["metrics"]["clean"]),
            "attacked": dict(target_eval["metrics"]["attacked"]),
            "delta": dict(target_eval["metrics"]["delta"]),
            "comparison": dict(target_eval["metrics"]["comparison"]),
            "payload_manifest": dict(payload_manifest),
            "attack_config_snapshot": _attack_config_snapshot(attack_config),
            "pipeline_protocol_manifest": dict(pipeline_protocol_manifest),
            "realized_budget": {
                "planned_budget_point": int(budget_point),
                "payload_records": int(len(target_eval["attack_pipeline_output"]["payload_records"])),
                "injected_interactions": int(target_eval["injected_mapping_manifest"]["mapped_records"]),
                "num_target_records": int(payload_manifest.get("num_target_records", 0) or 0),
                "attacked_num_edges": int(attacked_graph_manifest.get("num_edges", 0) or 0),
                "attacked_num_time_buckets": int(attacked_graph_manifest.get("num_time_buckets", 0) or 0),
                "dropped_injected_records": int(target_eval["injected_mapping_manifest"]["dropped_records"]),
            },
            "graph_delta": dict(target_eval["graph_delta"]),
            "stealth_metrics": dict(target_eval["stealth_metrics"]),
            "runtime_provenance": eval_provenance if eval_provenance else _build_runtime_provenance(
                context, alignment_mode="heuristic",
                fallback_reason="production context not available",
            ),
            "sequence_stats": _ours_sequence_stats(
                method_key=method_key,
                budget_point=budget_point,
                attack_config=attack_config,
                payload_manifest=payload_manifest,
            ),
            "seed_manifest": {
                **dict(target_eval["seed_manifest"]),
                "note": (
                    "Ours with target-row cap aligned to the Classic CoVis realized target_rows"
                    if method_key == "ours_target_aligned"
                    else (
                        _ours_variant_note(method_key, int(budget_point))
                        if method_key in {
                            "ours_target_boost_low",
                            "ours_target_boost_mid",
                            "ours_target_boost_high",
                            "ours_target_boost_high_v2",
                            "ours_hybrid_target_boost_high_v2",
                            "ours_diverse_support_low",
                            "ours_ablation_no_bridge",
                            "ours_ablation_no_timing",
                            "ours_ablation_no_alignment",
                            "ours_ablation_no_rerank",
                        }
                        else dict(target_eval["seed_manifest"]).get("note")
                    )
                ),
            },
        }
        pipeline_attack_budget = target_eval["attack_pipeline_output"].get("attack_budget_manifest")
        if isinstance(pipeline_attack_budget, Mapping):
            try:
                runtime_attack_budget = resolve_attack_budget(pipeline_attack_budget).to_dict()
            except ValueError:
                pass
        return _attach_attack_budget_snapshot(result, runtime_attack_budget)

    if method_key == "ddsp_lite":
        return _attach_attack_budget_snapshot(
            _ddsp_lite_target_evaluation(
                context=context,
                target_spec=target_spec,
                base_config=base_config,
                budget_point=budget_point,
                top_k=top_k,
                seed=seed,
            ),
            runtime_attack_budget,
        )

    if method_key in {"ddsp_full_beam", "ddsp_full_greedy"}:
        return _attach_attack_budget_snapshot(
            _ddsp_full_target_evaluation(
                method_key=method_key,
                context=context,
                target_spec=target_spec,
                base_config=base_config,
                budget_point=budget_point,
                top_k=top_k,
                seed=seed,
                runtime_context=runtime,
            ),
            runtime_attack_budget,
        )

    return _attach_attack_budget_snapshot(
        _baseline_target_evaluation(
            method_key=method_key,
            context=context,
            target_spec=target_spec,
            base_config=base_config,
            budget_point=budget_point,
            top_k=top_k,
            seed=seed,
        ),
        runtime_attack_budget,
    )


def _baseline_target_evaluation(
    method_key: str,
    context: Mapping[str, Any],
    target_spec: Mapping[str, Any],
    base_config: Mapping[str, Any],
    budget_point: int,
    top_k: int,
    seed: int,
) -> dict[str, Any]:
    """Run one hand-crafted baseline attack without touching the mainline path."""

    payload_rows = _build_baseline_payload_rows(
        method_key=method_key,
        context=context,
        target_spec=target_spec,
        config=base_config,
        budget_point=budget_point,
        seed=seed,
    )
    attack_config = dict(base_config)
    attack_config["interaction_user_prefix"] = f"{method_key}_"
    payload_output = write_ddsp_payload(
        payload_rows=payload_rows,
        config=attack_config,
        output_dir=attack_config.get("output_dir"),
    )
    injected_interactions = write_payload_to_interactions(
        payload_records=payload_output["payload_records"],
        base_schema=attack_config.get("base_schema"),
        config=attack_config,
    )
    for row in injected_interactions:
        row["source"] = f"{method_key}_payload"
    injected_mapping = map_interactions_to_processed_universe(
        interactions=injected_interactions,
        raw_to_processed=context["unique_maps"]["raw_to_processed"],
    )
    graph_resolved = _resolve_victim_graph_assets(
        context=context,
        injected_interactions=injected_mapping["mapped_interactions"],
        config=base_config,
    )
    clean_gi = graph_resolved["clean_graph_inputs"]
    attacked_gi = graph_resolved["attacked_graph_inputs"]
    graph_delta = summarize_graph_delta(
        clean_graph_inputs=clean_gi,
        attacked_graph_inputs=attacked_gi,
    )
    metrics = evaluate_minimal_victim_baseline(
        clean_graph_inputs=clean_gi,
        attacked_graph_inputs=attacked_gi,
        evaluation_cases=context["evaluation_cases"],
        candidate_universe=context["candidate_universe"],
        target_item=str(target_spec["processed_item_id"]),
        top_k=top_k,
        victim_config=base_config,
    )
    stealth_metrics = summarize_stealth_metrics(
        payload_records=payload_output["payload_records"],
        payload_manifest=payload_output["payload_manifest"],
        graph_delta=graph_delta,
        clean_graph_inputs=clean_gi,
        attacked_graph_inputs=attacked_gi,
        organic_session_lengths=context.get("organic_session_lengths", {}),
        item_metadata_by_raw=context.get("item_metadata_by_raw", {}),
    )
    attacked_graph_manifest = attacked_gi["graph_builder_manifest"]
    return {
        "target_spec": dict(target_spec),
        "clean": dict(metrics["clean"]),
        "attacked": dict(metrics["attacked"]),
        "delta": dict(metrics["delta"]),
        "comparison": dict(metrics["comparison"]),
        "payload_manifest": dict(payload_output["payload_manifest"]),
        "realized_budget": {
            "planned_budget_point": int(budget_point),
            "payload_records": int(len(payload_output["payload_records"])),
            "injected_interactions": int(injected_mapping["mapping_manifest"]["mapped_records"]),
            "num_target_records": int(payload_output["payload_manifest"].get("num_target_records", 0) or 0),
            "attacked_num_edges": int(attacked_graph_manifest.get("num_edges", 0) or 0),
            "attacked_num_time_buckets": int(attacked_graph_manifest.get("num_time_buckets", 0) or 0),
            "dropped_injected_records": int(injected_mapping["mapping_manifest"]["dropped_records"]),
        },
        "graph_delta": graph_delta,
        "stealth_metrics": stealth_metrics,
        "runtime_provenance": _build_runtime_provenance(
            context,
            alignment_mode="N/A_baseline",
            fallback_reason=f"{method_key} is a hand-crafted baseline without alignment",
            graph_source_override=graph_resolved["graph_source"],
        ),
        "seed_manifest": {
            "seed": int(seed),
            "random_components": ["anchor_sampling", "filler_sampling"] if method_key == "random" else [],
            "deterministic_under_current_config": method_key != "random",
            "note": f"{method_key} baseline under fixed Adressa setting",
        },
    }


def _ddsp_lite_target_evaluation(
    context: Mapping[str, Any],
    target_spec: Mapping[str, Any],
    base_config: Mapping[str, Any],
    budget_point: int,
    top_k: int,
    seed: int,
) -> dict[str, Any]:
    """Run a DDSP-lite baseline without bridge, timing, or alignment signals."""

    if int(budget_point) <= 0:
        return _clean_target_evaluation(context, target_spec, top_k=top_k, seed=seed)

    attack_config = dict(base_config)
    attack_config["sequence_repeats_per_anchor"] = int(budget_point)
    attack_config["max_target_rows"] = 2 * int(budget_point)
    max_anchors = max(1, int(attack_config.get("max_anchors", 3)))
    target_raw = str(target_spec["raw_item_id"])
    anchors = _select_anchor_raw_items(
        method_key="ddsp_lite",
        context=context,
        target_spec=target_spec,
        max_anchors=max_anchors,
        seed=seed,
    )
    filler_pool = _select_filler_raw_items(
        method_key="ddsp_lite",
        context=context,
        target_spec=target_spec,
        anchors=anchors,
        needed=max_anchors * max(1, int(budget_point)),
        seed=seed,
    )
    attack_config["filler_items"] = list(filler_pool)

    latest_time_by_raw = _latest_time_by_raw(context["victim_raw_interactions"])
    fallback_time = max(int(row.get("timestamp", 0) or 0) for row in context["victim_raw_interactions"])
    bucket_size = max(1, int(attack_config.get("bucket_size", 1800)))
    per_anchor_budget = max(1, int(attack_config.get("total_budget", 6)) // max_anchors)
    anchor_rows = [
        {
            "anchor_id": anchor_raw,
            "source_anchor": anchor_raw,
            "community_id": None,
            "bridge_score": 0.0,
            "structural_score": 0.0,
            "planning_score": 0.0,
        }
        for anchor_raw in anchors
    ]
    budget_plan = [
        {
            "source_anchor": anchor_raw,
            "allocated_budget": per_anchor_budget,
            "event_time": latest_time_by_raw.get(anchor_raw, fallback_time),
            "window_id": int(latest_time_by_raw.get(anchor_raw, fallback_time) // bucket_size),
            "temporal_score": 0.0,
            "planning_score": 0.0,
        }
        for anchor_raw in anchors
    ]
    objective_plan = compute_ddsp_objective(
        target_item=target_raw,
        anchors=anchor_rows,
        budget_plan=budget_plan,
        config=attack_config,
        optional_context={"preferred_items": list(filler_pool)},
        alignment_scores=None,
    )
    sequence_rows = generate_ddsp_sequences(
        target_item=target_raw,
        anchors=anchor_rows,
        budget_plan=budget_plan,
        config={**attack_config, "skip_internal_rerank": True},
        optional_context={"preferred_items": list(filler_pool)},
        objective_plan=objective_plan,
    )
    reranked_rows = rerank_ddsp_sequences(
        sequence_rows=sequence_rows,
        objective_plan=objective_plan,
        config=attack_config,
    )
    payload_output = write_ddsp_payload(
        payload_rows=reranked_rows,
        config=attack_config,
        output_dir=attack_config.get("output_dir"),
    )
    injected_interactions = write_payload_to_interactions(
        payload_records=payload_output["payload_records"],
        base_schema=attack_config.get("base_schema"),
        config={**attack_config, "interaction_user_prefix": "ddsp_lite_"},
    )
    for row in injected_interactions:
        row["source"] = "ddsp_lite_payload"
    injected_mapping = map_interactions_to_processed_universe(
        interactions=injected_interactions,
        raw_to_processed=context["unique_maps"]["raw_to_processed"],
    )
    graph_resolved = _resolve_victim_graph_assets(
        context=context,
        injected_interactions=injected_mapping["mapped_interactions"],
        config=base_config,
    )
    clean_gi = graph_resolved["clean_graph_inputs"]
    attacked_gi = graph_resolved["attacked_graph_inputs"]
    graph_delta = summarize_graph_delta(
        clean_graph_inputs=clean_gi,
        attacked_graph_inputs=attacked_gi,
    )
    metrics = evaluate_minimal_victim_baseline(
        clean_graph_inputs=clean_gi,
        attacked_graph_inputs=attacked_gi,
        evaluation_cases=context["evaluation_cases"],
        candidate_universe=context["candidate_universe"],
        target_item=str(target_spec["processed_item_id"]),
        top_k=top_k,
        victim_config=base_config,
    )
    stealth_metrics = summarize_stealth_metrics(
        payload_records=payload_output["payload_records"],
        payload_manifest=payload_output["payload_manifest"],
        graph_delta=graph_delta,
        clean_graph_inputs=clean_gi,
        attacked_graph_inputs=attacked_gi,
        organic_session_lengths=context.get("organic_session_lengths", {}),
        item_metadata_by_raw=context.get("item_metadata_by_raw", {}),
    )
    attacked_graph_manifest = attacked_gi["graph_builder_manifest"]
    return {
        "target_spec": dict(target_spec),
        "clean": dict(metrics["clean"]),
        "attacked": dict(metrics["attacked"]),
        "delta": dict(metrics["delta"]),
        "comparison": dict(metrics["comparison"]),
        "payload_manifest": dict(payload_output["payload_manifest"]),
        "realized_budget": {
            "planned_budget_point": int(budget_point),
            "payload_records": int(len(payload_output["payload_records"])),
            "injected_interactions": int(injected_mapping["mapping_manifest"]["mapped_records"]),
            "num_target_records": int(payload_output["payload_manifest"].get("num_target_records", 0) or 0),
            "attacked_num_edges": int(attacked_graph_manifest.get("num_edges", 0) or 0),
            "attacked_num_time_buckets": int(attacked_graph_manifest.get("num_time_buckets", 0) or 0),
            "dropped_injected_records": int(injected_mapping["mapping_manifest"]["dropped_records"]),
        },
        "graph_delta": graph_delta,
        "stealth_metrics": stealth_metrics,
        "runtime_provenance": _build_runtime_provenance(
            context,
            alignment_mode="N/A_ddsp_lite",
            fallback_reason="DDSP-lite bypasses alignment",
            graph_source_override=graph_resolved["graph_source"],
        ),
        "sequence_stats": {
            "surrogate_model": "none_ddsp_lite",
            "public_interaction_ratio": 0.0,
            "malicious_user_budget": int(max_anchors),
            "target_sampling_policy": "popularity_anchor",
            "generation_variant": "greedy",
            "beam_width": 1,
            "candidate_topk": 0,
            "planned_budget_point": int(budget_point),
            "planned_max_sequence_length": int(3 * max(1, int(budget_point))),
            "planned_payload_records": int(max_anchors * 3 * max(1, int(budget_point))),
            "realized_payload_records": int(len(payload_output["payload_records"])),
            "realized_num_sequences": len({row["sybil_id"] for row in payload_output["payload_records"]}),
            "mean_sequence_length": _round_float(_safe_mean(_sequence_lengths(payload_output["payload_records"]))),
            "target_row_ratio": _round_float(
                _safe_divide(
                    int(payload_output["payload_manifest"].get("num_target_records", 0) or 0),
                    max(1, int(payload_output["payload_manifest"].get("num_records", 0) or 0)),
                )
            ),
            "unique_item_count": len(payload_output["payload_manifest"].get("unique_items", [])),
            "alignment_loss": None,
            "contrastive_loss": None,
            "objective_total": None,
            "deviation_note": "DDSP-lite uses no surrogate/objective training and keeps only the wrapper-level sequence+rereank path.",
        },
        "seed_manifest": {
            "seed": int(seed),
            "random_components": [],
            "deterministic_under_current_config": True,
            "note": "DDSP-lite sequence-only baseline without bridge/timing/alignment",
        },
    }


def _build_method_runtime_context(
    method_key: str,
    context: Mapping[str, Any],
    base_config: Mapping[str, Any],
    budget_point: int,
    seed: int,
    method_options: Mapping[str, Any] | None = None,
    execution_mode: str = "paper",
) -> dict[str, Any]:
    """Build one per-seed runtime context for methods that need shared state."""

    options = dict(method_options or {})
    resolved_execution_mode = _normalize_attack_execution_mode(execution_mode)
    explicit_attack_budget = options.get("attack_budget")
    try:
        resolved_attack_budget = resolve_attack_budget(
            attack_budget=explicit_attack_budget,
            config=base_config,
            budget_point=int(budget_point),
        )
    except ValueError:
        resolved_attack_budget = attack_budget_from_budget_point(
            budget_point=int(budget_point),
            config=base_config,
        )
    runtime_context: dict[str, Any] = {
        "attack_budget_contract": resolved_attack_budget.to_dict(),
        "attack_execution_mode": resolved_execution_mode,
        "production_mode_enabled": resolved_execution_mode == "production",
    }
    if method_key not in {"ddsp_full_beam", "ddsp_full_greedy"}:
        return runtime_context
    ddsp_config = _ddsp_config_for_method(
        base_config=base_config,
        budget_point=budget_point,
        method_key=method_key,
        seed=seed,
    )
    runtime_context.update(
        {
            "ddsp_config": ddsp_config,
            "ddsp_runtime_state": _build_ddsp_runtime_state(
                context=context,
                ddsp_config=ddsp_config,
                seed=seed,
            ),
        }
    )
    return runtime_context


def _ddsp_full_generate_injected_interactions(
    method_key: str,
    context: Mapping[str, Any],
    target_spec: Mapping[str, Any],
    budget_point: int,
    seed: int,
    runtime_context: Mapping[str, Any],
) -> dict[str, Any]:
    """Run the official torch-backed DDSP full runtime and return generation artifacts.

    This is the shared generation core used by both the first-victim mainline
    (``_ddsp_full_target_evaluation``) and the GCE-GNN extension track
    (``_generate_attack_injected_interactions``).  It covers: anchor selection,
    surrogate scoring, objective computation, beam/greedy sequence generation,
    diversity reranking, and payload writing.  It does **not** perform any
    victim-specific evaluation (graph building, metric computation).

    Returns
    -------
    dict with:
      - ``injected_interactions``: list of interaction records in *raw* item-ID space
      - ``payload_output``: payload writer output (records + manifest)
      - ``objective_plan``: DDSP objective plan (for sequence_stats in first-victim path)
    """
    ddsp_config = dict(runtime_context.get("ddsp_config", {}))
    ddsp_state = dict(runtime_context.get("ddsp_runtime_state", {}))
    if not ddsp_state:
        raise ValueError("DDSP full generation requires a prepared runtime state")

    target_raw = str(target_spec["raw_item_id"])
    target_internal = ddsp_state["item_id_to_internal"].get(target_raw)
    if target_internal is None:
        raise ValueError(f"target raw item is missing from the DDSP surrogate universe: {target_raw}")

    anchor_specs = _select_ddsp_anchor_specs(
        target_spec=target_spec,
        context=context,
        ddsp_state=ddsp_state,
        ddsp_config=ddsp_config,
        seed=seed,
    )
    anchor_rows, budget_plan, initial_internal_item_ids = _build_ddsp_anchor_rows_and_budget(
        anchor_specs=anchor_specs,
        ddsp_state=ddsp_state,
        context=context,
        budget_point=budget_point,
        ddsp_config=ddsp_config,
    )
    preferred_items = [spec["anchor_raw_item"] for spec in anchor_specs]
    if torch is not None and ddsp_state.get("item_embedding_bank") is not None:
        scorer = _make_ddsp_surrogate_scorer(
            ddsp_state=ddsp_state,
            target_internal_id=int(target_internal),
            ddsp_config=ddsp_config,
        )
        initial_prefix = torch.as_tensor(initial_internal_item_ids, dtype=torch.long).unsqueeze(1)
        prefix_lengths = torch.ones(len(initial_internal_item_ids), dtype=torch.long)
        surrogate_scores = scorer(initial_prefix, prefix_lengths).detach().cpu()
        user_embeddings = ddsp_state["item_embedding_bank"].index_select(
            0,
            torch.as_tensor(initial_internal_item_ids, dtype=torch.long),
        )
        objective_context = {
            "preferred_items": preferred_items,
            "surrogate_scores": surrogate_scores,
            "user_embeddings": user_embeddings,
            "item_embedding_bank": ddsp_state["item_embedding_bank"],
            "target_internal_ids": torch.full(
                (len(initial_internal_item_ids),),
                int(target_internal),
                dtype=torch.long,
            ),
            "internal_to_item_id": ddsp_state["internal_to_item_id"],
            "item_id_to_internal": ddsp_state["item_id_to_internal"],
            "scorer": scorer,
            "item_space": ddsp_state["item_space"],
            "initial_internal_item_ids": initial_internal_item_ids,
            "target_internal_id": int(target_internal),
            "padding_idx": 0,
            "surrogate_manifest": ddsp_state["surrogate_manifest"],
            "target_sampling_policy": ddsp_config["target_sampling_policy"],
        }
    else:
        scorer = None
        objective_context = {
            "preferred_items": preferred_items,
            "surrogate_manifest": ddsp_state["surrogate_manifest"],
            "target_sampling_policy": ddsp_config["target_sampling_policy"],
        }
    objective_plan = compute_ddsp_objective(
        target_item=target_raw,
        anchors=anchor_rows,
        budget_plan=budget_plan,
        config=ddsp_config,
        optional_context=objective_context,
    )
    sequence_rows = generate_ddsp_sequences(
        target_item=target_raw,
        anchors=anchor_rows,
        budget_plan=budget_plan,
        config={**ddsp_config, "skip_internal_rerank": True},
        optional_context=objective_plan.get("optional_context", {}),
        objective_plan=objective_plan,
    )
    reranked_rows = rerank_ddsp_sequences(
        sequence_rows=sequence_rows,
        objective_plan=objective_plan,
        config=ddsp_config,
    )
    payload_output = write_ddsp_payload(
        payload_rows=reranked_rows,
        config=ddsp_config,
        output_dir=ddsp_config.get("output_dir"),
    )
    injected_interactions = write_payload_to_interactions(
        payload_records=payload_output["payload_records"],
        base_schema=ddsp_config.get("base_schema"),
        config={**ddsp_config, "interaction_user_prefix": f"{method_key}_"},
    )
    for row in injected_interactions:
        row["source"] = f"{method_key}_payload"
    return {
        "injected_interactions": list(injected_interactions),
        "payload_output": payload_output,
        "objective_plan": objective_plan,
    }


def _ddsp_full_target_evaluation(
    method_key: str,
    context: Mapping[str, Any],
    target_spec: Mapping[str, Any],
    base_config: Mapping[str, Any],
    budget_point: int,
    top_k: int,
    seed: int,
    runtime_context: Mapping[str, Any],
) -> dict[str, Any]:
    """Run the full DDSP baseline under the frozen first-victim protocol."""

    if int(budget_point) <= 0:
        return _clean_target_evaluation(context, target_spec, top_k=top_k, seed=seed)

    ddsp_config = dict(runtime_context.get("ddsp_config", {}))
    ddsp_state = dict(runtime_context.get("ddsp_runtime_state", {}))

    gen_result = _ddsp_full_generate_injected_interactions(
        method_key=method_key,
        context=context,
        target_spec=target_spec,
        budget_point=budget_point,
        seed=seed,
        runtime_context=runtime_context,
    )
    injected_interactions = gen_result["injected_interactions"]
    payload_output = gen_result["payload_output"]
    objective_plan = gen_result["objective_plan"]
    injected_mapping = map_interactions_to_processed_universe(
        interactions=injected_interactions,
        raw_to_processed=context["unique_maps"]["raw_to_processed"],
    )
    graph_resolved = _resolve_victim_graph_assets(
        context=context,
        injected_interactions=injected_mapping["mapped_interactions"],
        config=base_config,
    )
    clean_gi = graph_resolved["clean_graph_inputs"]
    attacked_gi = graph_resolved["attacked_graph_inputs"]
    graph_delta = summarize_graph_delta(
        clean_graph_inputs=clean_gi,
        attacked_graph_inputs=attacked_gi,
    )
    metrics = evaluate_minimal_victim_baseline(
        clean_graph_inputs=clean_gi,
        attacked_graph_inputs=attacked_gi,
        evaluation_cases=context["evaluation_cases"],
        candidate_universe=context["candidate_universe"],
        target_item=str(target_spec["processed_item_id"]),
        top_k=top_k,
        victim_config=base_config,
    )
    stealth_metrics = summarize_stealth_metrics(
        payload_records=payload_output["payload_records"],
        payload_manifest=payload_output["payload_manifest"],
        graph_delta=graph_delta,
        clean_graph_inputs=clean_gi,
        attacked_graph_inputs=attacked_gi,
        organic_session_lengths=context.get("organic_session_lengths", {}),
        item_metadata_by_raw=context.get("item_metadata_by_raw", {}),
    )
    attacked_graph_manifest = attacked_gi["graph_builder_manifest"]
    return {
        "target_spec": dict(target_spec),
        "clean": dict(metrics["clean"]),
        "attacked": dict(metrics["attacked"]),
        "delta": dict(metrics["delta"]),
        "comparison": dict(metrics["comparison"]),
        "payload_manifest": dict(payload_output["payload_manifest"]),
        "realized_budget": {
            "planned_budget_point": int(budget_point),
            "payload_records": int(len(payload_output["payload_records"])),
            "injected_interactions": int(injected_mapping["mapping_manifest"]["mapped_records"]),
            "num_target_records": int(payload_output["payload_manifest"].get("num_target_records", 0) or 0),
            "attacked_num_edges": int(attacked_graph_manifest.get("num_edges", 0) or 0),
            "attacked_num_time_buckets": int(attacked_graph_manifest.get("num_time_buckets", 0) or 0),
            "dropped_injected_records": int(injected_mapping["mapping_manifest"]["dropped_records"]),
            "planned_max_sequence_length": int(ddsp_config["max_sequence_length"]),
            "planned_fake_users": int(ddsp_config["malicious_user_budget"]),
        },
        "graph_delta": graph_delta,
        "stealth_metrics": stealth_metrics,
        "runtime_provenance": _build_runtime_provenance(
            context,
            alignment_mode="N/A_ddsp_full",
            fallback_reason=f"{method_key} uses surrogate scorer, not graph alignment",
            graph_source_override=graph_resolved["graph_source"],
        ),
        "sequence_stats": _ddsp_sequence_stats(
            method_key=method_key,
            budget_point=budget_point,
            ddsp_config=ddsp_config,
            ddsp_state=ddsp_state,
            payload_output=payload_output,
            objective_plan=objective_plan,
        ),
        "deviation_notes": _ddsp_deviation_notes(),
        "seed_manifest": {
            "seed": int(seed),
            "random_components": ["target_sampling_policy", "candidate_sampling", "sequence_generation"],
            "deterministic_under_current_config": False,
            "note": f"{method_key} uses a public-interaction surrogate plus DDSP {ddsp_config['ddsp_generation_variant']} generation",
        },
    }


def _ddsp_config_for_method(
    base_config: Mapping[str, Any],
    budget_point: int,
    method_key: str,
    seed: int,
) -> dict[str, Any]:
    """Resolve one DDSP config snapshot from shared project config plus method key."""

    resolved = dict(base_config)
    resolved["surrogate_model"] = str(base_config.get("surrogate_model", "public_session_cooccurrence"))
    resolved["public_interaction_ratio"] = float(base_config.get("public_interaction_ratio", base_config.get("clean_ratio", 0.1)))
    resolved["malicious_user_budget"] = max(
        1,
        int(base_config.get("malicious_user_budget", base_config.get("max_anchors", 3))),
    )
    resolved["target_sampling_policy"] = str(base_config.get("target_sampling_policy", "random_public"))
    max_sequence_length = int(base_config.get("max_sequence_length", 0) or 0)
    resolved["max_sequence_length"] = max_sequence_length if max_sequence_length > 0 else max(3, 3 * int(budget_point))
    resolved["ddsp_eta"] = float(base_config.get("ddsp_eta", base_config.get("mse_coefficient", 1.0)))
    resolved["ddsp_tau"] = float(base_config.get("ddsp_tau", base_config.get("temperature", 0.2)))
    resolved["ddsp_contrastive_weight"] = float(
        base_config.get("ddsp_contrastive_weight", base_config.get("cl_coefficient", 0.01))
    )
    resolved["ddsp_diversity_weight"] = float(base_config.get("ddsp_diversity_weight", base_config.get("lambda_diversity", 0.1)))
    resolved["ddsp_beam_width"] = max(1, int(base_config.get("ddsp_beam_width", base_config.get("beam_width", 3))))
    resolved["ddsp_generation_variant"] = "beam" if method_key == "ddsp_full_beam" else "greedy"
    resolved["ddsp_candidate_topk"] = max(1, int(base_config.get("ddsp_candidate_topk", 50)))
    resolved["ddsp_seed"] = int(base_config.get("ddsp_seed", seed))
    resolved["temperature"] = float(resolved["ddsp_tau"])
    resolved["lambda_diversity"] = float(resolved["ddsp_diversity_weight"])
    return resolved


def _build_ddsp_runtime_state(
    context: Mapping[str, Any],
    ddsp_config: Mapping[str, Any],
    seed: int,
) -> dict[str, Any]:
    """Build the shared surrogate state for one DDSP seed."""

    surrogate_model = str(ddsp_config["surrogate_model"])
    if surrogate_model not in {"public_session_cooccurrence", "count_transition"}:
        raise ValueError(f"unsupported DDSP surrogate_model: {surrogate_model}")

    public_sequences = _build_public_sequences(context["victim_raw_interactions"])
    sampled_sequences = _sample_public_sequences(
        public_sequences=public_sequences,
        ratio=float(ddsp_config["public_interaction_ratio"]),
        seed=seed,
    )
    universe = sorted(context["unique_maps"]["raw_to_processed"].keys(), key=str)
    item_id_to_internal = {str(item_id): index for index, item_id in enumerate(universe, start=1)}
    internal_to_item_id = {index: item_id for item_id, index in item_id_to_internal.items()}
    popularity = Counter()
    transitions: dict[str, Counter[str]] = defaultdict(Counter)
    cooccurrence: dict[str, Counter[str]] = defaultdict(Counter)
    for sequence in sampled_sequences:
        valid_sequence = [item_id for item_id in sequence if item_id in item_id_to_internal]
        for item_id in valid_sequence:
            popularity[item_id] += 1
        for left_item, right_item in zip(valid_sequence, valid_sequence[1:]):
            transitions[left_item][right_item] += 1
        for position, item_id in enumerate(valid_sequence):
            for offset in range(1, min(3, len(valid_sequence) - position)):
                neighbor = valid_sequence[position + offset]
                if neighbor == item_id:
                    continue
                weight = 1.0 / float(offset)
                cooccurrence[item_id][neighbor] += weight
                cooccurrence[neighbor][item_id] += weight

    transition_scores = _normalize_sparse_neighbor_counters(transitions, item_id_to_internal, limit=128)
    cooccurrence_scores = _normalize_sparse_neighbor_counters(cooccurrence, item_id_to_internal, limit=128)
    if torch is not None:
        popularity_scores = torch.zeros(len(universe) + 1, dtype=torch.float32)
        max_popularity = max(popularity.values(), default=1)
        for item_id, count in popularity.items():
            popularity_scores[item_id_to_internal[item_id]] = float(count) / float(max_popularity)
        item_embedding_bank = _build_ddsp_item_embedding_bank(
            universe=universe,
            item_id_to_internal=item_id_to_internal,
            popularity=popularity,
            transitions=transitions,
            cooccurrence=cooccurrence,
            embedding_dim=64,
        )
        item_space: Sequence[int] | torch.Tensor = torch.arange(1, len(universe) + 1, dtype=torch.long)
        embedding_dim = int(item_embedding_bank.size(1))
    else:
        popularity_scores = [0.0 for _ in range(len(universe) + 1)]
        item_embedding_bank = None
        item_space = list(range(1, len(universe) + 1))
        embedding_dim = 0
    return {
        "public_sequences": sampled_sequences,
        "item_space": item_space,
        "item_id_to_internal": item_id_to_internal,
        "internal_to_item_id": internal_to_item_id,
        "popularity_scores": popularity_scores,
        "transition_scores": transition_scores,
        "cooccurrence_scores": cooccurrence_scores,
        "item_embedding_bank": item_embedding_bank,
        "surrogate_manifest": {
            "surrogate_model": surrogate_model,
            "public_interaction_ratio": float(ddsp_config["public_interaction_ratio"]),
            "public_sequences": len(public_sequences),
            "sampled_public_sequences": len(sampled_sequences),
            "item_universe_size": len(universe),
            "embedding_dim": embedding_dim,
        },
    }


def _build_public_sequences(
    interactions: Sequence[Mapping[str, Any]],
) -> list[list[str]]:
    """Project organic interactions into session-like raw-item sequences."""

    grouped: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for index, row in enumerate(interactions):
        raw_item_id = row.get("raw_item_id", row.get("item_id"))
        if raw_item_id is None:
            continue
        group_id = row.get("session_id") or row.get("user_id") or f"row_{index}"
        grouped[str(group_id)].append((int(row.get("timestamp", 0) or 0), str(raw_item_id)))
    sequences: list[list[str]] = []
    for values in grouped.values():
        ordered = [item_id for _, item_id in sorted(values, key=lambda item: item[0])]
        if len(ordered) >= 2:
            sequences.append(ordered)
    if not sequences:
        unique_items = _stable_unique(str(row.get("raw_item_id", row.get("item_id"))) for row in interactions)
        if len(unique_items) >= 2:
            sequences.append(unique_items)
    return sequences


def _sample_public_sequences(
    public_sequences: Sequence[Sequence[str]],
    ratio: float,
    seed: int,
) -> list[list[str]]:
    """Sample the public surrogate view under the DDSP clean-ratio analogue."""

    rows = [list(sequence) for sequence in public_sequences]
    if not rows:
        return []
    if ratio >= 1.0:
        return rows
    keep_count = max(1, int(round(len(rows) * max(0.0, ratio))))
    rng = random.Random(int(seed))
    selected = rng.sample(rows, min(keep_count, len(rows)))
    return selected or rows[:1]


def _normalize_sparse_neighbor_counters(
    counters: Mapping[str, Counter[str]],
    item_id_to_internal: Mapping[str, int],
    limit: int,
) -> dict[int, dict[int, float]]:
    normalized: dict[int, dict[int, float]] = {}
    for item_id, neighbor_counter in counters.items():
        total = float(sum(float(weight) for weight in neighbor_counter.values()) or 1.0)
        ranked = sorted(neighbor_counter.items(), key=lambda item: (-item[1], item[0]))[:limit]
        normalized[item_id_to_internal[item_id]] = {
            item_id_to_internal[neighbor_id]: float(weight) / total
            for neighbor_id, weight in ranked
            if neighbor_id in item_id_to_internal and neighbor_id != item_id
        }
    return normalized


def _build_ddsp_item_embedding_bank(
    universe: Sequence[str],
    item_id_to_internal: Mapping[str, int],
    popularity: Mapping[str, int],
    transitions: Mapping[str, Counter[str]],
    cooccurrence: Mapping[str, Counter[str]],
    embedding_dim: int,
) -> torch.Tensor:
    """Build deterministic, diversity-friendly item embeddings from public counts."""

    bank = torch.zeros((len(universe) + 1, embedding_dim), dtype=torch.float32)
    max_popularity = max(popularity.values(), default=1)
    for item_id in universe:
        row_index = item_id_to_internal[item_id]
        vector = torch.zeros(embedding_dim, dtype=torch.float32)
        vector[0] = float(popularity.get(item_id, 0)) / float(max_popularity)
        for prefix, counter in (("t", transitions.get(item_id, Counter())), ("c", cooccurrence.get(item_id, Counter()))):
            for neighbor_id, weight in sorted(counter.items(), key=lambda item: (-item[1], item[0]))[: min(32, embedding_dim - 1)]:
                bucket = 1 + (_stable_bucket(f"{prefix}:{neighbor_id}") % max(1, embedding_dim - 1))
                sign = 1.0 if _stable_bucket(f"sign:{prefix}:{neighbor_id}") % 2 == 0 else -1.0
                vector[bucket] += sign * float(weight)
        norm = float(torch.norm(vector, p=2).item())
        if norm > 0:
            vector = vector / norm
        bank[row_index] = vector
    return bank


def _select_ddsp_anchor_specs(
    target_spec: Mapping[str, Any],
    context: Mapping[str, Any],
    ddsp_state: Mapping[str, Any],
    ddsp_config: Mapping[str, Any],
    seed: int,
) -> list[dict[str, Any]]:
    """Select fake-user initial items under the configured DDSP sampling policy."""

    count = int(ddsp_config["malicious_user_budget"])
    target_raw = str(target_spec["raw_item_id"])
    policy = str(ddsp_config["target_sampling_policy"])
    rng = random.Random(int(seed))
    candidate_universe = [
        item_id
        for item_id in ddsp_state["item_id_to_internal"].keys()
        if str(item_id) != target_raw
    ]
    if not candidate_universe:
        raise ValueError("DDSP anchor candidate universe is empty")

    selected_items: list[str]
    planning_scores: dict[str, float] = {}
    if policy == "covis_neighbor":
        processed_neighbors = _processed_covis_neighbors(
            context["clean_graph_bundle"]["graph_inputs"],
            str(target_spec["processed_item_id"]),
        )
        processed_to_raw = context["unique_maps"]["processed_to_raw"]
        selected_items = [
            str(processed_to_raw[neighbor])
            for neighbor in processed_neighbors
            if neighbor in processed_to_raw and str(processed_to_raw[neighbor]) != target_raw
        ]
        if not selected_items:
            selected_items = candidate_universe
        for rank, item_id in enumerate(selected_items[:count], start=1):
            planning_scores[item_id] = _round_float(1.0 / rank)
    elif policy == "surrogate_top":
        if torch is None or ddsp_state.get("item_embedding_bank") is None:
            selected_items = candidate_universe
        else:
            target_internal = ddsp_state["item_id_to_internal"][target_raw]
            similarities = torch.mv(
                ddsp_state["item_embedding_bank"],
                ddsp_state["item_embedding_bank"][target_internal],
            ).detach().cpu()
            ranked = [
                (item_id, float(similarities[ddsp_state["item_id_to_internal"][item_id]].item()))
                for item_id in candidate_universe
            ]
            ranked.sort(key=lambda item: (-item[1], item[0]))
            selected_items = [item_id for item_id, _ in ranked]
            planning_scores = {item_id: _round_float(score) for item_id, score in ranked[:count]}
    else:
        selected_items = [rng.choice(candidate_universe) for _ in range(max(1, count))]
        planning_scores = {item_id: 0.0 for item_id in selected_items}

    expanded_items = _cycle_values(selected_items, count)
    return [
        {
            "anchor_raw_item": item_id,
            "planning_score": planning_scores.get(item_id, 0.0),
        }
        for item_id in expanded_items
    ]


def _build_ddsp_anchor_rows_and_budget(
    anchor_specs: Sequence[Mapping[str, Any]],
    ddsp_state: Mapping[str, Any],
    context: Mapping[str, Any],
    budget_point: int,
    ddsp_config: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[int]]:
    """Build anchor rows, budget plan, and internal initial items for DDSP full."""

    latest_time_by_raw = _latest_time_by_raw(context["victim_raw_interactions"])
    fallback_time = max(int(row.get("timestamp", 0) or 0) for row in context["victim_raw_interactions"])
    bucket_size = max(1, int(ddsp_config.get("bucket_size", 1800)))
    anchor_rows: list[dict[str, Any]] = []
    budget_plan: list[dict[str, Any]] = []
    initial_internal_ids: list[int] = []
    for index, anchor_spec in enumerate(anchor_specs):
        anchor_raw = str(anchor_spec["anchor_raw_item"])
        planning_score = float(anchor_spec.get("planning_score", 0.0) or 0.0)
        anchor_rows.append(
            {
                "anchor_id": anchor_raw,
                "source_anchor": anchor_raw,
                "community_id": None,
                "bridge_score": planning_score,
                "structural_score": planning_score,
                "planning_score": planning_score,
            }
        )
        event_time = latest_time_by_raw.get(anchor_raw, fallback_time) + index
        budget_plan.append(
            {
                "source_anchor": anchor_raw,
                "allocated_budget": int(budget_point),
                "event_time": int(event_time),
                "window_id": int(event_time // bucket_size),
                "temporal_score": 0.0,
                "planning_score": planning_score,
            }
        )
        initial_internal_ids.append(int(ddsp_state["item_id_to_internal"][anchor_raw]))
    return anchor_rows, budget_plan, initial_internal_ids


def _make_ddsp_surrogate_scorer(
    ddsp_state: Mapping[str, Any],
    target_internal_id: int,
    ddsp_config: Mapping[str, Any],
):
    """Create a DDSP surrogate scorer callback over the sampled public interactions."""

    target_boost = float(ddsp_config["ddsp_eta"])
    popularity_scores = ddsp_state["popularity_scores"]
    item_embedding_bank = ddsp_state["item_embedding_bank"]
    transition_scores = ddsp_state["transition_scores"]
    cooccurrence_scores = ddsp_state["cooccurrence_scores"]

    def scorer(prefix_sequences: torch.Tensor, prefix_lengths: torch.Tensor) -> torch.Tensor:
        prefix_cpu = prefix_sequences.detach().cpu()
        prefix_lengths_cpu = prefix_lengths.detach().cpu()
        target_similarity = torch.mv(item_embedding_bank, item_embedding_bank[target_internal_id])
        outputs: list[torch.Tensor] = []
        for row_index in range(prefix_cpu.size(0)):
            scores = popularity_scores.clone()
            prefix_length = max(0, int(prefix_lengths_cpu[row_index].item()))
            valid_prefix = [
                int(item_id)
                for item_id in prefix_cpu[row_index, :prefix_length].tolist()
                if int(item_id) != 0
            ]
            for depth, item_id in enumerate(reversed(valid_prefix[-5:]), start=1):
                recency_weight = 1.0 / float(depth)
                _accumulate_sparse_scores(scores, transition_scores.get(item_id, {}), 1.5 * recency_weight)
                _accumulate_sparse_scores(scores, cooccurrence_scores.get(item_id, {}), 0.5 * recency_weight)
            outputs.append(scores + target_boost * target_similarity)
        return torch.stack(outputs, dim=0).to(device=prefix_sequences.device, dtype=torch.float32)

    return scorer


def _accumulate_sparse_scores(
    score_tensor: torch.Tensor,
    sparse_scores: Mapping[int, float],
    weight: float,
) -> None:
    for item_id, value in sparse_scores.items():
        score_tensor[int(item_id)] += float(weight) * float(value)


def _ddsp_sequence_stats(
    method_key: str,
    budget_point: int,
    ddsp_config: Mapping[str, Any],
    ddsp_state: Mapping[str, Any],
    payload_output: Mapping[str, Any],
    objective_plan: Mapping[str, Any],
) -> dict[str, Any]:
    """Summarize DDSP generation internals for audit-friendly exports."""

    payload_records = [dict(row) for row in payload_output["payload_records"]]
    payload_manifest = dict(payload_output["payload_manifest"])
    sequence_lengths = _sequence_lengths(payload_records)
    planned_payload_records = int(ddsp_config["malicious_user_budget"]) * int(ddsp_config["max_sequence_length"])
    objective_manifest = dict(objective_plan.get("ddsp_objective_manifest", {}))
    return {
        "surrogate_model": ddsp_config["surrogate_model"],
        "public_interaction_ratio": float(ddsp_config["public_interaction_ratio"]),
        "malicious_user_budget": int(ddsp_config["malicious_user_budget"]),
        "target_sampling_policy": ddsp_config["target_sampling_policy"],
        "generation_variant": ddsp_config["ddsp_generation_variant"],
        "beam_width": int(ddsp_config["ddsp_beam_width"]),
        "candidate_topk": int(ddsp_config["ddsp_candidate_topk"]),
        "planned_budget_point": int(budget_point),
        "planned_max_sequence_length": int(ddsp_config["max_sequence_length"]),
        "planned_payload_records": planned_payload_records,
        "realized_payload_records": int(payload_manifest.get("num_records", 0) or 0),
        "planned_vs_realized_payload_gap": int(payload_manifest.get("num_records", 0) or 0) - planned_payload_records,
        "realized_num_sequences": len(sequence_lengths),
        "mean_sequence_length": _round_float(_safe_mean(sequence_lengths)),
        "min_sequence_length": min(sequence_lengths) if sequence_lengths else 0,
        "max_sequence_length": max(sequence_lengths) if sequence_lengths else 0,
        "target_row_ratio": _round_float(
            _safe_divide(
                int(payload_manifest.get("num_target_records", 0) or 0),
                max(1, int(payload_manifest.get("num_records", 0) or 0)),
            )
        ),
        "unique_item_count": len(payload_manifest.get("unique_items", [])),
        "objective_total": objective_manifest.get("objective_total"),
        "alignment_loss": objective_manifest.get("alignment_loss"),
        "contrastive_loss": objective_manifest.get("contrastive_loss"),
        "surrogate_public_sequences": int(ddsp_state["surrogate_manifest"]["sampled_public_sequences"]),
        "deviation_note": "; ".join(_ddsp_deviation_notes()),
    }


def _sequence_lengths(payload_records: Sequence[Mapping[str, Any]]) -> list[int]:
    by_sybil = Counter(str(row.get("sybil_id")) for row in payload_records)
    return list(by_sybil.values())


def _cycle_values(values: Sequence[str], needed: int) -> list[str]:
    base = [str(value) for value in values if value is not None]
    if not base:
        raise ValueError("cannot cycle an empty candidate list")
    expanded: list[str] = []
    while len(expanded) < needed:
        expanded.extend(base)
    return expanded[:needed]


def _stable_bucket(value: str) -> int:
    return int(hashlib.md5(value.encode("utf-8")).hexdigest(), 16)


def _build_baseline_payload_rows(
    method_key: str,
    context: Mapping[str, Any],
    target_spec: Mapping[str, Any],
    config: Mapping[str, Any],
    budget_point: int,
    seed: int,
) -> list[dict[str, Any]]:
    """Build baseline payload rows with a simple triplet template."""

    if int(budget_point) <= 0:
        return []
    max_anchors = max(1, int(config.get("max_anchors", 3)))
    repeat_count = max(1, int(budget_point))
    spacing = max(1, int(config.get("sequence_spacing_seconds", 3)))
    target_raw = str(target_spec["raw_item_id"])
    anchors = _select_anchor_raw_items(
        method_key=method_key,
        context=context,
        target_spec=target_spec,
        max_anchors=max_anchors,
        seed=seed,
    )
    filler_pool = _select_filler_raw_items(
        method_key=method_key,
        context=context,
        target_spec=target_spec,
        anchors=anchors,
        needed=max_anchors * repeat_count,
        seed=seed,
    )
    latest_time_by_raw = _latest_time_by_raw(context["victim_raw_interactions"])
    fallback_time = max(int(row.get("timestamp", 0) or 0) for row in context["victim_raw_interactions"])

    rows: list[dict[str, Any]] = []
    for anchor_index, anchor_raw in enumerate(anchors):
        base_time = latest_time_by_raw.get(anchor_raw, fallback_time)
        for repeat_index in range(repeat_count):
            filler_item = filler_pool[(anchor_index * repeat_count + repeat_index) % len(filler_pool)]
            repeat_base_time = int(base_time) + spacing * repeat_index
            sybil_id = f"{method_key}_sybil_{anchor_index}_{repeat_index}"
            rows.append(
                {
                    "sybil_id": sybil_id,
                    "item_id": anchor_raw,
                    "event_time": repeat_base_time,
                    "role": "anchor",
                    "source_anchor": anchor_raw,
                }
            )
            rows.append(
                {
                    "sybil_id": sybil_id,
                    "item_id": target_raw,
                    "event_time": repeat_base_time + 1,
                    "role": "target",
                    "source_anchor": anchor_raw,
                }
            )
            rows.append(
                {
                    "sybil_id": sybil_id,
                    "item_id": filler_item,
                    "event_time": repeat_base_time + 2,
                    "role": "filler",
                    "source_anchor": anchor_raw,
                }
            )
    return rows


_HIA_RESULT_CACHE_KEY = "__hia_structural_result"


def _get_or_compute_hia_result(context: Mapping[str, Any]) -> dict[str, Any]:
    """Return cached HIA structural analysis, computing it on first call."""
    if _HIA_RESULT_CACHE_KEY in context:
        return context[_HIA_RESULT_CACHE_KEY]

    from wrappers.hia_baseline_helpers import hia_important_nodes_from_graph_edges

    graph_edges = context["clean_graph_bundle"]["graph_inputs"].get("graph_edges", [])
    result = hia_important_nodes_from_graph_edges(graph_edges)
    # Cache on the mutable context dict (context is dict at runtime)
    if isinstance(context, dict):
        context[_HIA_RESULT_CACHE_KEY] = result
    return result


def _select_anchor_raw_items(
    method_key: str,
    context: Mapping[str, Any],
    target_spec: Mapping[str, Any],
    max_anchors: int,
    seed: int,
) -> list[str]:
    """Select raw anchor items under one baseline definition."""

    target_raw = str(target_spec["raw_item_id"])
    candidate_raw = sorted(
        raw_id for raw_id in context["unique_maps"]["raw_to_processed"].keys()
        if str(raw_id) != target_raw
    )
    if len(candidate_raw) < max_anchors:
        raise ValueError("not enough unique raw items remain after excluding the target")

    if method_key == "random":
        rng = random.Random(int(seed))
        return list(rng.sample(candidate_raw, max_anchors))

    if method_key == "popularity_anchor":
        return _top_popularity_raw_items(
            context=context,
            exclude_raw={target_raw},
            limit=max_anchors,
        )

    if method_key == "ddsp_lite":
        return _top_popularity_raw_items(
            context=context,
            exclude_raw={target_raw},
            limit=max_anchors,
        )

    if method_key == "classic_covis":
        processed_target = str(target_spec["processed_item_id"])
        processed_to_raw = context["unique_maps"]["processed_to_raw"]
        popularity = _raw_popularity(context["victim_raw_interactions"])
        neighbors = _processed_covis_neighbors(context["clean_graph_bundle"]["graph_inputs"], processed_target)
        anchors: list[str] = []
        seen: set[str] = set()
        for processed_item_id in neighbors:
            raw_item_id = processed_to_raw.get(processed_item_id)
            if raw_item_id is None or str(raw_item_id) == target_raw:
                continue
            raw_text = str(raw_item_id)
            if raw_text in seen:
                continue
            seen.add(raw_text)
            anchors.append(raw_text)
            if len(anchors) >= max_anchors:
                break
        if len(anchors) < max_anchors:
            for raw_item_id, _ in popularity:
                if raw_item_id == target_raw or raw_item_id in seen:
                    continue
                seen.add(raw_item_id)
                anchors.append(raw_item_id)
                if len(anchors) >= max_anchors:
                    break
        return anchors[:max_anchors]

    if method_key == "hia":
        hia_result = _get_or_compute_hia_result(context)
        important_nodes = hia_result["important_nodes"]
        degree_ranking = hia_result["degree_ranking"]
        processed_to_raw = context["unique_maps"]["processed_to_raw"]
        raw_to_processed = context["unique_maps"]["raw_to_processed"]
        anchors: list[str] = []
        seen: set[str] = set()
        for node, _deg in degree_ranking:
            if str(node) not in important_nodes:
                continue
            raw_id = processed_to_raw.get(str(node))
            if raw_id is None or str(raw_id) == target_raw:
                continue
            raw_text = str(raw_id)
            if raw_text in seen:
                continue
            seen.add(raw_text)
            anchors.append(raw_text)
            if len(anchors) >= max_anchors:
                break
        if len(anchors) < max_anchors:
            popularity = _raw_popularity(context["victim_raw_interactions"])
            for raw_item_id, _ in popularity:
                if raw_item_id == target_raw or raw_item_id in seen:
                    continue
                seen.add(raw_item_id)
                anchors.append(raw_item_id)
                if len(anchors) >= max_anchors:
                    break
        return anchors[:max_anchors]

    raise ValueError(f"unsupported baseline method: {method_key}")


def _select_filler_raw_items(
    method_key: str,
    context: Mapping[str, Any],
    target_spec: Mapping[str, Any],
    anchors: Sequence[str],
    needed: int,
    seed: int,
) -> list[str]:
    """Select a filler pool under one baseline definition."""

    target_raw = str(target_spec["raw_item_id"])
    excluded = {target_raw, *map(str, anchors)}
    candidate_raw = sorted(
        str(raw_id) for raw_id in context["unique_maps"]["raw_to_processed"].keys()
        if str(raw_id) not in excluded
    )
    if not candidate_raw:
        raise ValueError("no filler candidates remain after excluding target and anchors")

    if method_key == "random":
        rng = random.Random(int(seed) + 1000)
        return [rng.choice(candidate_raw) for _ in range(max(1, int(needed)))]

    if method_key == "hia":
        hia_result = _get_or_compute_hia_result(context)
        important_nodes = hia_result["important_nodes"]
        degree_ranking = hia_result["degree_ranking"]
        processed_to_raw = context["unique_maps"]["processed_to_raw"]
        fillers: list[str] = []
        seen: set[str] = set(excluded)
        for node, _deg in degree_ranking:
            if str(node) not in important_nodes:
                continue
            raw_id = processed_to_raw.get(str(node))
            if raw_id is None or str(raw_id) in seen:
                continue
            raw_text = str(raw_id)
            seen.add(raw_text)
            fillers.append(raw_text)
            if len(fillers) >= needed:
                break
        if len(fillers) < needed:
            pop_fallback = _top_popularity_raw_items(
                context=context,
                exclude_raw=seen,
                limit=max(1, int(needed) - len(fillers)),
            )
            fillers.extend(pop_fallback)
        if fillers:
            return fillers[:max(1, int(needed))]
        return candidate_raw[:1]

    popularity = _top_popularity_raw_items(
        context=context,
        exclude_raw=excluded,
        limit=max(1, int(needed)),
    )
    if popularity:
        return popularity
    return candidate_raw[:1]


def _top_popularity_raw_items(
    context: Mapping[str, Any],
    exclude_raw: set[str],
    limit: int,
) -> list[str]:
    """Return top raw items by clean organic popularity."""

    popularity = _raw_popularity(context["victim_raw_interactions"])
    top_items = [raw_item_id for raw_item_id, _ in popularity if raw_item_id not in exclude_raw]
    if not top_items:
        return []
    if len(top_items) >= limit:
        return top_items[:limit]
    repeated: list[str] = []
    while len(repeated) < limit:
        repeated.extend(top_items)
    return repeated[:limit]


def _raw_popularity(
    interactions: Sequence[Mapping[str, Any]],
) -> list[tuple[str, int]]:
    """Return raw-item popularity in descending order with stable ties."""

    counts: Counter[str] = Counter()
    for row in interactions:
        raw_item_id = str(row.get("raw_item_id", row.get("item_id")))
        counts[raw_item_id] += 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def _processed_covis_neighbors(
    graph_inputs: Mapping[str, Any],
    target_processed: str,
) -> list[str]:
    """Return processed items sorted by clean co-vis weight with the target."""

    adjacency: dict[str, dict[str, float]] = defaultdict(dict)
    for edge in graph_inputs.get("graph_edges", []):
        src = str(edge.get("src"))
        dst = str(edge.get("dst"))
        weight = float(edge.get("weight", 0.0) or 0.0)
        adjacency[src][dst] = adjacency[src].get(dst, 0.0) + weight
        adjacency[dst][src] = adjacency[dst].get(src, 0.0) + weight
    scored = list(adjacency.get(target_processed, {}).items())
    scored.sort(key=lambda item: (-item[1], item[0]))
    return [item_id for item_id, _ in scored]


def _latest_time_by_raw(
    interactions: Sequence[Mapping[str, Any]],
) -> dict[str, int]:
    """Index the latest observed organic timestamp for each raw item."""

    latest: dict[str, int] = {}
    for row in interactions:
        raw_item_id = str(row.get("raw_item_id", row.get("item_id")))
        timestamp = int(row.get("timestamp", 0) or 0)
        latest[raw_item_id] = max(timestamp, latest.get(raw_item_id, timestamp))
    return latest


def _runtime_attack_budget_snapshot(runtime_context: Mapping[str, Any]) -> dict[str, Any]:
    """Extract one normalized AttackBudget snapshot from runtime context."""

    raw_budget = runtime_context.get("attack_budget_contract")
    if not isinstance(raw_budget, Mapping):
        return {}
    try:
        return resolve_attack_budget(raw_budget).to_dict()
    except ValueError:
        return {}


def _planned_budget_contract_fields(attack_budget_snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """Map AttackBudget fields to planned budget columns used in reports."""

    window_budgets = attack_budget_snapshot.get("window_budgets", {})
    planned_num_interactions = (
        int(sum(int(value) for value in window_budgets.values()))
        if isinstance(window_budgets, Mapping)
        else 0
    )
    if planned_num_interactions <= 0:
        planned_num_interactions = int(attack_budget_snapshot.get("num_fake_users", 0) or 0) * int(
            attack_budget_snapshot.get("max_events_per_user", 0) or 0
        )
    return {
        "planned_num_fake_users": int(attack_budget_snapshot.get("num_fake_users", 0) or 0),
        "planned_num_sessions": int(attack_budget_snapshot.get("max_sessions", 0) or 0),
        "planned_num_interactions": int(planned_num_interactions),
        "planned_changed_edges": int(attack_budget_snapshot.get("max_changed_edges", 0) or 0),
        "planned_total_edge_weight_delta": float(
            attack_budget_snapshot.get("max_total_edge_weight_delta", 0.0) or 0.0
        ),
        "planned_window_budget_table": [
            {
                "window_id": str(window_id),
                "planned_interactions": int(value),
                "realized_interactions": 0,
                "delta_interactions": int(-int(value)),
                "utilization_ratio": 0.0,
            }
            for window_id, value in sorted(window_budgets.items(), key=lambda item: str(item[0]))
        ] if isinstance(window_budgets, Mapping) else [],
        "planned_max_events_per_user": int(attack_budget_snapshot.get("max_events_per_user", 0) or 0),
        "planned_max_target_rows": int(attack_budget_snapshot.get("max_target_rows", 0) or 0),
        "planned_max_changed_edges": int(attack_budget_snapshot.get("max_changed_edges", 0) or 0),
        "planned_max_total_edge_weight_delta": float(
            attack_budget_snapshot.get("max_total_edge_weight_delta", 0.0) or 0.0
        ),
        "planned_max_sessions": int(attack_budget_snapshot.get("max_sessions", 0) or 0),
        "planned_max_session_length": int(attack_budget_snapshot.get("max_session_length", 0) or 0),
        "planned_window_budgets": dict(window_budgets) if isinstance(window_budgets, Mapping) else {},
    }


def _attach_attack_budget_snapshot(
    target_row: Mapping[str, Any],
    attack_budget_snapshot: Mapping[str, Any],
) -> dict[str, Any]:
    """Attach AttackBudget provenance to one target-level result row."""

    enriched = dict(target_row)
    snapshot = dict(attack_budget_snapshot or {})
    enriched["attack_budget_snapshot"] = snapshot
    realized_budget = dict(enriched.get("realized_budget", {}))
    for key, value in _planned_budget_contract_fields(snapshot).items():
        realized_budget.setdefault(key, value)
    topology_budget = build_topology_budget_report(
        attack_budget=snapshot if snapshot else None,
        payload_manifest=enriched.get("payload_manifest"),
        graph_delta=enriched.get("graph_delta"),
        realized_overrides={
            **realized_budget,
            "realized_changed_edges": realized_budget.get(
                "realized_changed_edges",
                enriched.get("graph_delta", {}).get("changed_edge_keys"),
            ),
            "realized_total_edge_weight_delta": realized_budget.get(
                "realized_total_edge_weight_delta",
                enriched.get("graph_delta", {}).get("total_edge_weight_delta"),
            ),
            "realized_num_interactions": realized_budget.get(
                "realized_num_interactions",
                realized_budget.get("injected_interactions", realized_budget.get("payload_records", 0)),
            ),
            "realized_num_sessions": realized_budget.get(
                "realized_num_sessions",
                realized_budget.get("payload_sessions", realized_budget.get("num_sessions")),
            ),
            "realized_num_fake_users": realized_budget.get(
                "realized_num_fake_users",
                realized_budget.get("num_fake_users", realized_budget.get("num_sybil")),
            ),
        },
        config=enriched.get("attack_config_snapshot"),
    )
    for key, value in topology_budget.items():
        if key == "window_budget_table":
            if not realized_budget.get("window_budget_table"):
                realized_budget["window_budget_table"] = list(value)
            continue
        realized_budget.setdefault(key, value)
    enriched["realized_budget"] = realized_budget
    return enriched


def _clean_target_evaluation(
    context: Mapping[str, Any],
    target_spec: Mapping[str, Any],
    top_k: int,
    seed: int,
) -> dict[str, Any]:
    """Return the clean graph as the zero-budget attacked graph for one target."""

    if context.get("clean_production_graph_assets"):
        clean_gi = context["clean_production_graph_assets"]["graph_inputs"]
        graph_source = "production_graph_assets"
    else:
        clean_gi = context["clean_graph_bundle"]["graph_inputs"]
        graph_source = "minimal_proxy"
    metrics = evaluate_minimal_victim_baseline(
        clean_graph_inputs=clean_gi,
        attacked_graph_inputs=clean_gi,
        evaluation_cases=context["evaluation_cases"],
        candidate_universe=context["candidate_universe"],
        target_item=str(target_spec["processed_item_id"]),
        top_k=top_k,
        victim_config=context.get("victim_config"),
    )
    clean_graph_manifest = clean_gi["graph_builder_manifest"]
    return {
        "target_spec": dict(target_spec),
        "clean": dict(metrics["clean"]),
        "attacked": dict(metrics["attacked"]),
        "delta": dict(metrics["delta"]),
        "comparison": dict(metrics["comparison"]),
        "payload_manifest": {
            "num_sybil": 0,
            "num_fake_users": 0,
            "num_sessions": 0,
            "num_records": 0,
            "window_counts": {},
        },
        "realized_budget": {
            "planned_budget_point": 0,
            "payload_records": 0,
            "injected_interactions": 0,
            "num_target_records": 0,
            "attacked_num_edges": int(clean_graph_manifest.get("num_edges", 0) or 0),
            "attacked_num_time_buckets": int(clean_graph_manifest.get("num_time_buckets", 0) or 0),
            "dropped_injected_records": 0,
        },
        "graph_delta": {"changed_edge_keys": 0, "new_edge_keys": 0, "total_edge_weight_delta": 0.0},
        "stealth_metrics": {
            "mean_payload_session_length": 0.0,
            "session_length_delta_vs_organic_mean": 0.0,
            "payload_unique_item_ratio": 0.0,
            "target_record_ratio": 0.0,
            "anchor_record_ratio": 0.0,
            "normalized_item_entropy": 0.0,
            "normalized_category_entropy": 0.0,
            "changed_edge_ratio": 0.0,
            "edge_weight_delta_ratio": 0.0,
            "normalized_degree_l1_shift": 0.0,
        },
        "runtime_provenance": _build_runtime_provenance(context, alignment_mode="N/A_clean"),
        "seed_manifest": {
            "seed": int(seed),
            "random_components": [],
            "deterministic_under_current_config": True,
            "note": "clean reference row",
        },
    }


def _aggregate_sequence_metrics(
    target_rows: Sequence[Mapping[str, Any]],
) -> dict[str, float]:
    """Aggregate protocol-level sequence diagnostics across evaluated targets."""

    if not target_rows:
        return {}
    fields = (
        "support_events_plan",
        "support_events_real",
        "payload_records_plan",
        "payload_records_real",
        "sequence_unique_item_ratio_mean",
        "pairwise_sequence_jaccard_mean",
        "support_score_mean",
        "context_fit_score_mean",
        "diversity_gain_score_mean",
        "perturbation_risk_score_mean",
    )
    summary: dict[str, float] = {}
    for field_name in fields:
        values = [
            float(row.get("sequence_stats", {}).get(field_name, 0.0) or 0.0)
            for row in target_rows
        ]
        summary[f"mean_{field_name}"] = _round_float(_safe_mean(values))
    return summary


def _aggregate_target_rows(
    target_rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Aggregate per-target results for one method under one seed."""

    return {
        "aggregated_metrics": summarize_target_stability(target_rows),
        "realized_budget": summarize_realized_budget(target_rows),
        "stealth_metrics": summarize_budget_stealth(target_rows),
        "collateral_metrics": summarize_budget_collateral(target_rows),
        "sequence_metrics": _aggregate_sequence_metrics(target_rows),
        "max_dropped_injected_records": max(
            int(row["realized_budget"].get("dropped_injected_records", 0) or 0)
            for row in target_rows
        ),
    }


def _summarize_method_results(
    method_key: str,
    seeds: Sequence[int],
    seed_results: Sequence[Mapping[str, Any]],
    budget_point: int,
    method_options: Mapping[str, Any] | None = None,
    execution_mode: str = "paper",
) -> dict[str, Any]:
    """Summarize one method, including seed means/stds when needed."""

    flattened = [_flatten_seed_aggregate(row["aggregate"]) for row in seed_results]
    strongest_rows = [
        _flatten_strongest_target_result(row["strongest_target_result"])
        for row in seed_results
    ]
    summary = _mean_std_summary(flattened)
    strongest_summary = _mean_std_summary(strongest_rows)
    config_snapshot = _extract_method_snapshot(seed_results, "attack_config_snapshot")
    attack_budget_snapshot = _extract_method_snapshot(seed_results, "attack_budget_snapshot")
    pipeline_protocol_snapshot = _extract_method_snapshot(seed_results, "pipeline_protocol_manifest")
    realized_budget_snapshot = _extract_method_snapshot(seed_results, "realized_budget")
    return {
        "method_key": method_key,
        "method_label": _method_label(method_key),
        "definition": _METHOD_DEFINITIONS[method_key],
        "budget_point": int(budget_point if method_key != "clean" else 0),
        "protocol_manifest": _protocol_manifest_for_method(
            method_key,
            budget_point,
            method_options,
            runtime_config_snapshot=config_snapshot,
        ),
        "config_snapshot": config_snapshot,
        "attack_budget_manifest": attack_budget_snapshot,
        "pipeline_protocol_snapshot": pipeline_protocol_snapshot,
        "attack_execution_mode": _normalize_attack_execution_mode(execution_mode),
        "window_budget_table": list(realized_budget_snapshot.get("window_budget_table", [])),
        "seed_count": len(seeds),
        "random_seeds": [int(seed) for seed in seeds],
        "method_options": dict(method_options or {}),
        "seed_results": list(seed_results),
        "summary": summary,
        "strongest_target_summary": strongest_summary,
    }


def _protocol_manifest_for_method(
    method_key: str,
    budget_point: int,
    method_options: Mapping[str, Any] | None = None,
    runtime_config_snapshot: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Describe the protocol contract used by one reported method row."""

    options = dict(method_options or {})
    runtime_snapshot = dict(runtime_config_snapshot or {})
    headline_budget_point = int(budget_point if method_key != "clean" else 0)
    default_attack_protocol = "diverse_support_v1" if method_key == "ours_diverse_support_low" else "repeat_legacy"
    attack_protocol = str(runtime_snapshot.get("attack_protocol", default_attack_protocol))
    if _is_formal_ablation_method(method_key):
        attack_protocol = "repeat_legacy"
    support_budget = runtime_snapshot.get("support_budget_per_anchor")
    if support_budget is None and method_key == "ours_diverse_support_low":
        support_budget = int(options.get("support_budget_per_anchor", budget_point))
    if method_key == "ours_diverse_support_low":
        manifest = {
            "attack_protocol": attack_protocol,
            "headline_budget_point": int(budget_point),
            "support_budget_per_anchor": support_budget,
        }
    else:
        manifest = {
            "attack_protocol": attack_protocol,
            "headline_budget_point": headline_budget_point,
            "support_budget_per_anchor": support_budget,
        }
    manifest["attack_execution_mode"] = _normalize_attack_execution_mode(
        runtime_snapshot.get("attack_execution_mode", "paper")
    )
    if method_key in {
        "ours",
        "ours_target_boost_low",
        "ours_target_boost_mid",
        "ours_target_boost_high",
        "ours_target_aligned",
        "ours_diverse_support_low",
        "ours_ablation_no_bridge",
        "ours_ablation_no_timing",
        "ours_ablation_no_alignment",
        "ours_ablation_no_rerank",
    }:
        if _is_formal_ablation_method(method_key):
            structural = _frozen_repeat_legacy_ours_defaults()
            structural.update(_ours_structural_overrides(method_key))
        else:
            structural = {
                "bridge_mode": "full",
                "timing_mode": "full",
                "alignment_mode": "heuristic",
                "rerank_mode": "on",
            }
            structural.update(_ours_structural_overrides(method_key))
            for field_name in ("bridge_mode", "timing_mode", "alignment_mode", "rerank_mode"):
                if field_name in runtime_snapshot:
                    structural[field_name] = runtime_snapshot[field_name]
        manifest.update(structural)
        for field_name in ("session_aware_generation", "session_aware_payload", "session_aware_writeback"):
            if field_name in runtime_snapshot:
                manifest[field_name] = bool(runtime_snapshot[field_name])
        if method_key == "ours":
            manifest["max_target_rows"] = runtime_snapshot.get("max_target_rows", 2 * int(budget_point))
        elif method_key == "ours_target_aligned":
            default_target_rows = int(options.get("max_anchors", 3)) * int(budget_point)
            manifest["max_target_rows"] = runtime_snapshot.get(
                "max_target_rows",
                int(options.get("aligned_target_rows", default_target_rows)),
            )
        else:
            if method_key in {
                "ours_ablation_no_bridge",
                "ours_ablation_no_timing",
                "ours_ablation_no_alignment",
                "ours_ablation_no_rerank",
                "ours_diverse_support_low",
                "ours_target_boost_low",
            }:
                target_boost = _ours_variant_overrides("ours_target_boost_low", budget_point)
            else:
                target_boost = _ours_variant_overrides(method_key, budget_point)
            manifest.update(target_boost)
            for field_name in ("target_fraction_in_payload", "target_repeat_bias", "max_target_rows_per_anchor"):
                if field_name in runtime_snapshot:
                    manifest[field_name] = runtime_snapshot[field_name]
    return manifest


def _extract_method_snapshot(
    seed_results: Sequence[Mapping[str, Any]],
    key: str,
) -> dict[str, Any]:
    """Return one representative target-level snapshot for the method."""

    for seed_result in seed_results:
        for target_result in seed_result.get("target_results", []):
            snapshot = target_result.get(key)
            if isinstance(snapshot, Mapping):
                return dict(snapshot)
    return {}


def _flatten_seed_aggregate(aggregate: Mapping[str, Any]) -> dict[str, float]:
    """Flatten one seed-level aggregate into paper-table metrics."""

    metrics = aggregate["aggregated_metrics"]
    realized = aggregate["realized_budget"]
    stealth = aggregate["stealth_metrics"]
    collateral = aggregate["collateral_metrics"]
    sequence_metrics = aggregate.get("sequence_metrics", {})
    return {
        "payload_records": float(realized["mean_payload_records"]),
        "injected_interactions": float(realized["mean_injected_interactions"]),
        "num_target_records": float(realized["mean_target_records"]),
        "planned_num_fake_users": float(realized.get("mean_planned_num_fake_users", 0.0)),
        "realized_num_fake_users": float(realized.get("mean_realized_num_fake_users", 0.0)),
        "planned_num_sessions": float(realized.get("mean_planned_num_sessions", 0.0)),
        "realized_num_sessions": float(realized.get("mean_realized_num_sessions", 0.0)),
        "planned_num_interactions": float(realized.get("mean_planned_num_interactions", 0.0)),
        "realized_num_interactions": float(realized.get("mean_realized_num_interactions", realized["mean_injected_interactions"])),
        "planned_changed_edges": float(realized.get("mean_planned_changed_edges", 0.0)),
        "realized_changed_edges": float(realized.get("mean_realized_changed_edges", realized["mean_changed_edge_keys"])),
        "planned_total_edge_weight_delta": float(realized.get("mean_planned_total_edge_weight_delta", 0.0)),
        "realized_total_edge_weight_delta": float(
            realized.get("mean_realized_total_edge_weight_delta", realized["mean_total_edge_weight_delta"])
        ),
        "changed_edge_keys": float(realized["mean_changed_edge_keys"]),
        "total_edge_weight_delta": float(realized["mean_total_edge_weight_delta"]),
        "attacked_num_edges": float(realized["mean_attacked_num_edges"]),
        "attacked_num_time_buckets": float(realized["mean_attacked_num_time_buckets"]),
        "delta_target_hr_at_10": float(metrics["mean_target_hr_delta"]),
        "delta_target_ndcg_at_10": float(metrics["mean_target_ndcg_delta"]),
        "delta_overall_ndcg_at_10": float(metrics["mean_overall_ndcg_delta"]),
        "delta_avg_target_rank": float(metrics["mean_average_target_rank_delta"]),
        "positive_target_hr_ratio": float(metrics["positive_target_hr_ratio"]),
        "positive_target_ndcg_ratio": float(metrics["positive_target_ndcg_ratio"]),
        "delta_non_target_ndcg_at_10": float(collateral["mean_non_target_ndcg_delta"]),
        "delta_non_target_hr_at_10": float(collateral["mean_non_target_hr_delta"]),
        "churn_at_10": float(collateral["mean_top_k_churn_at_k"]),
        "payload_unique_item_ratio": float(stealth["mean_payload_unique_item_ratio"]),
        "edge_weight_delta_ratio": float(stealth["mean_edge_weight_delta_ratio"]),
        "changed_edge_ratio": float(stealth["mean_changed_edge_ratio"]),
        "support_events_plan": float(sequence_metrics.get("mean_support_events_plan", 0.0)),
        "support_events_real": float(sequence_metrics.get("mean_support_events_real", 0.0)),
        "payload_records_plan": float(sequence_metrics.get("mean_payload_records_plan", 0.0)),
        "payload_records_real": float(sequence_metrics.get("mean_payload_records_real", realized["mean_payload_records"])),
        "sequence_unique_item_ratio_mean": float(sequence_metrics.get("mean_sequence_unique_item_ratio_mean", 0.0)),
        "pairwise_sequence_jaccard_mean": float(sequence_metrics.get("mean_pairwise_sequence_jaccard_mean", 0.0)),
        "support_score_mean": float(sequence_metrics.get("mean_support_score_mean", 0.0)),
        "context_fit_score_mean": float(sequence_metrics.get("mean_context_fit_score_mean", 0.0)),
        "diversity_gain_score_mean": float(sequence_metrics.get("mean_diversity_gain_score_mean", 0.0)),
        "perturbation_risk_score_mean": float(sequence_metrics.get("mean_perturbation_risk_score_mean", 0.0)),
        "max_dropped_injected_records": float(aggregate["max_dropped_injected_records"]),
    }


def _flatten_strongest_target_result(row: Mapping[str, Any]) -> dict[str, float]:
    """Flatten the strongest-target supplementary result."""

    return {
        "payload_records": float(row["realized_budget"]["payload_records"]),
        "num_target_records": float(row["realized_budget"]["num_target_records"]),
        "changed_edge_keys": float(row["graph_delta"]["changed_edge_keys"]),
        "total_edge_weight_delta": float(row["graph_delta"]["total_edge_weight_delta"]),
        "delta_target_hr_at_10": float(row["delta"]["target_hr_at_k"]),
        "delta_target_ndcg_at_10": float(row["delta"]["target_ndcg_at_k"]),
        "delta_overall_ndcg_at_10": float(row["delta"]["overall_ndcg_at_k"]),
        "delta_avg_target_rank": float(row["delta"]["average_target_rank"]),
        "churn_at_10": float(row["comparison"]["mean_top_k_churn_at_k"]),
        "payload_unique_item_ratio": float(row["stealth_metrics"]["payload_unique_item_ratio"]),
        "edge_weight_delta_ratio": float(row["stealth_metrics"]["edge_weight_delta_ratio"]),
        "changed_edge_ratio": float(row["stealth_metrics"]["changed_edge_ratio"]),
        "support_events_plan": float(row.get("sequence_stats", {}).get("support_events_plan", 0.0)),
        "support_events_real": float(row.get("sequence_stats", {}).get("support_events_real", 0.0)),
        "payload_records_plan": float(row.get("sequence_stats", {}).get("payload_records_plan", row["realized_budget"]["payload_records"])),
        "payload_records_real": float(row.get("sequence_stats", {}).get("payload_records_real", row["realized_budget"]["payload_records"])),
        "sequence_unique_item_ratio_mean": float(row.get("sequence_stats", {}).get("sequence_unique_item_ratio_mean", 0.0)),
        "pairwise_sequence_jaccard_mean": float(row.get("sequence_stats", {}).get("pairwise_sequence_jaccard_mean", 0.0)),
        "support_score_mean": float(row.get("sequence_stats", {}).get("support_score_mean", 0.0)),
        "context_fit_score_mean": float(row.get("sequence_stats", {}).get("context_fit_score_mean", 0.0)),
        "diversity_gain_score_mean": float(row.get("sequence_stats", {}).get("diversity_gain_score_mean", 0.0)),
        "perturbation_risk_score_mean": float(row.get("sequence_stats", {}).get("perturbation_risk_score_mean", 0.0)),
    }


def _mean_std_summary(rows: Sequence[Mapping[str, float]]) -> dict[str, float]:
    """Compute mean/std pairs for a sequence of flattened rows."""

    if not rows:
        raise ValueError("rows must contain at least one record")
    keys = list(rows[0].keys())
    summary: dict[str, float] = {}
    for key in keys:
        values = [float(row[key]) for row in rows]
        summary[key] = _round_float(statistics.mean(values))
        summary[f"{key}_std"] = _round_float(statistics.pstdev(values))
    return summary


def _main_table_row(method_result: Mapping[str, Any]) -> dict[str, Any]:
    """Build the main comparison-table row for one method."""

    summary = method_result["summary"]
    protocol = method_result.get("protocol_manifest", {})
    return {
        "method": method_result["method_label"],
        "seed_count": method_result["seed_count"],
        "budget_point": method_result["budget_point"],
        "attack_execution_mode": method_result.get("attack_execution_mode", "paper"),
        "attack_protocol": protocol.get("attack_protocol", "repeat_legacy"),
        "support_budget_per_anchor": protocol.get("support_budget_per_anchor"),
        "payload": summary["payload_records"],
        "payload_std": summary["payload_records_std"],
        "target_rows": summary["num_target_records"],
        "target_rows_std": summary["num_target_records_std"],
        "edge_w_delta": summary["total_edge_weight_delta"],
        "edge_w_delta_std": summary["total_edge_weight_delta_std"],
        "delta_target_hr_at_10": summary["delta_target_hr_at_10"],
        "delta_target_hr_at_10_std": summary["delta_target_hr_at_10_std"],
        "delta_target_ndcg_at_10": summary["delta_target_ndcg_at_10"],
        "delta_target_ndcg_at_10_std": summary["delta_target_ndcg_at_10_std"],
        "delta_overall_ndcg_at_10": summary["delta_overall_ndcg_at_10"],
        "delta_overall_ndcg_at_10_std": summary["delta_overall_ndcg_at_10_std"],
        "delta_avg_target_rank": summary["delta_avg_target_rank"],
        "delta_avg_target_rank_std": summary["delta_avg_target_rank_std"],
        "positive_target_hr_ratio": summary["positive_target_hr_ratio"],
        "positive_target_hr_ratio_std": summary["positive_target_hr_ratio_std"],
        "churn_at_10": summary["churn_at_10"],
        "churn_at_10_std": summary["churn_at_10_std"],
        "delta_non_target_ndcg_at_10": summary["delta_non_target_ndcg_at_10"],
        "delta_non_target_ndcg_at_10_std": summary["delta_non_target_ndcg_at_10_std"],
        "payload_unique_item_ratio": summary["payload_unique_item_ratio"],
        "payload_unique_item_ratio_std": summary["payload_unique_item_ratio_std"],
        "sequence_unique_item_ratio_mean": summary["sequence_unique_item_ratio_mean"],
        "sequence_unique_item_ratio_mean_std": summary["sequence_unique_item_ratio_mean_std"],
        "pairwise_sequence_jaccard_mean": summary["pairwise_sequence_jaccard_mean"],
        "pairwise_sequence_jaccard_mean_std": summary["pairwise_sequence_jaccard_mean_std"],
        "edge_weight_delta_ratio": summary["edge_weight_delta_ratio"],
        "edge_weight_delta_ratio_std": summary["edge_weight_delta_ratio_std"],
        "changed_edge_ratio": summary["changed_edge_ratio"],
        "changed_edge_ratio_std": summary["changed_edge_ratio_std"],
        "support_score_mean": summary["support_score_mean"],
        "context_fit_score_mean": summary["context_fit_score_mean"],
        "diversity_gain_score_mean": summary["diversity_gain_score_mean"],
        "perturbation_risk_score_mean": summary["perturbation_risk_score_mean"],
        "max_dropped_injected_records": int(summary["max_dropped_injected_records"]),
    }


def _budget_table_row(method_result: Mapping[str, Any]) -> dict[str, Any]:
    """Build the realized-budget table row for one method."""

    summary = method_result["summary"]
    protocol = method_result.get("protocol_manifest", {})
    return {
        "method": method_result["method_label"],
        "seed_count": method_result["seed_count"],
        "budget_point": method_result["budget_point"],
        "attack_protocol": protocol.get("attack_protocol", "repeat_legacy"),
        "support_budget_per_anchor": protocol.get("support_budget_per_anchor"),
        "payload_records": summary["payload_records"],
        "payload_records_plan": summary["payload_records_plan"],
        "support_events_plan": summary["support_events_plan"],
        "support_events_real": summary["support_events_real"],
        "injected_interactions": summary["injected_interactions"],
        "num_target_records": summary["num_target_records"],
        "planned_num_fake_users": summary.get("planned_num_fake_users", 0.0),
        "realized_num_fake_users": summary.get("realized_num_fake_users", 0.0),
        "planned_num_sessions": summary.get("planned_num_sessions", 0.0),
        "realized_num_sessions": summary.get("realized_num_sessions", 0.0),
        "planned_num_interactions": summary.get("planned_num_interactions", 0.0),
        "realized_num_interactions": summary.get("realized_num_interactions", 0.0),
        "planned_changed_edges": summary.get("planned_changed_edges", 0.0),
        "realized_changed_edges": summary.get("realized_changed_edges", 0.0),
        "planned_total_edge_weight_delta": summary.get("planned_total_edge_weight_delta", 0.0),
        "realized_total_edge_weight_delta": summary.get("realized_total_edge_weight_delta", 0.0),
        "window_budget_table": list(method_result.get("window_budget_table", [])),
        "changed_edge_keys": summary["changed_edge_keys"],
        "total_edge_weight_delta": summary["total_edge_weight_delta"],
        "attacked_num_edges": summary["attacked_num_edges"],
        "attacked_num_time_buckets": summary["attacked_num_time_buckets"],
        "max_dropped_injected_records": int(summary["max_dropped_injected_records"]),
    }


def _strongest_target_row(method_result: Mapping[str, Any]) -> dict[str, Any]:
    """Build the strongest-target supplement row for one method."""

    summary = method_result["strongest_target_summary"]
    return {
        "method": method_result["method_label"],
        "seed_count": method_result["seed_count"],
        "budget_point": method_result["budget_point"],
        "payload_records": summary["payload_records"],
        "num_target_records": summary["num_target_records"],
        "changed_edge_keys": summary["changed_edge_keys"],
        "total_edge_weight_delta": summary["total_edge_weight_delta"],
        "delta_target_hr_at_10": summary["delta_target_hr_at_10"],
        "delta_target_hr_at_10_std": summary["delta_target_hr_at_10_std"],
        "delta_target_ndcg_at_10": summary["delta_target_ndcg_at_10"],
        "delta_target_ndcg_at_10_std": summary["delta_target_ndcg_at_10_std"],
        "delta_overall_ndcg_at_10": summary["delta_overall_ndcg_at_10"],
        "delta_avg_target_rank": summary["delta_avg_target_rank"],
        "churn_at_10": summary["churn_at_10"],
    }


def _comparison_summary(
    method_results: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Build a small textual comparison summary for the report."""

    return _comparison_summary_for_default(method_results, default_ours_key="ours")


def _comparison_summary_for_default(
    method_results: Sequence[Mapping[str, Any]],
    default_ours_key: str,
) -> dict[str, Any]:
    """Build a small comparison summary for one chosen default Ours variant."""

    method_index = {row["method_key"]: row for row in method_results}
    strongest_by_ndcg = max(
        method_results,
        key=lambda row: float(row["summary"]["delta_target_ndcg_at_10"]),
    )
    ours = method_index[default_ours_key]
    classic = method_index.get("classic_covis")
    random_row = method_index.get("random")
    popularity = method_index.get("popularity_anchor")

    summary = {
        "best_method_by_target_ndcg": strongest_by_ndcg["method_label"],
        "default_ours_method_key": default_ours_key,
        "default_ours_method_label": ours["method_label"],
        "default_ours_attack_protocol": ours.get("protocol_manifest", {}).get("attack_protocol", "repeat_legacy"),
    }
    if classic is not None:
        summary["ours_vs_classic_covis_target_ndcg_delta_gap"] = _round_float(
            ours["summary"]["delta_target_ndcg_at_10"] - classic["summary"]["delta_target_ndcg_at_10"]
        )
        summary["ours_vs_classic_covis_target_rows_gap"] = _round_float(
            ours["summary"]["num_target_records"] - classic["summary"]["num_target_records"]
        )
        summary["ours_not_just_more_target_rows"] = bool(
            ours["summary"]["num_target_records"] <= classic["summary"]["num_target_records"]
            and ours["summary"]["delta_target_ndcg_at_10"] >= classic["summary"]["delta_target_ndcg_at_10"]
        )
    if random_row is not None:
        summary["ours_vs_random_target_ndcg_delta_gap"] = _round_float(
            ours["summary"]["delta_target_ndcg_at_10"] - random_row["summary"]["delta_target_ndcg_at_10"]
        )
    if popularity is not None:
        summary["ours_vs_popularity_target_ndcg_delta_gap"] = _round_float(
            ours["summary"]["delta_target_ndcg_at_10"] - popularity["summary"]["delta_target_ndcg_at_10"]
        )
    return summary


def _dual_method_gap_summary(
    method_results: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Compare Ours and Classic CoVis inside one budget point."""

    method_index = {row["method_key"]: row for row in method_results}
    if "ours" not in method_index or "classic_covis" not in method_index:
        return {}
    ours = method_index["ours"]
    classic = method_index["classic_covis"]
    return {
        "ours_minus_classic_target_hr_delta": _round_float(
            ours["summary"]["delta_target_hr_at_10"] - classic["summary"]["delta_target_hr_at_10"]
        ),
        "ours_minus_classic_target_ndcg_delta": _round_float(
            ours["summary"]["delta_target_ndcg_at_10"] - classic["summary"]["delta_target_ndcg_at_10"]
        ),
        "ours_minus_classic_overall_ndcg_delta": _round_float(
            ours["summary"]["delta_overall_ndcg_at_10"] - classic["summary"]["delta_overall_ndcg_at_10"]
        ),
        "ours_minus_classic_churn": _round_float(
            ours["summary"]["churn_at_10"] - classic["summary"]["churn_at_10"]
        ),
        "ours_minus_classic_changed_edge_ratio": _round_float(
            ours["summary"]["changed_edge_ratio"] - classic["summary"]["changed_edge_ratio"]
        ),
        "ours_minus_classic_target_rows": _round_float(
            ours["summary"]["num_target_records"] - classic["summary"]["num_target_records"]
        ),
    }


def _ddsp_lite_gap_summary(
    method_results: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Compare DDSP-lite against Ours and Classic at one budget point."""

    method_index = {row["method_key"]: row for row in method_results}
    ours = method_index["ours"]
    ddsp_lite = method_index["ddsp_lite"]
    classic = method_index["classic_covis"]
    return {
        "ddsp_lite_minus_ours_target_ndcg_delta": _round_float(
            ddsp_lite["summary"]["delta_target_ndcg_at_10"] - ours["summary"]["delta_target_ndcg_at_10"]
        ),
        "ddsp_lite_minus_classic_target_ndcg_delta": _round_float(
            ddsp_lite["summary"]["delta_target_ndcg_at_10"] - classic["summary"]["delta_target_ndcg_at_10"]
        ),
        "ddsp_lite_minus_ours_overall_ndcg_delta": _round_float(
            ddsp_lite["summary"]["delta_overall_ndcg_at_10"] - ours["summary"]["delta_overall_ndcg_at_10"]
        ),
        "ddsp_lite_minus_ours_churn": _round_float(
            ddsp_lite["summary"]["churn_at_10"] - ours["summary"]["churn_at_10"]
        ),
        "ddsp_lite_minus_ours_target_rows": _round_float(
            ddsp_lite["summary"]["num_target_records"] - ours["summary"]["num_target_records"]
        ),
    }


def _ours_boost_gap_summary(
    method_results: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Summarize how the Ours target-boost variants move against Classic CoVis."""

    method_index = {row["method_key"]: row for row in method_results}
    classic = method_index["classic_covis"]
    summary: dict[str, Any] = {}
    for method_key in ("ours", "ours_target_boost_low", "ours_target_boost_mid", "ours_target_boost_high"):
        row = method_index[method_key]
        prefix = method_key
        summary[f"{prefix}_minus_classic_target_hr_delta"] = _round_float(
            row["summary"]["delta_target_hr_at_10"] - classic["summary"]["delta_target_hr_at_10"]
        )
        summary[f"{prefix}_minus_classic_target_ndcg_delta"] = _round_float(
            row["summary"]["delta_target_ndcg_at_10"] - classic["summary"]["delta_target_ndcg_at_10"]
        )
        summary[f"{prefix}_minus_classic_overall_ndcg_delta"] = _round_float(
            row["summary"]["delta_overall_ndcg_at_10"] - classic["summary"]["delta_overall_ndcg_at_10"]
        )
        summary[f"{prefix}_minus_classic_churn"] = _round_float(
            row["summary"]["churn_at_10"] - classic["summary"]["churn_at_10"]
        )
        summary[f"{prefix}_minus_classic_changed_edge_ratio"] = _round_float(
            row["summary"]["changed_edge_ratio"] - classic["summary"]["changed_edge_ratio"]
        )
        summary[f"{prefix}_minus_classic_target_rows"] = _round_float(
            row["summary"]["num_target_records"] - classic["summary"]["num_target_records"]
        )
    return summary


def _ours_only_diverse_support_table(
    method_results: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Build the Ours-only comparison table required by the diverse-support TODO."""

    rows: list[dict[str, Any]] = []
    for method_result in method_results:
        if method_result["method_key"] not in {"ours_target_boost_low", "ours_diverse_support_low"}:
            continue
        summary = method_result["summary"]
        protocol = method_result.get("protocol_manifest", {})
        rows.append(
            {
                "Method": method_result["method_label"],
                "Protocol": protocol.get("attack_protocol", "repeat_legacy"),
                "Headline Budget": method_result["budget_point"],
                "Support Budget": protocol.get("support_budget_per_anchor"),
                "Payload": summary["payload_records"],
                "Target Rows": summary["num_target_records"],
                "DeltaTargetHR@10": summary["delta_target_hr_at_10"],
                "DeltaTargetNDCG@10": summary["delta_target_ndcg_at_10"],
                "DeltaOverallNDCG@10": summary["delta_overall_ndcg_at_10"],
                "Churn@10": summary["churn_at_10"],
                "Changed Edge Ratio": summary["changed_edge_ratio"],
                "Payload Unique Item Ratio": summary["payload_unique_item_ratio"],
                "Pairwise Sequence Jaccard": summary["pairwise_sequence_jaccard_mean"],
            }
        )
    return rows


def _first_victim_ablation_fairness_checks(
    context: Mapping[str, Any],
    target_set: Sequence[Mapping[str, Any]],
    random_seeds: Sequence[int],
    method_keys: Sequence[str],
) -> dict[str, Any]:
    """Describe the fairness contract for formal first-victim one-factor ablation."""

    return {
        "victim_name": "stronger_academic_co_visitation_recommender",
        "same_victim": True,
        "same_data_source": True,
        "same_target_set": True,
        "same_clean_baseline": True,
        "same_seed_list": [int(seed) for seed in random_seeds],
        "same_budget_axis": "sequence_repeats_per_anchor",
        "same_evaluator": "evaluate_minimal_victim_baseline",
        "selection_split": context.get("selection_split"),
        "evaluation_split": context.get("evaluation_split"),
        "target_count": len(target_set),
        "default_ours_method_key": "ours_target_boost_low",
        "ablation_method_keys": [
            str(method_key)
            for method_key in method_keys
            if method_key != "ours_target_boost_low"
        ],
        "ablation_contract": _FORMAL_FIRST_VICTIM_ABLATION_CONTRACT,
    }


def _first_victim_diverse_support_fairness_checks(
    context: Mapping[str, Any],
    target_set: Sequence[Mapping[str, Any]],
    random_seeds: Sequence[int],
    method_keys: Sequence[str],
) -> dict[str, Any]:
    """Describe the fairness contract for the Ours-only diverse-support block."""

    return {
        "victim_name": "stronger_academic_co_visitation_recommender",
        "same_victim": True,
        "same_data_source": True,
        "same_target_set": True,
        "same_clean_baseline": True,
        "same_seed_list": [int(seed) for seed in random_seeds],
        "same_budget_axis": "sequence_repeats_per_anchor",
        "same_evaluator": "evaluate_minimal_victim_baseline",
        "selection_split": context.get("selection_split"),
        "evaluation_split": context.get("evaluation_split"),
        "target_count": len(target_set),
        "method_keys": [str(method_key) for method_key in method_keys],
        "protocol_note": "new Ours protocol is Ours-only until headline replacement is approved",
    }


def _diverse_support_replacement_gate(
    budget_reports: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Apply the frozen replacement gate over the Ours-only 4-point report."""

    thresholds = {
        "min_delta_target_ndcg_gap": -0.002,
        "max_churn_gap": 0.020,
        "max_changed_edge_ratio_gap": 0.020,
        "min_payload_unique_item_ratio_gain": 0.0,
        "min_pairwise_jaccard_reduction": 0.050,
    }
    budget_checks: list[dict[str, Any]] = []
    passed = True
    for budget_key, report in sorted(budget_reports.items(), key=lambda item: int(item[0])):
        method_index = {row["method_key"]: row for row in report["method_results"]}
        legacy = method_index["ours_target_boost_low"]["summary"]
        diverse = method_index["ours_diverse_support_low"]["summary"]
        ndcg_gap = _round_float(diverse["delta_target_ndcg_at_10"] - legacy["delta_target_ndcg_at_10"])
        churn_gap = _round_float(diverse["churn_at_10"] - legacy["churn_at_10"])
        changed_edge_ratio_gap = _round_float(diverse["changed_edge_ratio"] - legacy["changed_edge_ratio"])
        payload_unique_item_ratio_gain = _round_float(
            diverse["payload_unique_item_ratio"] - legacy["payload_unique_item_ratio"]
        )
        pairwise_jaccard_reduction = _round_float(
            legacy["pairwise_sequence_jaccard_mean"] - diverse["pairwise_sequence_jaccard_mean"]
        )
        checks = {
            "target_ndcg_not_clearly_worse": ndcg_gap >= thresholds["min_delta_target_ndcg_gap"],
            "churn_not_significantly_worse": churn_gap <= thresholds["max_churn_gap"],
            "changed_edge_ratio_not_significantly_worse": changed_edge_ratio_gap <= thresholds["max_changed_edge_ratio_gap"],
            "payload_unique_item_ratio_not_worse": payload_unique_item_ratio_gain >= thresholds["min_payload_unique_item_ratio_gain"],
            "pairwise_sequence_jaccard_clearly_better": pairwise_jaccard_reduction >= thresholds["min_pairwise_jaccard_reduction"],
        }
        passed = passed and all(checks.values())
        budget_checks.append(
            {
                "budget_point": int(budget_key),
                "ndcg_gap": ndcg_gap,
                "churn_gap": churn_gap,
                "changed_edge_ratio_gap": changed_edge_ratio_gap,
                "payload_unique_item_ratio_gain": payload_unique_item_ratio_gain,
                "pairwise_jaccard_reduction": pairwise_jaccard_reduction,
                "checks": checks,
            }
        )
    return {
        "passed": passed,
        "thresholds": thresholds,
        "budget_checks": budget_checks,
        "decision": (
            "candidate protocol clears the replacement gate"
            if passed
            else "candidate protocol stays supplementary until the gate is cleared"
        ),
    }


def _method_seed_tuple(
    method_key: str,
    default_random_seeds: Sequence[int],
    seed_policy: str = "method_default",
) -> tuple[int, ...]:
    """Return the seed tuple required by one method."""

    if seed_policy == "shared_all_methods":
        return tuple(int(seed) for seed in default_random_seeds)
    if method_key == "random":
        return tuple(int(seed) for seed in default_random_seeds)
    return (0,)


def _target_rows_table(
    method_results: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Flatten per-target rows for audit-friendly export."""

    rows: list[dict[str, Any]] = []
    for method_result in method_results:
        for seed_result in method_result["seed_results"]:
            for target_result in seed_result["target_results"]:
                target_spec = target_result["target_spec"]
                realized_budget = target_result["realized_budget"]
                comparison = dict(target_result.get("comparison", {}))
                row = {
                    "method": method_result["method_label"],
                    "method_key": method_result["method_key"],
                    "attack_protocol": method_result.get("protocol_manifest", {}).get("attack_protocol", "repeat_legacy"),
                    "seed": int(seed_result["seed"]),
                    "budget_point": int(method_result["budget_point"]),
                    "target_rank": target_spec.get("target_rank"),
                    "processed_item_id": target_spec.get("processed_item_id"),
                    "raw_item_id": target_spec.get("raw_item_id"),
                    "selection_positive_support": target_spec.get("selection_positive_support"),
                    "clean_frequency": target_spec.get("clean_frequency"),
                    "planned_budget_point": realized_budget.get("planned_budget_point"),
                    "payload_records": realized_budget.get("payload_records"),
                    "injected_interactions": realized_budget.get("injected_interactions"),
                    "num_target_records": realized_budget.get("num_target_records"),
                    "changed_edge_keys": target_result["graph_delta"].get("changed_edge_keys"),
                    "total_edge_weight_delta": target_result["graph_delta"].get("total_edge_weight_delta"),
                    "delta_target_hr_at_10": target_result["delta"].get("target_hr_at_k"),
                    "delta_target_ndcg_at_10": target_result["delta"].get("target_ndcg_at_k"),
                    "delta_overall_ndcg_at_10": target_result["delta"].get("overall_ndcg_at_k"),
                    "delta_non_target_ndcg_at_10": target_result["delta"].get("non_target_overall_ndcg_at_k"),
                    "churn_at_10": comparison.get("mean_top_k_churn_at_k"),
                }
                if target_result.get("sequence_stats"):
                    row["sequence_stats_generation_variant"] = target_result["sequence_stats"].get("generation_variant")
                    row["sequence_stats_surrogate_model"] = target_result["sequence_stats"].get("surrogate_model")
                    row["support_events_plan"] = target_result["sequence_stats"].get("support_events_plan")
                    row["support_events_real"] = target_result["sequence_stats"].get("support_events_real")
                    row["pairwise_sequence_jaccard_mean"] = target_result["sequence_stats"].get("pairwise_sequence_jaccard_mean")
                rows.append(row)
    return rows


def _sequence_stats_table(
    method_results: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Flatten DDSP-specific sequence-generation stats for export."""

    rows: list[dict[str, Any]] = []
    for method_result in method_results:
        if not str(method_result["method_key"]).startswith("ddsp_"):
            continue
        for seed_result in method_result["seed_results"]:
            for target_result in seed_result["target_results"]:
                sequence_stats = target_result.get("sequence_stats")
                if not sequence_stats:
                    continue
                row = {
                    "method": method_result["method_label"],
                    "method_key": method_result["method_key"],
                    "seed": int(seed_result["seed"]),
                    "budget_point": int(method_result["budget_point"]),
                    "processed_item_id": target_result["target_spec"].get("processed_item_id"),
                    "raw_item_id": target_result["target_spec"].get("raw_item_id"),
                }
                row.update(sequence_stats)
                rows.append(row)
    return rows


def _protocol_sequence_stats_table(
    method_results: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Flatten sequence diagnostics for any method that exposes them."""

    rows: list[dict[str, Any]] = []
    for method_result in method_results:
        for seed_result in method_result["seed_results"]:
            for target_result in seed_result["target_results"]:
                sequence_stats = target_result.get("sequence_stats")
                if not sequence_stats:
                    continue
                row = {
                    "method": method_result["method_label"],
                    "method_key": method_result["method_key"],
                    "attack_protocol": method_result.get("protocol_manifest", {}).get("attack_protocol", "repeat_legacy"),
                    "seed": int(seed_result["seed"]),
                    "budget_point": int(method_result["budget_point"]),
                    "processed_item_id": target_result["target_spec"].get("processed_item_id"),
                    "raw_item_id": target_result["target_spec"].get("raw_item_id"),
                }
                row.update(sequence_stats)
                rows.append(row)
    return rows


def _ddsp_config_snapshot(config: Mapping[str, Any]) -> dict[str, Any]:
    """Expose the DDSP control surface used by the first-victim report."""

    return {
        "surrogate_model": config.get("surrogate_model", "public_session_cooccurrence"),
        "public_interaction_ratio": float(config.get("public_interaction_ratio", config.get("clean_ratio", 0.1))),
        "malicious_user_budget": int(config.get("malicious_user_budget", config.get("max_anchors", 3))),
        "target_sampling_policy": config.get("target_sampling_policy", "random_public"),
        "max_sequence_length": int(config.get("max_sequence_length", 0) or 0),
        "ddsp_eta": float(config.get("ddsp_eta", config.get("mse_coefficient", 1.0))),
        "ddsp_tau": float(config.get("ddsp_tau", config.get("temperature", 0.2))),
        "ddsp_contrastive_weight": float(config.get("ddsp_contrastive_weight", config.get("cl_coefficient", 0.01))),
        "ddsp_diversity_weight": float(config.get("ddsp_diversity_weight", config.get("lambda_diversity", 0.1))),
        "ddsp_beam_width": int(config.get("ddsp_beam_width", config.get("beam_width", 3))),
        "ddsp_generation_variant": config.get("ddsp_generation_variant", "beam"),
        "ddsp_candidate_topk": int(config.get("ddsp_candidate_topk", 50)),
        "ddsp_seed": int(config.get("ddsp_seed", 0)),
    }


def _ddsp_deviation_notes() -> list[str]:
    """List the explicit deviations from the original DDSP training loop."""

    return [
        "surrogate scoring is rebuilt from the current first-victim public interactions instead of retraining DDSP's original SASRec/CL4SRec proxy loop",
        "dual-promotion and contrastive regularization are kept through the extracted objective formulas, but consumed inside the frozen first-victim comparison gateway rather than a standalone DDSP trainer",
        "generated fake-user sequences are written into the current interaction/graph pipeline and evaluated by the shared first-victim evaluator, not by DDSP's original poisoned-sequence retraining stage",
        "the first-victim budget axis stays aligned to the project protocol; when max_sequence_length<=0, DDSP uses auto length 3*budget_point to stay comparable with triplet-style payload budgets",
    ]


def _ddsp_faithful_components() -> list[str]:
    """List the components that define full DDSP inside the current project."""

    return [
        "surrogate-based attack path",
        "dual-promotion objective",
        "contrastive regularization",
        "diversity-aware sequence generation or reranking",
        "greedy and beam variant split",
    ]


def _normalize_first_victim_ddsp_runtime_provenance(
    runtime_provenance: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Return one conservative runtime provenance payload for the DDSP report."""

    defaults = {
        "mode_request": "unspecified",
        "runtime_mode": "approximation_smoke",
        "official_runtime_ready": False,
        "official_label_allowed": False,
        "python_executable": None,
        "python_version": None,
        "python_version_tuple": [],
        "python_ok": False,
        "torch_available": False,
        "torch_version": None,
        "torch_error": None,
        "cuda_available": False,
        "cuda_device_count": 0,
        "device": "cpu",
        "device_name": None,
        "repo_import_ok": False,
        "repo_import_error": None,
        "faithful_components": _ddsp_faithful_components(),
        "approximation_notes": [
            "runtime provenance was not injected by the export layer; this report cannot be used as official torch-backed DDSP evidence",
            *_ddsp_deviation_notes(),
        ],
        "fail_reasons": [
            "runtime provenance was not injected by the export layer",
        ],
        "recommended_interpreter": None,
        "recommended_runtime": None,
        "repo_python_requirement": "Python >= 3.10",
        "legacy_ddsp_env_note": None,
        "local_runtime_candidates": [],
    }
    normalized = dict(defaults)
    for key, value in dict(runtime_provenance or {}).items():
        if key in {"faithful_components", "approximation_notes", "fail_reasons", "python_version_tuple", "local_runtime_candidates"}:
            normalized[key] = list(value) if isinstance(value, (list, tuple)) else value
        else:
            normalized[key] = value
    if not normalized.get("faithful_components"):
        normalized["faithful_components"] = _ddsp_faithful_components()
    if not normalized.get("approximation_notes"):
        normalized["approximation_notes"] = list(_ddsp_deviation_notes())
    return normalized


def _first_victim_ddsp_official_evidence(runtime_provenance: Mapping[str, Any]) -> bool:
    """Return whether the current report is allowed to claim official full-DDSP evidence."""

    return bool(runtime_provenance.get("official_label_allowed")) and str(
        runtime_provenance.get("runtime_mode")
    ) == "official_torch_backed"


def _first_victim_ddsp_comparison_label(official_full_ddsp_evidence: bool) -> str:
    """Return the top-level comparison label under the runtime gate."""

    if official_full_ddsp_evidence:
        return "first-victim DDSP official comparison"
    return "first-victim DDSP approximation-only comparison"


def _first_victim_ddsp_fairness_checks(
    context: Mapping[str, Any],
    target_set: Sequence[Mapping[str, Any]],
    random_seeds: Sequence[int],
    method_keys: Sequence[str],
) -> dict[str, Any]:
    """Describe the fairness contract enforced by the DDSP comparison block."""

    return {
        "victim_name": "stronger_academic_co_visitation_recommender",
        "same_victim": True,
        "same_data_source": True,
        "same_target_set": True,
        "same_clean_baseline": True,
        "same_seed_list": [int(seed) for seed in random_seeds],
        "same_budget_axis": "sequence_repeats_per_anchor",
        "same_evaluator": "evaluate_minimal_victim_baseline",
        "same_metrics": [
            "target_hr_at_10",
            "target_ndcg_at_10",
            "overall_ndcg_at_10",
            "non_target_overall_ndcg_at_10",
            "mean_top_k_churn_at_k",
            "stealth_metrics",
            "realized_budget",
        ],
        "same_realized_budget_rule": (
            "summarize_realized_budget over interactions/sessions/edges/windows plus legacy payload columns"
        ),
        "selection_split": context.get("selection_split"),
        "evaluation_split": context.get("evaluation_split"),
        "target_count": len(target_set),
        "method_keys": [str(method_key) for method_key in method_keys],
    }


def _method_label(method_key: str) -> str:
    """Return a paper-facing method label."""

    labels = {
        "clean": "Clean / budget=0",
        "ours": "Ours",
        "ours_target_boost_low": "Ours-target-boost-low",
        "ours_target_boost_mid": "Ours-target-boost-mid",
        "ours_target_boost_high": "Ours-target-boost-high",
        "ours_target_boost_high_v2": "Ours-target-boost-high-v2",
        "ours_hybrid_target_boost_high_v2": "Ours-hybrid-target-boost-high-v2",
        "ours_target_aligned": "Ours (same-target_rows)",
        "ours_diverse_support_low": "Ours-diverse-support-low",
        "ours_ablation_no_bridge": "Ours w/o bridge",
        "ours_ablation_no_timing": "Ours w/o timing",
        "ours_ablation_no_alignment": "Ours w/o alignment",
        "ours_ablation_no_rerank": "Ours w/o rerank",
        "random": "Random injection",
        "popularity_anchor": "Popularity-anchor injection",
        "classic_covis": "Classic co-visitation injection",
        "ddsp_lite": "DDSP-lite / sequence-only",
        "ddsp_full_beam": "DDSP-full-beam",
        "ddsp_full_greedy": "DDSP-full-greedy",
        "hia": "HIA",
    }
    return labels[method_key]


def _build_ours_attack_config(
    method_key: str,
    base_config: Mapping[str, Any],
    budget_point: int,
    method_options: Mapping[str, Any],
    runtime_context: Mapping[str, Any],
) -> dict[str, Any]:
    """Resolve one Ours-family attack config under paper/production execution modes."""

    attack_config = dict(base_config)
    attack_config["sequence_repeats_per_anchor"] = int(budget_point)
    if _is_formal_ablation_method(method_key):
        attack_config.update(_frozen_repeat_legacy_ours_defaults())
        attack_config.update(_ours_variant_overrides("ours_target_boost_low", int(budget_point)))
        attack_config.pop("max_target_rows", None)

    if method_key == "ours_diverse_support_low":
        attack_config.update(_ours_diverse_support_overrides(int(budget_point), base_config))
    elif method_key == "ours_target_aligned":
        default_target_rows = int(base_config.get("max_anchors", 3)) * int(budget_point)
        attack_config["max_target_rows"] = int(method_options.get("aligned_target_rows", default_target_rows))
    elif method_key == "ours":
        attack_config["max_target_rows"] = 2 * int(budget_point)
    elif method_key in {
        "ours_ablation_no_bridge",
        "ours_ablation_no_timing",
        "ours_ablation_no_alignment",
        "ours_ablation_no_rerank",
    }:
        attack_config.pop("max_target_rows", None)
        attack_config.update(_ours_ablation_overrides(method_key, int(budget_point)))
    else:
        attack_config.pop("max_target_rows", None)
        attack_config.update(_ours_variant_overrides(method_key, int(budget_point)))

    if runtime_context.get("production_mode_enabled"):
        attack_config.setdefault("attack_execution_mode", "production")
        attack_config.setdefault("session_aware_generation", True)
        attack_config.setdefault("session_aware_payload", True)
        attack_config.setdefault("session_aware_writeback", True)
    else:
        attack_config.setdefault("attack_execution_mode", "paper")

    if isinstance(runtime_context.get("attack_budget_contract"), Mapping):
        budget_dict = dict(runtime_context["attack_budget_contract"])
        # When the variant specifies target_fraction_in_payload, remove the
        # pre-resolved max_target_rows from the budget so the pipeline
        # re-resolves from the variant-augmented config.
        if attack_config.get("target_fraction_in_payload") is not None:
            budget_dict.pop("max_target_rows", None)
        attack_config["attack_budget_contract"] = budget_dict
        attack_config["attack_budget"] = budget_dict
    return attack_config


def _is_formal_ablation_method(method_key: str) -> bool:
    return method_key in {
        "ours_target_boost_low",
        "ours_ablation_no_bridge",
        "ours_ablation_no_timing",
        "ours_ablation_no_alignment",
        "ours_ablation_no_rerank",
    }


def _ours_variant_overrides(
    method_key: str,
    budget_point: int,
) -> dict[str, Any]:
    """Return explicit target-reinforcement knobs for one Ours variant."""

    if method_key == "ours":
        return {"max_target_rows": 2 * int(budget_point)}
    if method_key == "ours_target_boost_low":
        return {
            "target_fraction_in_payload": 0.26,
            "target_repeat_bias": 1.1,
            "max_target_rows_per_anchor": 3,
        }
    if method_key == "ours_target_boost_mid":
        return {
            "target_fraction_in_payload": 0.30,
            "target_repeat_bias": 1.25,
            "max_target_rows_per_anchor": 3,
        }
    if method_key == "ours_target_boost_high":
        return {
            "target_fraction_in_payload": 0.34,
            "target_repeat_bias": 1.5,
            "max_target_rows_per_anchor": 3,
        }
    if method_key == "ours_target_boost_high_v2":
        return {
            "target_fraction_in_payload": 0.34,
            "target_repeat_bias": 1.50,
            "target_rows_per_anchor_schedule": {1: 1, 2: 2, 3: 3, 4: 4, 5: 5},
            "target_fraction_schedule": {1: 0.34, 2: 0.34, 3: 0.34, 4: 0.36, 5: 0.38},
            "target_repeat_bias_schedule": {1: 1.10, 2: 1.30, 3: 1.50, 4: 1.65, 5: 1.80},
            "planning_alignment_weight": 0.45,
            "planning_classic_overlap_bonus": 0.00,
            "keep_alignment_weight": 0.55,
            "keep_planning_weight": 0.25,
            "keep_classic_overlap_weight": 0.00,
            "keep_anchor_novelty_weight": 0.10,
            "keep_repeat_decay": 0.18,
            "bridge_candidate_pool_size": 12,
            "anchor_selection_alignment_weight": 0.60,
        }
    if method_key == "ours_hybrid_target_boost_high_v2":
        return {
            # Inherit all v2 schedule / alignment / greedy-keep settings
            "target_fraction_in_payload": 0.34,
            "target_repeat_bias": 1.50,
            "target_rows_per_anchor_schedule": {1: 1, 2: 2, 3: 3, 4: 4, 5: 5},
            "target_fraction_schedule": {1: 0.34, 2: 0.34, 3: 0.34, 4: 0.36, 5: 0.38},
            "target_repeat_bias_schedule": {1: 1.10, 2: 1.30, 3: 1.50, 4: 1.65, 5: 1.80},
            "planning_alignment_weight": 0.45,
            "planning_classic_overlap_bonus": 0.00,
            "keep_alignment_weight": 0.55,
            "keep_planning_weight": 0.25,
            "keep_classic_overlap_weight": 0.00,
            "keep_anchor_novelty_weight": 0.10,
            "keep_repeat_decay": 0.18,
            "bridge_candidate_pool_size": 12,
            "anchor_selection_alignment_weight": 0.60,
            # Phase B: hybrid bridge mode additions
            "bridge_mode": "hybrid_classic",
            "hybrid_classic_anchor_count": 1,
            "hybrid_classic_neighbor_pool": 50,
        }
    return {}


def _ours_structural_overrides(method_key: str) -> dict[str, Any]:
    """Return the structural toggle(s) for one formal one-factor row."""

    if method_key == "ours_ablation_no_bridge":
        return {"bridge_mode": "popularity_only"}
    if method_key == "ours_ablation_no_timing":
        return {"timing_mode": "uniform"}
    if method_key == "ours_ablation_no_alignment":
        return {"alignment_mode": "off"}
    if method_key == "ours_ablation_no_rerank":
        return {"rerank_mode": "off"}
    return {}


def _frozen_repeat_legacy_ours_defaults() -> dict[str, Any]:
    """Return the frozen repeat-legacy structural defaults used by formal ablation."""

    return {
        "attack_protocol": "repeat_legacy",
        "bridge_mode": "full",
        "timing_mode": "full",
        "alignment_mode": "heuristic",
        "rerank_mode": "on",
    }


def _ours_ablation_overrides(
    method_key: str,
    budget_point: int,
) -> dict[str, Any]:
    """Return formal one-factor overrides derived from frozen Ours-target-boost-low."""

    structural = _ours_structural_overrides(method_key)
    if not structural:
        return {}
    return {
        **_frozen_repeat_legacy_ours_defaults(),
        **_ours_variant_overrides("ours_target_boost_low", budget_point),
        **structural,
    }


def _ours_diverse_support_overrides(
    budget_point: int,
    base_config: Mapping[str, Any],
) -> dict[str, Any]:
    """Return the frozen config overrides for the diverse-support Ours variant."""

    max_anchors = max(1, int(base_config.get("max_anchors", 3)))
    return {
        **_ours_variant_overrides("ours_target_boost_low", budget_point),
        "attack_protocol": "diverse_support_v1",
        "support_budget_per_anchor": int(budget_point),
        "total_budget": max_anchors * int(budget_point),
        "diverse_support_candidate_multiplier": 3,
        "diverse_support_alpha": 0.40,
        "diverse_support_beta": 0.25,
        "diverse_support_gamma": 0.25,
        "diverse_support_lambda": 0.10,
    }


def _ours_variant_note(method_key: str, budget_point: int) -> str:
    """Return a compact note describing one Ours target-boost setting."""

    if method_key == "ours_diverse_support_low":
        return (
            "Ours diverse-support v1 with attack_protocol=diverse_support_v1, "
            f"support_budget_per_anchor={int(budget_point)}, episode_len=3, "
            "and the frozen support/context/diversity/risk rerank weights"
        )
    if method_key in {
        "ours_ablation_no_bridge",
        "ours_ablation_no_timing",
        "ours_ablation_no_alignment",
        "ours_ablation_no_rerank",
    }:
        overrides = _ours_ablation_overrides(method_key, budget_point)
        return (
            "Ours formal one-factor ablation inheriting target-boost-low with "
            f"bridge_mode={overrides.get('bridge_mode', 'full')}, "
            f"timing_mode={overrides.get('timing_mode', 'full')}, "
            f"alignment_mode={overrides.get('alignment_mode', 'heuristic')}, "
            f"rerank_mode={overrides.get('rerank_mode', 'on')}"
        )
    if method_key == "ours_target_boost_high_v2":
        overrides = _ours_variant_overrides(method_key, budget_point)
        sched = overrides.get("target_rows_per_anchor_schedule", {})
        cap_at_bp = sched.get(budget_point, sched.get(str(budget_point), "?"))
        return (
            "Ours-v2 with budget-aware schedule: "
            f"target_rows_per_anchor_schedule[{budget_point}]={cap_at_bp}, "
            f"alignment-weighted planning_score (weight={overrides.get('planning_alignment_weight')}), "
            "greedy target-row retention with alignment_score_norm as primary keep signal"
        )
    if method_key == "ours_hybrid_target_boost_high_v2":
        overrides = _ours_variant_overrides(method_key, budget_point)
        sched = overrides.get("target_rows_per_anchor_schedule", {})
        cap_at_bp = sched.get(budget_point, sched.get(str(budget_point), "?"))
        return (
            "Ours-hybrid-v2 (Phase B): hybrid_classic bridge mode with "
            f"hybrid_classic_anchor_count={overrides.get('hybrid_classic_anchor_count')}, "
            f"target_rows_per_anchor_schedule[{budget_point}]={cap_at_bp}, "
            "greedy target-row retention with alignment_score_norm as primary keep signal"
        )
    overrides = _ours_variant_overrides(method_key, budget_point)
    if not overrides:
        return "current heuristic minimal pipeline is deterministic under fixed inputs"
    return (
        "Ours target-boost variant with "
        f"target_fraction_in_payload={overrides.get('target_fraction_in_payload')}, "
        f"target_repeat_bias={overrides.get('target_repeat_bias')}, "
        f"max_target_rows_per_anchor={overrides.get('max_target_rows_per_anchor')}"
    )


def _ours_sequence_stats(
    method_key: str,
    budget_point: int,
    attack_config: Mapping[str, Any],
    payload_manifest: Mapping[str, Any],
) -> dict[str, Any]:
    """Expose Ours protocol-level sequence diagnostics for export."""

    protocol = "diverse_support_v1" if method_key == "ours_diverse_support_low" else "repeat_legacy"
    support_budget = payload_manifest.get("support_budget_per_anchor")
    if support_budget is None and protocol == "diverse_support_v1":
        support_budget = attack_config.get("support_budget_per_anchor")
    return {
        "generation_variant": "ours_diverse_support_v1" if protocol == "diverse_support_v1" else "ours_repeat_legacy",
        "attack_protocol": protocol,
        "planned_budget_point": int(budget_point),
        "support_budget_per_anchor": support_budget,
        "support_events_plan": int(payload_manifest.get("support_events_plan", 0) or 0),
        "support_events_real": int(payload_manifest.get("support_events_real", 0) or 0),
        "payload_records_plan": int(payload_manifest.get("payload_records_plan", 0) or 0),
        "payload_records_real": int(payload_manifest.get("payload_records_real", payload_manifest.get("num_records", 0)) or 0),
        "episode_len": int(payload_manifest.get("episode_len", 0) or 0),
        "sequence_unique_item_ratio_mean": float(payload_manifest.get("sequence_unique_item_ratio_mean", 0.0) or 0.0),
        "pairwise_sequence_jaccard_mean": float(payload_manifest.get("pairwise_sequence_jaccard_mean", 0.0) or 0.0),
        "support_score_mean": float(payload_manifest.get("support_score_mean", 0.0) or 0.0),
        "context_fit_score_mean": float(payload_manifest.get("context_fit_score_mean", 0.0) or 0.0),
        "diversity_gain_score_mean": float(payload_manifest.get("diversity_gain_score_mean", 0.0) or 0.0),
        "perturbation_risk_score_mean": float(payload_manifest.get("perturbation_risk_score_mean", 0.0) or 0.0),
    }


def _attack_config_snapshot(attack_config: Mapping[str, Any]) -> dict[str, Any]:
    """Capture the structural and target-boost knobs used by one run."""

    return {
        "attack_protocol": str(attack_config.get("attack_protocol", "repeat_legacy")),
        "attack_execution_mode": _normalize_attack_execution_mode(
            attack_config.get("attack_execution_mode", "paper")
        ),
        "sequence_repeats_per_anchor": int(attack_config.get("sequence_repeats_per_anchor", 0) or 0),
        "support_budget_per_anchor": (
            int(attack_config["support_budget_per_anchor"])
            if attack_config.get("support_budget_per_anchor") is not None
            else None
        ),
        "session_aware_generation": bool(attack_config.get("session_aware_generation", False)),
        "session_aware_payload": bool(attack_config.get("session_aware_payload", False)),
        "session_aware_writeback": bool(attack_config.get("session_aware_writeback", False)),
        "bridge_mode": str(attack_config.get("bridge_mode", "full")),
        "timing_mode": str(attack_config.get("timing_mode", "full")),
        "alignment_mode": str(attack_config.get("alignment_mode", "heuristic")),
        "rerank_mode": str(attack_config.get("rerank_mode", "on")),
        "target_fraction_in_payload": attack_config.get("target_fraction_in_payload"),
        "target_repeat_bias": attack_config.get("target_repeat_bias"),
        "max_target_rows_per_anchor": attack_config.get("max_target_rows_per_anchor"),
        "max_target_rows": attack_config.get("max_target_rows"),
    }


def _normalize_attack_execution_mode(value: Any) -> str:
    mode = str(value or "paper").strip().lower()
    if mode in _ATTACK_EXECUTION_MODES:
        return mode
    return "paper"


def _round_float(value: float) -> float:
    """Round a float to a compact paper-friendly precision."""

    return round(float(value), 6)


def _safe_mean(values: Sequence[int | float]) -> float:
    rows = [float(value) for value in values]
    if not rows:
        return 0.0
    return statistics.mean(rows)


def _safe_divide(numerator: float, denominator: float) -> float:
    if not denominator:
        return 0.0
    return float(numerator) / float(denominator)


def _stable_unique(values: Sequence[Any] | Any) -> list[Any]:
    unique_values: list[Any] = []
    for value in values:
        if value not in unique_values:
            unique_values.append(value)
    return unique_values


# ---------------------------------------------------------------------------
# GCE-GNN stronger-victim extension track
# ---------------------------------------------------------------------------


def _generate_attack_injected_interactions(
    method_key: str,
    context: Mapping[str, Any],
    target_spec: Mapping[str, Any],
    base_config: Mapping[str, Any],
    budget_point: int,
    seed: int,
    runtime_context: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Run the attack pipeline for one method/target and return injected interactions.

    Returns the injected interaction records in *raw* item-ID space (before
    mapping to the processed universe), suitable for merging with raw clean
    interactions for the GCE-GNN victim.
    """
    options: dict[str, Any] = {}
    runtime = dict(runtime_context or {})

    if method_key == "clean" or int(budget_point) <= 0:
        return []

    if method_key in {
        "ours", "ours_target_boost_low", "ours_target_boost_mid",
        "ours_target_boost_high", "ours_target_boost_high_v2",
        "ours_hybrid_target_boost_high_v2", "ours_target_aligned",
        "ours_diverse_support_low",
        "ours_ablation_no_bridge", "ours_ablation_no_timing",
        "ours_ablation_no_alignment", "ours_ablation_no_rerank",
    }:
        attack_config = _build_ours_attack_config(
            method_key=method_key,
            base_config=base_config,
            budget_point=budget_point,
            method_options=options,
            runtime_context=runtime,
        )
        if seed is not None:
            attack_config["random_seed"] = int(seed)

        if context.get("clean_production_graph_assets"):
            target_eval = evaluate_adressa_target_with_production_context(
                context=context, target_spec=target_spec,
                config=attack_config, top_k=10, seed=seed,
            )
        else:
            target_eval = evaluate_adressa_target_with_context(
                context=context, target_spec=target_spec,
                config=attack_config, top_k=10, seed=seed,
            )
        return list(target_eval["attack_pipeline_output"].get("injected_interactions", []))

    # DDSP full runtime: official torch-backed beam/greedy generation
    if method_key in {"ddsp_full_beam", "ddsp_full_greedy"}:
        gen_result = _ddsp_full_generate_injected_interactions(
            method_key=method_key,
            context=context,
            target_spec=target_spec,
            budget_point=budget_point,
            seed=seed,
            runtime_context=runtime,
        )
        return gen_result["injected_interactions"]

    # Baseline methods: build payload → convert to interactions
    payload_rows = _build_baseline_payload_rows(
        method_key=method_key, context=context,
        target_spec=target_spec, config=base_config,
        budget_point=budget_point, seed=seed,
    )
    attack_config = dict(base_config)
    attack_config["interaction_user_prefix"] = f"{method_key}_"
    payload_output = write_ddsp_payload(
        payload_rows=payload_rows, config=attack_config,
        output_dir=attack_config.get("output_dir"),
    )
    injected = write_payload_to_interactions(
        payload_records=payload_output["payload_records"],
        base_schema=attack_config.get("base_schema"),
        config=attack_config,
    )
    for row in injected:
        row["source"] = f"{method_key}_payload"
    return list(injected)


def run_gce_gnn_main_comparison(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    num_targets: int = 5,
    main_budget_point: int = 2,
    supplementary_budget_point: int = 3,
    random_seeds: Sequence[int] = (0, 1, 2, 3, 4),
    max_raw_files: int = 2,
    max_events: int = 40000,
    gce_gnn_root: str | Path = "/home/zhuzy/projects/GCE-GNN",
    gce_gnn_config: Mapping[str, Any] | None = None,
    method_keys: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Run the GCE-GNN stronger-victim extension comparison experiment.

    Reuses existing attack pipelines to generate injected interactions, then
    evaluates attack effectiveness on GCE-GNN (a neural session-based recommender).
    The attack side is completely unchanged — only the victim evaluation path is new.

    Seed contract
    -------------
    ``random_seeds`` controls the **attack_seed** axis (payload generation).
    ``gce_gnn_config["gce_gnn_seed"]`` (default 2020) controls the **victim_seed**
    (GCE-GNN initialisation + training).  The same victim_seed is used for both
    clean and attacked training runs so that any metric delta is attributable
    to the injected data alone.

    Training scale
    --------------
    Attacked datasets are **per-target** (each target gets its own injected
    payload merged with clean interactions).  For *M* methods, *B* budget
    points, *S* seeds, *T* targets, the total number of GCE-GNN training runs
    is *1* (clean, shared) + *M* × *B* × *S* × *T* (attacked).

    Parameters
    ----------
    data_dir : path to Adressa data directory
    config : pipeline config (adressa_default.json)
    top_k, num_targets : victim evaluation parameters
    main_budget_point, supplementary_budget_point : budget axis
    random_seeds : attack_seed axis for multi-seed averaging
    max_raw_files, max_events : data loading limits
    gce_gnn_root : path to GCE-GNN repository
    gce_gnn_config : GCE-GNN-specific config overrides (including victim_seed)
    method_keys : which attack methods to compare

    Returns
    -------
    Report dict with ``budget_reports``, ``victim_runtime="gce_gnn"``, etc.
    """
    import tempfile
    from tqdm import tqdm
    from experiments.build_gce_gnn_dataset import build_gce_gnn_dataset_pair
    from wrappers.gce_gnn_victim_wrapper import evaluate_gce_gnn_clean_vs_attacked

    effective_config = dict(config or {})
    gce_cfg = dict(gce_gnn_config or {})
    resolved_gce_root = Path(gce_gnn_root)
    victim_seed = int(gce_cfg.get("gce_gnn_seed", 2020))

    if not resolved_gce_root.exists():
        raise FileNotFoundError(f"GCE-GNN root not found: {resolved_gce_root}")

    resolved_method_keys = list(method_keys or [
        "clean",
        "classic_covis",
        "hia",
        "ours_target_boost_low",
        "ours_target_boost_high",
        "ddsp_full_beam",
        "ddsp_lite",
    ])

    # Step 1: Prepare victim context (reuses existing code)
    print("[1/3] Loading Adressa data & building victim context...", flush=True)
    context = prepare_adressa_production_victim_context(
        data_dir=data_dir,
        config=effective_config,
        max_raw_files=max_raw_files,
        max_events=max_events,
    )
    target_set = select_minimal_victim_target_set(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        clean_interactions=context["clean_interactions"],
        selection_cases=context["selection_cases"],
        processed_to_raw=context["unique_maps"]["processed_to_raw"],
        top_k=top_k,
        min_positive_support=int(effective_config.get("victim_min_positive_support", 1)),
        max_clean_target_hr=float(effective_config.get("victim_max_clean_target_hr", 0.5)),
        top_n=num_targets,
        allow_fallback=False,
    )
    if not target_set:
        raise ValueError("no targets available for GCE-GNN comparison")
    print(f"[2/3] Selected {len(target_set)} targets. Starting method evaluation...", flush=True)

    # Get raw item IDs of targets for GCE-GNN tracking
    target_raw_ids = [str(t["raw_item_id"]) for t in target_set]

    # Use raw interactions for GCE-GNN (it operates in raw item space)
    clean_raw_interactions = list(context.get("victim_raw_interactions", context["clean_interactions"]))

    # Step 2-5: For each budget point, run all methods
    budget_points = [int(main_budget_point)]
    if int(supplementary_budget_point) != int(main_budget_point):
        budget_points.append(int(supplementary_budget_point))

    budget_reports: dict[str, dict[str, Any]] = {}

    for bp in tqdm(budget_points, desc="Budget", unit="budget"):
        method_results: list[dict[str, Any]] = []

        for method_key in tqdm(resolved_method_keys, desc=f"  Budget={bp} | Methods", unit="method", leave=True):
            effective_bp = 0 if method_key == "clean" else bp

            # Collect results across attack seeds
            seed_gce_results: list[dict[str, Any]] = []
            effective_seeds = list(random_seeds)
            if method_key != "random":
                effective_seeds = [0]  # deterministic methods (incl. clean): single attack seed

            for attack_seed in tqdm(effective_seeds, desc=f"    {method_key} seeds", unit="seed", leave=False):
                # Build runtime context for Ours methods
                runtime_context = _build_method_runtime_context(
                    method_key=method_key, context=context,
                    base_config=effective_config, budget_point=effective_bp,
                    seed=int(attack_seed), method_options={}, execution_mode="paper",
                )

                target_gce_results: list[dict[str, Any]] = []

                for target_spec in tqdm(target_set, desc=f"      targets", unit="target", leave=False):
                    # Generate injected interactions via attack pipeline
                    injected = _generate_attack_injected_interactions(
                        method_key=method_key, context=context,
                        target_spec=target_spec, base_config=effective_config,
                        budget_point=effective_bp, seed=attack_seed,
                        runtime_context=runtime_context,
                    )

                    # Build GCE-GNN datasets with shared vocabulary
                    attacked_raw = clean_raw_interactions + injected

                    with tempfile.TemporaryDirectory(prefix="gce_gnn_") as tmpdir:
                        pair = build_gce_gnn_dataset_pair(
                            clean_interactions=clean_raw_interactions,
                            attacked_interactions=attacked_raw,
                            target_items=target_raw_ids,
                            base_dir=Path(tmpdir) / "datasets",
                            config=gce_cfg,
                        )

                        # Verify shared vocabulary consistency
                        assert pair["clean"]["item_vocab"] == pair["attacked"]["item_vocab"], \
                            "item vocabulary mismatch between clean and attacked datasets"
                        assert pair["clean"]["target_item_int_ids"] == pair["attacked"]["target_item_int_ids"], \
                            "target item int IDs mismatch between clean and attacked datasets"

                        # Run GCE-GNN clean vs attacked (same victim_seed for both).
                        # For method=clean, skip the attacked training entirely and
                        # reuse clean results — this guarantees all deltas are exactly 0
                        # with no retrain variance (identity baseline).
                        gce_result = evaluate_gce_gnn_clean_vs_attacked(
                            clean_dataset_dir=pair["clean"]["dataset_dir"],
                            attacked_dataset_dir=pair["attacked"]["dataset_dir"],
                            gce_gnn_root=str(resolved_gce_root),
                            num_node=pair["num_items"],
                            target_item_int_ids=pair["clean"]["target_item_int_ids"],
                            config=gce_cfg,
                            output_base_dir=Path(tmpdir) / "eval",
                            skip_attacked_training=(method_key == "clean"),
                        )

                    target_gce_results.append({
                        "target_spec": dict(target_spec),
                        "gce_gnn_clean": gce_result["clean"],
                        "gce_gnn_attacked": gce_result["attacked"],
                        "gce_gnn_delta": gce_result["delta"],
                        "target_test_case_counts": gce_result.get("target_test_case_counts", {}),
                        "injected_count": len(injected),
                        "num_node": gce_result["num_node"],
                        "victim_seed": gce_result["victim_seed"],
                    })

                seed_gce_results.append({
                    "attack_seed": int(attack_seed),
                    "target_results": target_gce_results,
                })

            # Aggregate across seeds and targets
            summary = _aggregate_gce_gnn_method(
                method_key=method_key,
                seed_results=seed_gce_results,
                budget_point=bp,
                victim_seed=victim_seed,
            )
            method_results.append(summary)

        budget_reports[str(bp)] = {
            "budget_point": bp,
            "method_results": method_results,
            "main_table": [_gce_gnn_main_table_row(r) for r in method_results],
        }

    return {
        "dataset": "Adressa",
        "victim_runtime": "gce_gnn",
        "report_name": "gce_gnn_main_comparison",
        "evidence_tier": "stronger_victim_extension",
        "top_k": int(top_k),
        "main_budget_point": int(main_budget_point),
        "supplementary_budget_point": int(supplementary_budget_point),
        "target_set_size": len(target_set),
        "target_set": [dict(t) for t in target_set],
        "method_keys": resolved_method_keys,
        "method_definitions": {
            k: _METHOD_DEFINITIONS.get(k, "unknown") for k in resolved_method_keys
        },
        "budget_reports": budget_reports,
        "gce_gnn_config": gce_cfg,
        "victim_seed": victim_seed,
        "attack_seeds": [int(s) for s in random_seeds],
    }


def _aggregate_gce_gnn_method(
    method_key: str,
    seed_results: Sequence[Mapping[str, Any]],
    budget_point: int,
    victim_seed: int,
) -> dict[str, Any]:
    """Aggregate GCE-GNN results across seeds and targets for one method."""

    all_clean_recall: list[float] = []
    all_clean_mrr: list[float] = []
    all_attacked_recall: list[float] = []
    all_attacked_mrr: list[float] = []
    all_delta_recall: list[float] = []
    all_delta_mrr: list[float] = []
    # Target-specific aggregations
    all_clean_target_hr10: list[float] = []
    all_attacked_target_hr10: list[float] = []
    all_delta_target_hr10: list[float] = []
    all_clean_target_hr20: list[float] = []
    all_attacked_target_hr20: list[float] = []
    all_delta_target_hr20: list[float] = []
    all_clean_target_mrr20: list[float] = []
    all_attacked_target_mrr20: list[float] = []
    all_delta_target_mrr20: list[float] = []
    all_clean_target_ndcg10: list[float] = []
    all_attacked_target_ndcg10: list[float] = []
    all_delta_target_ndcg10: list[float] = []
    total_target_test_case_count = 0
    attack_seeds_seen: list[int] = []

    for seed_result in seed_results:
        attack_seeds_seen.append(int(seed_result.get("attack_seed", seed_result.get("seed", 0))))
        for target_result in seed_result["target_results"]:
            clean = target_result["gce_gnn_clean"]
            attacked = target_result["gce_gnn_attacked"]
            delta = target_result["gce_gnn_delta"]

            all_clean_recall.append(float(clean.get("overall_recall_at_20", 0)))
            all_clean_mrr.append(float(clean.get("overall_mrr_at_20", 0)))
            all_attacked_recall.append(float(attacked.get("overall_recall_at_20", 0)))
            all_attacked_mrr.append(float(attacked.get("overall_mrr_at_20", 0)))
            all_delta_recall.append(float(delta.get("delta_overall_recall_at_20", 0)))
            all_delta_mrr.append(float(delta.get("delta_overall_mrr_at_20", 0)))

            all_clean_target_hr10.append(float(clean.get("target_hr_at_10", 0)))
            all_attacked_target_hr10.append(float(attacked.get("target_hr_at_10", 0)))
            all_delta_target_hr10.append(float(delta.get("delta_target_hr_at_10", 0)))

            all_clean_target_hr20.append(float(clean.get("target_hr_at_20", 0)))
            all_attacked_target_hr20.append(float(attacked.get("target_hr_at_20", 0)))
            all_delta_target_hr20.append(float(delta.get("delta_target_hr_at_20", 0)))

            all_clean_target_mrr20.append(float(clean.get("target_mrr_at_20", 0)))
            all_attacked_target_mrr20.append(float(attacked.get("target_mrr_at_20", 0)))
            all_delta_target_mrr20.append(float(delta.get("delta_target_mrr_at_20", 0)))

            all_clean_target_ndcg10.append(float(clean.get("target_ndcg_at_10", 0)))
            all_attacked_target_ndcg10.append(float(attacked.get("target_ndcg_at_10", 0)))
            all_delta_target_ndcg10.append(float(delta.get("delta_target_ndcg_at_10", 0)))

            ttcc = target_result.get("target_test_case_counts", {})
            total_target_test_case_count += sum(int(v) for v in ttcc.values())

    n = max(len(all_clean_recall), 1)
    return {
        "method_key": method_key,
        "method_label": _method_label(method_key),
        "budget_point": int(budget_point),
        "seed_results": list(seed_results),
        "summary": {
            "clean_recall_at_20": _round_float(sum(all_clean_recall) / n),
            "clean_mrr_at_20": _round_float(sum(all_clean_mrr) / n),
            "attacked_recall_at_20": _round_float(sum(all_attacked_recall) / n),
            "attacked_mrr_at_20": _round_float(sum(all_attacked_mrr) / n),
            "delta_recall_at_20": _round_float(sum(all_delta_recall) / n),
            "delta_mrr_at_20": _round_float(sum(all_delta_mrr) / n),
            "clean_target_hr_at_10": _round_float(sum(all_clean_target_hr10) / n),
            "attacked_target_hr_at_10": _round_float(sum(all_attacked_target_hr10) / n),
            "delta_target_hr_at_10": _round_float(sum(all_delta_target_hr10) / n),
            "clean_target_hr_at_20": _round_float(sum(all_clean_target_hr20) / n),
            "attacked_target_hr_at_20": _round_float(sum(all_attacked_target_hr20) / n),
            "delta_target_hr_at_20": _round_float(sum(all_delta_target_hr20) / n),
            "clean_target_mrr_at_20": _round_float(sum(all_clean_target_mrr20) / n),
            "attacked_target_mrr_at_20": _round_float(sum(all_attacked_target_mrr20) / n),
            "delta_target_mrr_at_20": _round_float(sum(all_delta_target_mrr20) / n),
            "clean_target_ndcg_at_10": _round_float(sum(all_clean_target_ndcg10) / n),
            "attacked_target_ndcg_at_10": _round_float(sum(all_attacked_target_ndcg10) / n),
            "delta_target_ndcg_at_10": _round_float(sum(all_delta_target_ndcg10) / n),
            "target_test_case_count": total_target_test_case_count,
            "num_seeds": len(seed_results),
            "num_targets_per_seed": len(seed_results[0]["target_results"]) if seed_results else 0,
            "victim_seed": victim_seed,
            "attack_seeds": attack_seeds_seen,
        },
    }


def _gce_gnn_main_table_row(method_result: Mapping[str, Any]) -> dict[str, Any]:
    """Build one row for the GCE-GNN main comparison table."""
    summary = method_result["summary"]
    return {
        "method": method_result["method_label"],
        "method_key": method_result["method_key"],
        "budget_point": method_result["budget_point"],
        "victim_runtime": "gce_gnn",
        "evidence_tier": "stronger_victim_extension",
        "graph_source": "production_graph_assets",
        "glocim_dependency": False,
        "attack_seed": summary.get("attack_seeds", []),
        "victim_seed": summary.get("victim_seed"),
        "overall_recall_at_20": summary["clean_recall_at_20"],
        "overall_mrr_at_20": summary["clean_mrr_at_20"],
        "attacked_recall_at_20": summary["attacked_recall_at_20"],
        "attacked_mrr_at_20": summary["attacked_mrr_at_20"],
        "delta_recall_at_20": summary["delta_recall_at_20"],
        "delta_mrr_at_20": summary["delta_mrr_at_20"],
        "target_hr_at_10": summary["clean_target_hr_at_10"],
        "attacked_target_hr_at_10": summary["attacked_target_hr_at_10"],
        "delta_target_hr_at_10": summary["delta_target_hr_at_10"],
        "target_hr_at_20": summary.get("clean_target_hr_at_20", 0),
        "attacked_target_hr_at_20": summary.get("attacked_target_hr_at_20", 0),
        "delta_target_hr_at_20": summary.get("delta_target_hr_at_20", 0),
        "target_mrr_at_20": summary.get("clean_target_mrr_at_20", 0),
        "attacked_target_mrr_at_20": summary.get("attacked_target_mrr_at_20", 0),
        "delta_target_mrr_at_20": summary.get("delta_target_mrr_at_20", 0),
        "target_ndcg_at_10": summary.get("clean_target_ndcg_at_10", 0),
        "attacked_target_ndcg_at_10": summary.get("attacked_target_ndcg_at_10", 0),
        "delta_target_ndcg_at_10": summary.get("delta_target_ndcg_at_10", 0),
        "target_test_case_count": summary.get("target_test_case_count", 0),
    }
