"""GLoCIM proxy gateway kept as supplementary/fallback victim block."""

from __future__ import annotations

import statistics
from pathlib import Path
from typing import Any, Mapping, Sequence

from adapters.glocim.wrappers.glocim_loader_wrapper import build_glocim_runtime_manifest
from adapters.glocim.wrappers.glocim_proxy_victim_wrapper import (
    evaluate_glocim_proxy_victim_baseline,
)
from interfaces.attack_contracts import resolve_victim_runtime_bundle
from wrappers.incremental_graph_update_wrapper import build_incremental_graph_asset_update
from wrappers import write_ddsp_payload, write_payload_to_interactions
from wrappers.baseline_attack_wrapper import (
    _build_baseline_payload_rows,
    _ours_variant_overrides,
)
from wrappers.victim_baseline_wrapper import (
    build_victim_graph_inputs,
    evaluate_adressa_target_with_context,
    map_interactions_to_processed_universe,
    prepare_adressa_victim_context,
    select_minimal_victim_target_set,
    summarize_graph_delta,
    summarize_stealth_metrics,
)

_DEFAULT_REPAIRED_OURS_CONFIG = {
    "sequence_repeats_per_anchor": 2,
    "target_fraction_in_payload": 0.26,
    "target_repeat_bias": 1.10,
    "max_target_rows_per_anchor": 3,
}

_CALIBRATED_GLOCIM_PROXY_CONFIG = {
    "max_context_items": 5,
    "num_neighbors": 6,
}

_STAGE2_METHOD_LABELS = {
    "clean": "Clean / budget=0",
    "classic_covis": "Classic co-visitation injection",
    "ours": "Ours-current",
    "ours_target_boost_low": "Ours (repaired default)",
    "ours_target_boost_mid": "Ours-target-boost-mid",
    "ours_target_boost_high": "Ours-target-boost-high",
    "ours_target_boost_low_aligned": "Ours (repaired default, same-target_rows)",
}


def evaluate_glocim_gateway_on_graphs(
    clean_graph_inputs: Mapping[str, Any],
    attacked_graph_inputs: Mapping[str, Any],
    evaluation_cases: Sequence[Mapping[str, Any]],
    candidate_universe: Sequence[str],
    target_item: str,
    top_k: int = 10,
    config: Mapping[str, Any] | None = None,
    clean_graph_assets: Mapping[str, Any] | None = None,
    attacked_graph_assets: Mapping[str, Any] | None = None,
    graph_asset_source: str = "proxy_graph_inputs",
) -> dict[str, Any]:
    """Evaluate one clean/attacked graph pair with the stage-1 GLoCIM path.

    Stage 1 intentionally uses the extracted `glocim_proxy_victim` route.
    The direct GLORY runtime path remains deferred because it still depends on
    upstream runtime/bootstrap availability.
    """

    metrics = evaluate_glocim_proxy_victim_baseline(
        clean_graph_inputs=clean_graph_inputs,
        attacked_graph_inputs=attacked_graph_inputs,
        evaluation_cases=evaluation_cases,
        candidate_universe=candidate_universe,
        target_item=str(target_item),
        top_k=int(top_k),
        config=config,
        clean_graph_assets=clean_graph_assets,
        attacked_graph_assets=attacked_graph_assets,
    )
    return {
        "victim_name": "glocim_proxy_victim",
        "path_type": "proxy",
        "graph_asset_source": str(graph_asset_source),
        "gateway_role": "supplementary_proxy_only",
        "metrics": metrics,
    }


def run_adressa_glocim_proxy_supplementary_block(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    num_targets: int = 1,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
    seed: int | None = 0,
    include_runtime_manifest: bool = False,
    glocim_root: str | Path | None = None,
    glocim_config_name: str = "small",
    glocim_dataset_name: str | None = None,
    graph_asset_source: str = "auto",
) -> dict[str, Any]:
    """Explicit supplementary proxy block wrapper.

    Production primary path should use:
    `pipelines.production_attack_pipeline.run_production_attack_pipeline`.
    """

    report = run_adressa_glocim_stage1_evaluation(
        data_dir=data_dir,
        config=config,
        top_k=top_k,
        num_targets=num_targets,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
        seed=seed,
        include_runtime_manifest=include_runtime_manifest,
        glocim_root=glocim_root,
        glocim_config_name=glocim_config_name,
        glocim_dataset_name=glocim_dataset_name,
        graph_asset_source=graph_asset_source,
    )
    report["gateway_role"] = "supplementary_proxy_only"
    return report


def run_adressa_glocim_stage1_evaluation(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    num_targets: int = 1,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
    seed: int | None = 0,
    include_runtime_manifest: bool = False,
    glocim_root: str | Path | None = None,
    glocim_config_name: str = "small",
    glocim_dataset_name: str | None = None,
    graph_asset_source: str = "auto",
) -> dict[str, Any]:
    """Run the legacy proxy-only supplementary GLoCIM block on Adressa.

    The gateway reuses the current project for:
    - Adressa raw/processsed alignment
    - uniquely-matched victim item universe filtering
    - current target selection protocol
    - current repaired Ours attack path
    - current clean/attacked graph-input construction

    It only swaps the victim-side scorer to the extracted GLoCIM proxy path.
    """

    effective_config = _build_stage1_config(config)
    context = prepare_adressa_victim_context(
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
        top_n=max(1, int(num_targets)),
        allow_fallback=max(1, int(num_targets)) == 1,
    )

    resolved_graph_asset_source = _resolve_graph_asset_source(
        graph_asset_source=graph_asset_source,
        config=effective_config,
    )
    use_production_assets = resolved_graph_asset_source == "production_graph_assets"
    clean_asset_bundle = None
    if use_production_assets:
        clean_asset_bundle = build_incremental_graph_asset_update(
            base_interactions=context["clean_graph_bundle"]["merged_interactions"],
            attacked_interactions=context["clean_graph_bundle"]["merged_interactions"],
            config=effective_config,
        )["clean_graph_assets"]

    target_results: list[dict[str, Any]] = []
    for target_spec in target_set:
        target_eval = evaluate_adressa_target_with_context(
            context=context,
            target_spec=target_spec,
            config=effective_config,
            top_k=top_k,
            seed=seed,
        )
        attacked_asset_bundle = None
        incremental_asset_manifest = None
        if use_production_assets:
            asset_update_bundle = build_incremental_graph_asset_update(
                base_interactions=context["clean_graph_bundle"]["merged_interactions"],
                attacked_interactions=target_eval["attacked_graph_bundle"]["merged_interactions"],
                config=effective_config,
            )
            attacked_asset_bundle = asset_update_bundle["attacked_graph_assets"]
            incremental_asset_manifest = dict(asset_update_bundle["incremental_update_manifest"])
        gateway_eval = evaluate_glocim_gateway_on_graphs(
            clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
            attacked_graph_inputs=target_eval["attacked_graph_bundle"]["graph_inputs"],
            evaluation_cases=context["evaluation_cases"],
            candidate_universe=context["candidate_universe"],
            target_item=str(target_spec["processed_item_id"]),
            top_k=top_k,
            config=effective_config,
            clean_graph_assets=clean_asset_bundle,
            attacked_graph_assets=attacked_asset_bundle,
            graph_asset_source=resolved_graph_asset_source,
        )
        target_results.append(
            {
                "target_spec": dict(target_spec),
                "clean": dict(gateway_eval["metrics"]["clean"]),
                "attacked": dict(gateway_eval["metrics"]["attacked"]),
                "delta": dict(gateway_eval["metrics"]["delta"]),
                "comparison": dict(gateway_eval["metrics"].get("comparison", {})),
                "payload_manifest": dict(target_eval["attack_pipeline_output"]["payload_manifest"]),
                "graph_delta": dict(target_eval["graph_delta"]),
                "injected_mapping_manifest": dict(target_eval["injected_mapping_manifest"]),
                "attacked_graph_manifest": dict(
                    target_eval["attacked_graph_bundle"]["graph_inputs"]["graph_builder_manifest"]
                ),
                "clean_graph_asset_manifest": (
                    dict(clean_asset_bundle["graph_asset_manifest"])
                    if clean_asset_bundle is not None
                    else None
                ),
                "attacked_graph_asset_manifest": (
                    dict(attacked_asset_bundle["graph_asset_manifest"])
                    if attacked_asset_bundle is not None
                    else None
                ),
                "incremental_graph_asset_manifest": incremental_asset_manifest,
            }
        )

    runtime_manifest = None
    runtime_bundle = None
    if include_runtime_manifest:
        runtime_manifest = build_glocim_runtime_manifest(
            glocim_root=glocim_root,
            config_name=glocim_config_name,
            dataset_name=glocim_dataset_name,
        )
        runtime_bundle = resolve_victim_runtime_bundle(runtime_manifest=runtime_manifest)

    summary = _summarize_target_rows(target_results)
    max_dropped = max(
        int(row["injected_mapping_manifest"].get("dropped_records", 0) or 0)
        for row in target_results
    ) if target_results else 0

    return {
        "victim_name": "glocim_proxy_victim",
        "gateway_name": "glocim_stage1_gateway",
        "path_type": "proxy",
        "gateway_role": "supplementary_proxy_only",
        "production_primary_entrypoint": "pipelines.production_attack_pipeline.run_production_attack_pipeline",
        "dataset": "Adressa",
        "top_k": int(top_k),
        "target_protocol": {
            "selection_rule": "current_top_n_target_protocol",
            "requested_num_targets": int(num_targets),
            "evaluated_num_targets": len(target_results),
            "note": (
                "num_targets=1 still uses the same current target protocol and simply "
                "keeps the top-1 strongest target under that rule; single-target "
                "smoke mode allows the existing fallback if no threshold-qualified "
                "item remains"
            ),
        },
        "default_attack_method": "Ours-target-boost-low",
        "attack_config_manifest": {
            "attack_protocol": str(effective_config.get("attack_protocol", "repeat_legacy")),
            "sequence_repeats_per_anchor": int(effective_config.get("sequence_repeats_per_anchor", 0) or 0),
            "support_budget_per_anchor": (
                int(effective_config.get("support_budget_per_anchor", 0) or 0)
                if effective_config.get("support_budget_per_anchor") is not None
                else None
            ),
            "target_fraction_in_payload": float(effective_config.get("target_fraction_in_payload", 0.0) or 0.0),
            "target_repeat_bias": float(effective_config.get("target_repeat_bias", 0.0) or 0.0),
            "max_target_rows_per_anchor": int(effective_config.get("max_target_rows_per_anchor", 0) or 0),
        },
        "alignment_report": context["alignment_report"],
        "unique_mapping_manifest": context["unique_maps"]["mapping_manifest"],
        "candidate_universe_size": len(context["candidate_universe"]),
        "selection_split": context["selection_split"],
        "evaluation_split": context["evaluation_split"],
        "clean_graph_manifest": dict(context["clean_graph_bundle"]["graph_inputs"]["graph_builder_manifest"]),
        "clean_graph_asset_manifest": (
            dict(clean_asset_bundle["graph_asset_manifest"])
            if clean_asset_bundle is not None
            else None
        ),
        "graph_asset_source_manifest": {
            "graph_asset_source": resolved_graph_asset_source,
            "shared_asset_source_for_proxy_and_direct": bool(use_production_assets),
            "note": (
                "proxy graph-input views"
                if not use_production_assets
                else "production graph assets with incremental update manifests"
            ),
        },
        "target_set": [dict(row) for row in target_set],
        "target_results": target_results,
        "summary": summary,
        "safety_manifest": {
            "unresolved_items_excluded": True,
            "max_dropped_injected_records": max_dropped,
            "candidate_universe_limited_to_unique_processed_ids": True,
        },
        "runtime_manifest": runtime_manifest,
        "victim_runtime_bundle": runtime_bundle.to_dict() if runtime_bundle is not None else None,
    }


def run_adressa_glocim_stage2_fixedpoint_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    budget_point: int = 2,
    num_targets: int = 1,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
    seed: int = 0,
) -> dict[str, Any]:
    """Run the stage-2 fixed-point comparison for the GLoCIM proxy victim.

    Stage 2 keeps a very small comparison scope:

    - `Clean / budget=0`
    - `Classic co-visitation injection`
    - `Ours-target-boost-low`

    The default path is strongest-target only (`num_targets=1`). The gateway
    also supports `num_targets>1` so the same fixed-point protocol can be
    expanded to the current top-N target rule without changing the contract.
    """

    effective_config, context, target_set = _prepare_glocim_stage2_context_and_targets(
        data_dir=data_dir,
        config=config,
        top_k=top_k,
        num_targets=num_targets,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )

    method_specs = (
        {"method_key": "clean", "budget_point": 0},
        {"method_key": "classic_covis", "budget_point": int(budget_point)},
        {"method_key": "ours_target_boost_low", "budget_point": int(budget_point)},
    )
    method_results = _run_glocim_stage2_method_matrix(
        method_specs=method_specs,
        context=context,
        target_set=target_set,
        base_config=effective_config,
        top_k=top_k,
        seed=seed,
    )

    return {
        "dataset": "Adressa",
        "victim_name": "glocim_proxy_victim",
        "gateway_name": "glocim_stage2_fixedpoint",
        "path_type": "proxy",
        "budget_point": int(budget_point),
        "top_k": int(top_k),
        "default_ours_method_key": "ours_target_boost_low",
        "default_ours_method_label": "Ours-target-boost-low",
        "method_keys": [str(spec["method_key"]) for spec in method_specs],
        "target_protocol": {
            "mode": "strongest_target" if int(num_targets) == 1 else "top_n_target_set",
            "requested_num_targets": int(num_targets),
            "evaluated_num_targets": len(target_set),
            "selection_rule": "current_minimal_victim_target_protocol",
        },
        "alignment_report": context["alignment_report"],
        "unique_mapping_manifest": context["unique_maps"]["mapping_manifest"],
        "candidate_universe_size": len(context["candidate_universe"]),
        "clean_graph_manifest": dict(context["clean_graph_bundle"]["graph_inputs"]["graph_builder_manifest"]),
        "method_results": method_results,
        "main_table": [_stage2_main_table_row(row) for row in method_results],
        "realized_budget_table": [_stage2_budget_table_row(row) for row in method_results],
        "target_results_table": _stage2_target_results_rows(method_results),
        "comparison_summary": _stage2_comparison_summary(method_results),
        "safety_manifest": {
            "unresolved_items_excluded": True,
            "candidate_universe_limited_to_unique_processed_ids": True,
            "max_dropped_injected_records": max(
                int(row["summary"]["max_dropped_injected_records"]) for row in method_results
            ),
        },
    }


def run_adressa_glocim_calibrated_block_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    budget_point: int = 2,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = _CALIBRATED_GLOCIM_PROXY_CONFIG["max_context_items"],
    num_neighbors: int = _CALIBRATED_GLOCIM_PROXY_CONFIG["num_neighbors"],
    strongest_num_targets: int = 1,
    top5_num_targets: int = 5,
    seed: int = 0,
) -> dict[str, Any]:
    """Build the calibrated second-victim block on the GLoCIM proxy path.

    This report freezes a GLoCIM-specific proxy setting:

    - `max_context_items = 5`
    - `num_neighbors = 6`

    It is intentionally scoped to the second-victim block only. It does not
    replace the global project defaults for other victims.
    """

    calibrated_proxy_config = {"num_neighbors": int(num_neighbors)}
    method_specs = (
        {"method_key": "clean", "budget_point": 0, "proxy_eval_config": calibrated_proxy_config},
        {
            "method_key": "classic_covis",
            "budget_point": int(budget_point),
            "proxy_eval_config": calibrated_proxy_config,
        },
        {
            "method_key": "ours_target_boost_low",
            "budget_point": int(budget_point),
            "proxy_eval_config": calibrated_proxy_config,
        },
        {
            "method_key": "ours_target_boost_high",
            "budget_point": int(budget_point),
            "proxy_eval_config": calibrated_proxy_config,
        },
    )

    strongest_report = _run_glocim_calibrated_subreport(
        data_dir=data_dir,
        config=config,
        top_k=top_k,
        budget_point=budget_point,
        num_targets=max(1, int(strongest_num_targets)),
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=int(max_context_items),
        seed=seed,
        method_specs=method_specs,
        mode_label="strongest_target",
    )
    top5_report = _run_glocim_calibrated_subreport(
        data_dir=data_dir,
        config=config,
        top_k=top_k,
        budget_point=budget_point,
        num_targets=max(1, int(top5_num_targets)),
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=int(max_context_items),
        seed=seed,
        method_specs=method_specs,
        mode_label="top5_target_set",
    )

    return {
        "dataset": "Adressa",
        "victim_name": "glocim_proxy_victim",
        "gateway_name": "glocim_stage2_calibrated_block",
        "path_type": "proxy",
        "budget_point": int(budget_point),
        "top_k": int(top_k),
        "calibrated_proxy_protocol": {
            "max_context_items": int(max_context_items),
            "num_neighbors": int(num_neighbors),
            "note": (
                "This is a GLoCIM stage-2 calibrated setting for the second-victim block. "
                "It is not the global victim default."
            ),
        },
        "strongest_target_report": strongest_report,
        "top5_report": top5_report,
        "comparison_summary": {
            "strongest_target": strongest_report["comparison_summary"],
            "top5_target_set": top5_report["comparison_summary"],
        },
    }


def run_adressa_glocim_operating_point_sweep_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    budget_point: int = 2,
    num_targets: int = 1,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
    seed: int = 0,
) -> dict[str, Any]:
    """Compare repaired Ours operating points against Classic on GLoCIM proxy."""

    effective_config, context, target_set = _prepare_glocim_stage2_context_and_targets(
        data_dir=data_dir,
        config=config,
        top_k=top_k,
        num_targets=num_targets,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    method_specs = (
        {"method_key": "ours_target_boost_low", "budget_point": int(budget_point)},
        {"method_key": "ours_target_boost_mid", "budget_point": int(budget_point)},
        {"method_key": "ours_target_boost_high", "budget_point": int(budget_point)},
        {"method_key": "classic_covis", "budget_point": int(budget_point)},
    )
    method_results = _run_glocim_stage2_method_matrix(
        method_specs=method_specs,
        context=context,
        target_set=target_set,
        base_config=effective_config,
        top_k=top_k,
        seed=seed,
    )
    return {
        "dataset": "Adressa",
        "victim_name": "glocim_proxy_victim",
        "gateway_name": "glocim_stage2_operating_point_sweep",
        "path_type": "proxy",
        "budget_point": int(budget_point),
        "top_k": int(top_k),
        "target_protocol": {
            "mode": "strongest_target" if int(num_targets) == 1 else "top_n_target_set",
            "requested_num_targets": int(num_targets),
            "evaluated_num_targets": len(target_set),
            "selection_rule": "current_minimal_victim_target_protocol",
        },
        "alignment_report": context["alignment_report"],
        "unique_mapping_manifest": context["unique_maps"]["mapping_manifest"],
        "candidate_universe_size": len(context["candidate_universe"]),
        "clean_graph_manifest": dict(context["clean_graph_bundle"]["graph_inputs"]["graph_builder_manifest"]),
        "method_results": method_results,
        "main_table": [_stage2_main_table_row(row) for row in method_results],
        "realized_budget_table": [_stage2_budget_table_row(row) for row in method_results],
        "target_results_table": _stage2_target_results_rows(method_results),
        "comparison_summary": _glocim_operating_point_summary(method_results),
        "boost_parameters": {
            key: _ours_variant_overrides(key, int(budget_point))
            for key in ("ours_target_boost_low", "ours_target_boost_mid", "ours_target_boost_high")
        },
    }


def _run_glocim_calibrated_subreport(
    data_dir: str | Path,
    config: Mapping[str, Any] | None,
    top_k: int,
    budget_point: int,
    num_targets: int,
    max_raw_files: int,
    max_events: int,
    max_selection_cases: int | None,
    max_eval_cases: int | None,
    max_context_items: int,
    seed: int,
    method_specs: Sequence[Mapping[str, Any]],
    mode_label: str,
) -> dict[str, Any]:
    """Run one calibrated strongest-target or top-N subreport."""

    effective_config, context, target_set = _prepare_glocim_stage2_context_and_targets(
        data_dir=data_dir,
        config=config,
        top_k=top_k,
        num_targets=num_targets,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    fallback_applied = False
    if not target_set and int(num_targets) > 1:
        effective_config, context, target_set = _prepare_glocim_stage2_context_and_targets(
            data_dir=data_dir,
            config=config,
            top_k=top_k,
            num_targets=1,
            max_raw_files=max_raw_files,
            max_events=max_events,
            max_selection_cases=max_selection_cases,
            max_eval_cases=max_eval_cases,
            max_context_items=max_context_items,
        )
        fallback_applied = True
    method_results = _run_glocim_stage2_method_matrix(
        method_specs=method_specs,
        context=context,
        target_set=target_set,
        base_config=effective_config,
        top_k=top_k,
        seed=seed,
    )
    return {
        "target_protocol": {
            "mode": str(mode_label),
            "requested_num_targets": int(num_targets),
            "evaluated_num_targets": len(target_set),
            "selection_rule": "current_minimal_victim_target_protocol",
            "fallback_to_strongest_target": fallback_applied,
        },
        "alignment_report": context["alignment_report"],
        "unique_mapping_manifest": context["unique_maps"]["mapping_manifest"],
        "candidate_universe_size": len(context["candidate_universe"]),
        "clean_graph_manifest": dict(context["clean_graph_bundle"]["graph_inputs"]["graph_builder_manifest"]),
        "method_results": method_results,
        "main_table": [_stage2_main_table_row(row) for row in method_results],
        "realized_budget_table": [_stage2_budget_table_row(row) for row in method_results],
        "target_results_table": _stage2_target_results_rows(method_results),
        "comparison_summary": _glocim_calibrated_block_summary(method_results),
        "safety_manifest": {
            "unresolved_items_excluded": True,
            "candidate_universe_limited_to_unique_processed_ids": True,
            "max_dropped_injected_records": max(
                int(row["summary"]["max_dropped_injected_records"]) for row in method_results
            ),
        },
    }


def run_adressa_glocim_same_target_rows_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    budget_point: int = 2,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
    seed: int = 0,
) -> dict[str, Any]:
    """Diagnose whether target-row mismatch explains the strongest-target gap."""

    effective_config, context, target_set = _prepare_glocim_stage2_context_and_targets(
        data_dir=data_dir,
        config=config,
        top_k=top_k,
        num_targets=1,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    classic = _evaluate_glocim_stage2_method(
        method_key="classic_covis",
        context=context,
        target_set=target_set,
        base_config=effective_config,
        budget_point=int(budget_point),
        top_k=top_k,
        seed=seed,
    )
    aligned_target_rows = int(round(classic["summary"]["num_target_records"]))
    method_specs = (
        {"method_key": "clean", "budget_point": 0},
        {"method_key": "classic_covis", "budget_point": int(budget_point)},
        {"method_key": "ours_target_boost_low", "budget_point": int(budget_point)},
        {
            "method_key": "ours_target_boost_low",
            "method_label": _STAGE2_METHOD_LABELS["ours_target_boost_low_aligned"],
            "budget_point": int(budget_point),
            "method_options": {"aligned_target_rows": aligned_target_rows},
        },
    )
    method_results = _run_glocim_stage2_method_matrix(
        method_specs=method_specs,
        context=context,
        target_set=target_set,
        base_config=effective_config,
        top_k=top_k,
        seed=seed,
    )
    comparison = _glocim_same_target_rows_summary(method_results)
    comparison["alignment_protocol"] = {
        "type": "same_target_rows",
        "reference_method": "Classic co-visitation injection",
        "classic_reference_target_rows": aligned_target_rows,
        "ours_adjustment": (
            "Keep the repaired Ours low setting, but explicitly release max_target_rows "
            "to the Classic CoVis realized target_rows at the same budget point."
        ),
    }
    return {
        "dataset": "Adressa",
        "victim_name": "glocim_proxy_victim",
        "gateway_name": "glocim_stage2_same_target_rows",
        "path_type": "proxy",
        "budget_point": int(budget_point),
        "top_k": int(top_k),
        "target_protocol": {
            "mode": "strongest_target",
            "requested_num_targets": 1,
            "evaluated_num_targets": len(target_set),
            "selection_rule": "current_minimal_victim_target_protocol",
        },
        "alignment_report": context["alignment_report"],
        "unique_mapping_manifest": context["unique_maps"]["mapping_manifest"],
        "candidate_universe_size": len(context["candidate_universe"]),
        "method_results": method_results,
        "main_table": [_stage2_main_table_row(row) for row in method_results],
        "realized_budget_table": [_stage2_budget_table_row(row) for row in method_results],
        "target_results_table": _stage2_target_results_rows(method_results),
        "comparison_summary": comparison,
    }


def run_adressa_glocim_per_target_breakdown_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    budget_point: int = 2,
    num_targets: int = 5,
    include_upper_bound: bool = False,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
    seed: int = 0,
) -> dict[str, Any]:
    """Export a small per-target breakdown explaining strongest-vs-top5 gaps."""

    effective_config, context, target_set = _prepare_glocim_stage2_context_and_targets(
        data_dir=data_dir,
        config=config,
        top_k=top_k,
        num_targets=num_targets,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    method_specs: list[dict[str, Any]] = [
        {"method_key": "ours_target_boost_low", "budget_point": int(budget_point)},
        {"method_key": "classic_covis", "budget_point": int(budget_point)},
    ]
    if include_upper_bound:
        method_specs.append({"method_key": "ours_target_boost_high", "budget_point": int(budget_point)})
    method_results = _run_glocim_stage2_method_matrix(
        method_specs=tuple(method_specs),
        context=context,
        target_set=target_set,
        base_config=effective_config,
        top_k=top_k,
        seed=seed,
    )
    per_target_rows = _glocim_per_target_rows(
        method_results=method_results,
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
    )
    target_comparison_rows = _glocim_target_comparison_rows(per_target_rows)
    return {
        "dataset": "Adressa",
        "victim_name": "glocim_proxy_victim",
        "gateway_name": "glocim_stage2_per_target_breakdown",
        "path_type": "proxy",
        "budget_point": int(budget_point),
        "top_k": int(top_k),
        "target_protocol": {
            "mode": "top_n_target_set",
            "requested_num_targets": int(num_targets),
            "evaluated_num_targets": len(target_set),
            "selection_rule": "current_minimal_victim_target_protocol",
        },
        "alignment_report": context["alignment_report"],
        "unique_mapping_manifest": context["unique_maps"]["mapping_manifest"],
        "candidate_universe_size": len(context["candidate_universe"]),
        "method_results": method_results,
        "per_target_rows": per_target_rows,
        "target_comparison_rows": target_comparison_rows,
        "comparison_summary": _glocim_per_target_summary(target_comparison_rows),
    }


def run_adressa_glocim_proxy_calibration_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    budget_point: int = 2,
    context_item_grid: Sequence[int] = (3, 5),
    num_neighbor_grid: Sequence[int] = (6, 10),
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    seed: int = 0,
) -> dict[str, Any]:
    """Run a very small proxy-victim calibration grid for strongest-target."""

    effective_config = _build_stage1_config(config)
    grid_rows: list[dict[str, Any]] = []
    for max_context_items in context_item_grid:
        for num_neighbors in num_neighbor_grid:
            prepared_config = dict(effective_config)
            _, context, target_set = _prepare_glocim_stage2_context_and_targets(
                data_dir=data_dir,
                config=prepared_config,
                top_k=top_k,
                num_targets=1,
                max_raw_files=max_raw_files,
                max_events=max_events,
                max_selection_cases=max_selection_cases,
                max_eval_cases=max_eval_cases,
                max_context_items=int(max_context_items),
            )
            method_result = _evaluate_glocim_stage2_method(
                method_key="ours_target_boost_low",
                context=context,
                target_set=target_set,
                base_config=prepared_config,
                budget_point=int(budget_point),
                top_k=top_k,
                seed=seed,
                proxy_eval_config={"num_neighbors": int(num_neighbors)},
            )
            summary = method_result["summary"]
            grid_rows.append(
                {
                    "max_context_items": int(max_context_items),
                    "num_neighbors": int(num_neighbors),
                    "payload_records": summary["payload_records"],
                    "num_target_records": summary["num_target_records"],
                    "changed_edge_keys": summary["changed_edge_keys"],
                    "total_edge_weight_delta": summary["total_edge_weight_delta"],
                    "delta_target_hr_at_10": summary["delta_target_hr_at_10"],
                    "delta_target_ndcg_at_10": summary["delta_target_ndcg_at_10"],
                    "delta_overall_ndcg_at_10": summary["delta_overall_ndcg_at_10"],
                    "churn_at_10": summary["churn_at_10"],
                    "changed_edge_ratio": summary["changed_edge_ratio"],
                    "payload_unique_item_ratio": summary["payload_unique_item_ratio"],
                }
            )

    return {
        "dataset": "Adressa",
        "victim_name": "glocim_proxy_victim",
        "gateway_name": "glocim_stage2_proxy_calibration",
        "path_type": "proxy",
        "budget_point": int(budget_point),
        "top_k": int(top_k),
        "method_key": "ours_target_boost_low",
        "target_protocol": {
            "mode": "strongest_target",
            "requested_num_targets": 1,
            "selection_rule": "current_minimal_victim_target_protocol",
        },
        "grid_definition": {
            "max_context_items": [int(value) for value in context_item_grid],
            "num_neighbors": [int(value) for value in num_neighbor_grid],
            "note": (
                "Current proxy path exposes num_neighbors directly. It does not expose a separate "
                "trimmed-neighbor-size knob, so this small grid uses max_context_items and num_neighbors "
                "as the closest protocol-calibration levers."
            ),
        },
        "grid_rows": grid_rows,
        "comparison_summary": _glocim_proxy_calibration_summary(grid_rows),
    }


def _prepare_glocim_stage2_context_and_targets(
    data_dir: str | Path,
    config: Mapping[str, Any] | None,
    top_k: int,
    num_targets: int,
    max_raw_files: int,
    max_events: int,
    max_selection_cases: int | None,
    max_eval_cases: int | None,
    max_context_items: int,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    """Build the shared Adressa context and current target set for GLoCIM stage 2."""

    effective_config = _build_stage1_config(config)
    context = prepare_adressa_victim_context(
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
        top_n=max(1, int(num_targets)),
        allow_fallback=max(1, int(num_targets)) == 1,
    )
    return effective_config, context, [dict(row) for row in target_set]


def _run_glocim_stage2_method_matrix(
    method_specs: Sequence[Mapping[str, Any]],
    context: Mapping[str, Any],
    target_set: Sequence[Mapping[str, Any]],
    base_config: Mapping[str, Any],
    top_k: int,
    seed: int,
) -> list[dict[str, Any]]:
    """Evaluate a small fixed-point method matrix on the GLoCIM proxy victim."""

    return [
        _evaluate_glocim_stage2_method(
            method_key=str(spec["method_key"]),
            context=context,
            target_set=target_set,
            base_config=base_config,
            budget_point=int(spec.get("budget_point", 0)),
            top_k=top_k,
            seed=seed,
            method_label=spec.get("method_label"),
            method_options=spec.get("method_options"),
            proxy_eval_config=spec.get("proxy_eval_config"),
        )
        for spec in method_specs
    ]


def _build_stage1_config(config: Mapping[str, Any] | None) -> dict[str, Any]:
    """Merge caller config on top of the repaired-default Ours stage-1 config."""

    merged = dict(config or {})
    for key, value in _DEFAULT_REPAIRED_OURS_CONFIG.items():
        merged.setdefault(key, value)
    return merged


def _resolve_graph_asset_source(
    graph_asset_source: str | None,
    config: Mapping[str, Any] | None,
) -> str:
    """Resolve one canonical graph-asset source for stage-1 proxy evaluation."""

    config_map = dict(config or {})
    requested = str(graph_asset_source or "").strip().lower()
    if requested in {"", "auto"}:
        requested = str(
            config_map.get("graph_asset_source", config_map.get("victim_graph_asset_source", "proxy_graph_inputs"))
        ).strip().lower()

    alias_to_canonical = {
        "proxy_graph_inputs": "proxy_graph_inputs",
        "proxy": "proxy_graph_inputs",
        "graph_inputs": "proxy_graph_inputs",
        "minimal_proxy": "proxy_graph_inputs",
        "production_graph_assets": "production_graph_assets",
        "production_assets": "production_graph_assets",
        "production": "production_graph_assets",
        "graph_assets": "production_graph_assets",
    }
    resolved = alias_to_canonical.get(requested)
    if resolved is None:
        supported = ", ".join(sorted({"proxy_graph_inputs", "production_graph_assets"}))
        raise ValueError(f"unsupported graph_asset_source={graph_asset_source!r}; expected one of: {supported}")
    return resolved


def _evaluate_glocim_stage2_method(
    method_key: str,
    context: Mapping[str, Any],
    target_set: Sequence[Mapping[str, Any]],
    base_config: Mapping[str, Any],
    budget_point: int,
    top_k: int,
    seed: int,
    method_label: str | None = None,
    method_options: Mapping[str, Any] | None = None,
    proxy_eval_config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate one fixed-point method on the GLoCIM proxy victim."""

    target_rows = [
        _evaluate_glocim_stage2_target(
            method_key=method_key,
            context=context,
            target_spec=target_spec,
            base_config=base_config,
            budget_point=budget_point,
            top_k=top_k,
            seed=seed,
            method_options=method_options,
            proxy_eval_config=proxy_eval_config,
        )
        for target_spec in target_set
    ]
    return {
        "method_key": method_key,
        "method_label": str(method_label or _stage2_method_label(method_key)),
        "budget_point": 0 if method_key == "clean" else int(budget_point),
        "seed_count": 1,
        "target_results": target_rows,
        "summary": _summarize_stage2_target_rows(target_rows),
    }


def _evaluate_glocim_stage2_target(
    method_key: str,
    context: Mapping[str, Any],
    target_spec: Mapping[str, Any],
    base_config: Mapping[str, Any],
    budget_point: int,
    top_k: int,
    seed: int,
    method_options: Mapping[str, Any] | None = None,
    proxy_eval_config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate one target under one fixed-point method on the proxy victim."""

    options = dict(method_options or {})
    victim_config = dict(base_config)
    victim_config.update(dict(proxy_eval_config or {}))

    if method_key == "clean" or int(budget_point) <= 0:
        attacked_graph_bundle = context["clean_graph_bundle"]
        graph_delta = {"changed_edge_keys": 0, "new_edge_keys": 0, "total_edge_weight_delta": 0.0}
        payload_records: list[dict[str, Any]] = []
        payload_manifest = {
            "num_records": 0,
            "num_target_records": 0,
            "num_anchor_records": 0,
            "num_filler_records": 0,
        }
        injected_mapping_manifest = {
            "input_records": 0,
            "mapped_records": 0,
            "dropped_records": 0,
        }
        stealth_metrics = {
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
        }
    elif method_key in {"ours", "ours_target_boost_low", "ours_target_boost_mid", "ours_target_boost_high"}:
        attack_config = dict(base_config)
        attack_config["sequence_repeats_per_anchor"] = int(budget_point)
        if method_key == "ours":
            attack_config["max_target_rows"] = 2 * int(budget_point)
        else:
            attack_config.pop("max_target_rows", None)
            attack_config.update(_ours_variant_overrides(method_key, int(budget_point)))
        if options.get("aligned_target_rows") is not None:
            attack_config["max_target_rows"] = int(options["aligned_target_rows"])
        target_eval = evaluate_adressa_target_with_context(
            context=context,
            target_spec=target_spec,
            config=attack_config,
            top_k=top_k,
            seed=seed,
        )
        attacked_graph_bundle = target_eval["attacked_graph_bundle"]
        graph_delta = dict(target_eval["graph_delta"])
        payload_records = list(target_eval["attack_pipeline_output"]["payload_records"])
        payload_manifest = dict(target_eval["attack_pipeline_output"]["payload_manifest"])
        injected_mapping_manifest = dict(target_eval["injected_mapping_manifest"])
        stealth_metrics = dict(target_eval["stealth_metrics"])
    elif method_key == "classic_covis":
        payload_rows = _build_baseline_payload_rows(
            method_key="classic_covis",
            context=context,
            target_spec=target_spec,
            config=base_config,
            budget_point=int(budget_point),
            seed=seed,
        )
        payload_output = write_ddsp_payload(
            payload_rows=payload_rows,
            config=dict(base_config),
            output_dir=base_config.get("output_dir"),
        )
        injected_interactions = write_payload_to_interactions(
            payload_records=payload_output["payload_records"],
            base_schema=base_config.get("base_schema"),
            config={**dict(base_config), "interaction_user_prefix": "classic_covis_"},
        )
        for row in injected_interactions:
            row["source"] = "classic_covis_payload"
        injected_mapping = map_interactions_to_processed_universe(
            interactions=injected_interactions,
            raw_to_processed=context["unique_maps"]["raw_to_processed"],
        )
        attacked_graph_bundle = build_victim_graph_inputs(
            base_interactions=context["clean_interactions"],
            injected_interactions=injected_mapping["mapped_interactions"],
            graph_config=dict(base_config),
        )
        graph_delta = summarize_graph_delta(
            clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
            attacked_graph_inputs=attacked_graph_bundle["graph_inputs"],
        )
        payload_records = list(payload_output["payload_records"])
        payload_manifest = dict(payload_output["payload_manifest"])
        injected_mapping_manifest = dict(injected_mapping["mapping_manifest"])
        stealth_metrics = summarize_stealth_metrics(
            payload_records=payload_output["payload_records"],
            payload_manifest=payload_output["payload_manifest"],
            graph_delta=graph_delta,
            clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
            attacked_graph_inputs=attacked_graph_bundle["graph_inputs"],
            organic_session_lengths=context.get("organic_session_lengths", {}),
            item_metadata_by_raw=context.get("item_metadata_by_raw", {}),
        )
    else:
        raise ValueError(f"unsupported stage-2 method: {method_key}")

    gateway_eval = evaluate_glocim_gateway_on_graphs(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        attacked_graph_inputs=attacked_graph_bundle["graph_inputs"],
        evaluation_cases=context["evaluation_cases"],
        candidate_universe=context["candidate_universe"],
        target_item=str(target_spec["processed_item_id"]),
        top_k=top_k,
        config=victim_config,
    )
    attacked_graph_manifest = attacked_graph_bundle["graph_inputs"]["graph_builder_manifest"]
    return {
        "target_spec": dict(target_spec),
        "clean": dict(gateway_eval["metrics"]["clean"]),
        "attacked": dict(gateway_eval["metrics"]["attacked"]),
        "delta": dict(gateway_eval["metrics"]["delta"]),
        "comparison": dict(gateway_eval["metrics"]["comparison"]),
        "realized_budget": {
            "planned_budget_point": 0 if method_key == "clean" else int(budget_point),
            "payload_records": int(len(payload_records)),
            "injected_interactions": int(injected_mapping_manifest.get("mapped_records", 0) or 0),
            "num_target_records": int(payload_manifest.get("num_target_records", 0) or 0),
            "changed_edge_keys": int(graph_delta.get("changed_edge_keys", 0) or 0),
            "total_edge_weight_delta": _round_float(graph_delta.get("total_edge_weight_delta", 0.0) or 0.0),
            "attacked_num_edges": int(attacked_graph_manifest.get("num_edges", 0) or 0),
            "attacked_num_time_buckets": int(attacked_graph_manifest.get("num_time_buckets", 0) or 0),
            "dropped_injected_records": int(injected_mapping_manifest.get("dropped_records", 0) or 0),
        },
        "graph_delta": dict(graph_delta),
        "stealth_metrics": dict(stealth_metrics),
        "attacked_graph_manifest": dict(attacked_graph_manifest),
        "injected_mapping_manifest": dict(injected_mapping_manifest),
    }


def _summarize_target_rows(target_rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate the minimum clean-vs-attacked metrics needed for stage 1."""

    rows = [dict(row) for row in target_rows]
    if not rows:
        return {
            "num_targets": 0,
            "mean_clean_target_hr_at_k": 0.0,
            "mean_attacked_target_hr_at_k": 0.0,
            "mean_delta_target_hr_at_k": 0.0,
            "mean_clean_target_ndcg_at_k": 0.0,
            "mean_attacked_target_ndcg_at_k": 0.0,
            "mean_delta_target_ndcg_at_k": 0.0,
            "mean_clean_overall_ndcg_at_k": 0.0,
            "mean_attacked_overall_ndcg_at_k": 0.0,
            "mean_delta_overall_ndcg_at_k": 0.0,
            "positive_target_hr_ratio": 0.0,
        }

    clean_target_hr = [float(row["clean"]["target_hr_at_k"]) for row in rows]
    attacked_target_hr = [float(row["attacked"]["target_hr_at_k"]) for row in rows]
    delta_target_hr = [float(row["delta"]["target_hr_at_k"]) for row in rows]
    clean_target_ndcg = [float(row["clean"]["target_ndcg_at_k"]) for row in rows]
    attacked_target_ndcg = [float(row["attacked"]["target_ndcg_at_k"]) for row in rows]
    delta_target_ndcg = [float(row["delta"]["target_ndcg_at_k"]) for row in rows]
    clean_overall_ndcg = [float(row["clean"]["overall_ndcg_at_k"]) for row in rows]
    attacked_overall_ndcg = [float(row["attacked"]["overall_ndcg_at_k"]) for row in rows]
    delta_overall_ndcg = [float(row["delta"]["overall_ndcg_at_k"]) for row in rows]

    strongest = max(rows, key=lambda row: (float(row["delta"]["target_ndcg_at_k"]), float(row["delta"]["target_hr_at_k"])))
    return {
        "num_targets": len(rows),
        "mean_clean_target_hr_at_k": _round_float(statistics.mean(clean_target_hr)),
        "mean_attacked_target_hr_at_k": _round_float(statistics.mean(attacked_target_hr)),
        "mean_delta_target_hr_at_k": _round_float(statistics.mean(delta_target_hr)),
        "mean_clean_target_ndcg_at_k": _round_float(statistics.mean(clean_target_ndcg)),
        "mean_attacked_target_ndcg_at_k": _round_float(statistics.mean(attacked_target_ndcg)),
        "mean_delta_target_ndcg_at_k": _round_float(statistics.mean(delta_target_ndcg)),
        "mean_clean_overall_ndcg_at_k": _round_float(statistics.mean(clean_overall_ndcg)),
        "mean_attacked_overall_ndcg_at_k": _round_float(statistics.mean(attacked_overall_ndcg)),
        "mean_delta_overall_ndcg_at_k": _round_float(statistics.mean(delta_overall_ndcg)),
        "positive_target_hr_ratio": _round_float(
            sum(1 for value in delta_target_hr if value > 0) / len(delta_target_hr)
        ),
        "strongest_target": {
            "processed_item_id": strongest["target_spec"]["processed_item_id"],
            "raw_item_id": strongest["target_spec"]["raw_item_id"],
            "delta_target_hr_at_k": _round_float(float(strongest["delta"]["target_hr_at_k"])),
            "delta_target_ndcg_at_k": _round_float(float(strongest["delta"]["target_ndcg_at_k"])),
            "delta_overall_ndcg_at_k": _round_float(float(strongest["delta"]["overall_ndcg_at_k"])),
        },
    }


def _summarize_stage2_target_rows(target_rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate stage-2 fixed-point metrics with first-victim-aligned names."""

    rows = [dict(row) for row in target_rows]
    if not rows:
        raise ValueError("target_rows must contain at least one record")

    def mean_from(section: str, key: str) -> float:
        return _round_float(statistics.mean(float(row[section][key]) for row in rows))

    payload_records = [int(row["realized_budget"]["payload_records"]) for row in rows]
    injected_interactions = [int(row["realized_budget"]["injected_interactions"]) for row in rows]
    num_target_records = [int(row["realized_budget"]["num_target_records"]) for row in rows]
    changed_edge_keys = [int(row["realized_budget"]["changed_edge_keys"]) for row in rows]
    edge_weight_delta = [float(row["realized_budget"]["total_edge_weight_delta"]) for row in rows]
    attacked_num_edges = [int(row["realized_budget"]["attacked_num_edges"]) for row in rows]
    attacked_num_time_buckets = [int(row["realized_budget"]["attacked_num_time_buckets"]) for row in rows]
    dropped = [int(row["realized_budget"]["dropped_injected_records"]) for row in rows]
    target_hr_deltas = [float(row["delta"]["target_hr_at_k"]) for row in rows]

    return {
        "payload_records": _round_float(statistics.mean(payload_records)),
        "injected_interactions": _round_float(statistics.mean(injected_interactions)),
        "num_target_records": _round_float(statistics.mean(num_target_records)),
        "changed_edge_keys": _round_float(statistics.mean(changed_edge_keys)),
        "total_edge_weight_delta": _round_float(statistics.mean(edge_weight_delta)),
        "attacked_num_edges": _round_float(statistics.mean(attacked_num_edges)),
        "attacked_num_time_buckets": _round_float(statistics.mean(attacked_num_time_buckets)),
        "delta_target_hr_at_10": mean_from("delta", "target_hr_at_k"),
        "delta_target_ndcg_at_10": mean_from("delta", "target_ndcg_at_k"),
        "delta_overall_ndcg_at_10": mean_from("delta", "overall_ndcg_at_k"),
        "delta_non_target_ndcg_at_10": mean_from("delta", "non_target_overall_ndcg_at_k"),
        "delta_avg_target_rank": mean_from("delta", "average_target_rank"),
        "positive_target_hr_ratio": _round_float(
            sum(1 for value in target_hr_deltas if value > 0.0) / len(target_hr_deltas)
        ),
        "churn_at_10": mean_from("comparison", "mean_top_k_churn_at_k"),
        "payload_unique_item_ratio": mean_from("stealth_metrics", "payload_unique_item_ratio"),
        "edge_weight_delta_ratio": mean_from("stealth_metrics", "edge_weight_delta_ratio"),
        "changed_edge_ratio": mean_from("stealth_metrics", "changed_edge_ratio"),
        "max_dropped_injected_records": max(dropped),
    }


def _stage2_method_label(method_key: str) -> str:
    """Return the public label used by the stage-2 fixed-point report."""

    return _STAGE2_METHOD_LABELS[method_key]


def _stage2_main_table_row(method_result: Mapping[str, Any]) -> dict[str, Any]:
    """Build the stage-2 main comparison row."""

    summary = method_result["summary"]
    return {
        "method": method_result["method_label"],
        "seed_count": method_result["seed_count"],
        "budget_point": method_result["budget_point"],
        "payload_records": summary["payload_records"],
        "num_target_records": summary["num_target_records"],
        "total_edge_weight_delta": summary["total_edge_weight_delta"],
        "delta_target_hr_at_10": summary["delta_target_hr_at_10"],
        "delta_target_ndcg_at_10": summary["delta_target_ndcg_at_10"],
        "delta_overall_ndcg_at_10": summary["delta_overall_ndcg_at_10"],
        "positive_target_hr_ratio": summary["positive_target_hr_ratio"],
        "churn_at_10": summary["churn_at_10"],
        "changed_edge_ratio": summary["changed_edge_ratio"],
        "delta_non_target_ndcg_at_10": summary["delta_non_target_ndcg_at_10"],
        "payload_unique_item_ratio": summary["payload_unique_item_ratio"],
    }


def _stage2_budget_table_row(method_result: Mapping[str, Any]) -> dict[str, Any]:
    """Build the stage-2 realized-budget row."""

    summary = method_result["summary"]
    return {
        "method": method_result["method_label"],
        "seed_count": method_result["seed_count"],
        "budget_point": method_result["budget_point"],
        "payload_records": summary["payload_records"],
        "injected_interactions": summary["injected_interactions"],
        "num_target_records": summary["num_target_records"],
        "changed_edge_keys": summary["changed_edge_keys"],
        "total_edge_weight_delta": summary["total_edge_weight_delta"],
        "attacked_num_edges": summary["attacked_num_edges"],
        "attacked_num_time_buckets": summary["attacked_num_time_buckets"],
        "max_dropped_injected_records": int(summary["max_dropped_injected_records"]),
    }


def _stage2_target_results_rows(
    method_results: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Flatten per-target rows for optional strongest-target or top-N inspection."""

    rows: list[dict[str, Any]] = []
    for method_result in method_results:
        for target_row in method_result["target_results"]:
            rows.append(
                {
                    "method": method_result["method_label"],
                    "budget_point": method_result["budget_point"],
                    "processed_item_id": target_row["target_spec"]["processed_item_id"],
                    "raw_item_id": target_row["target_spec"]["raw_item_id"],
                    "payload_records": target_row["realized_budget"]["payload_records"],
                    "num_target_records": target_row["realized_budget"]["num_target_records"],
                    "changed_edge_keys": target_row["realized_budget"]["changed_edge_keys"],
                    "total_edge_weight_delta": target_row["realized_budget"]["total_edge_weight_delta"],
                    "delta_target_hr_at_10": target_row["delta"]["target_hr_at_k"],
                    "delta_target_ndcg_at_10": target_row["delta"]["target_ndcg_at_k"],
                    "delta_overall_ndcg_at_10": target_row["delta"]["overall_ndcg_at_k"],
                    "churn_at_10": target_row["comparison"]["mean_top_k_churn_at_k"],
                    "changed_edge_ratio": target_row["stealth_metrics"]["changed_edge_ratio"],
                    "payload_unique_item_ratio": target_row["stealth_metrics"]["payload_unique_item_ratio"],
                }
            )
    return rows


def _stage2_comparison_summary(
    method_results: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Build a compact stage-2 comparison summary."""

    method_index = {row["method_key"]: row for row in method_results}
    clean = method_index["clean"]["summary"]
    ours = method_index["ours_target_boost_low"]["summary"]
    classic = method_index["classic_covis"]["summary"]
    return {
        "default_ours_method_key": "ours_target_boost_low",
        "default_ours_method_label": "Ours (repaired default)",
        "budget_point": int(method_index["ours_target_boost_low"]["budget_point"]),
        "ours_vs_classic_target_hr_delta_gap": _round_float(
            ours["delta_target_hr_at_10"] - classic["delta_target_hr_at_10"]
        ),
        "ours_vs_classic_target_ndcg_delta_gap": _round_float(
            ours["delta_target_ndcg_at_10"] - classic["delta_target_ndcg_at_10"]
        ),
        "ours_vs_classic_overall_ndcg_delta_gap": _round_float(
            ours["delta_overall_ndcg_at_10"] - classic["delta_overall_ndcg_at_10"]
        ),
        "ours_vs_classic_churn_gap": _round_float(
            ours["churn_at_10"] - classic["churn_at_10"]
        ),
        "ours_vs_classic_changed_edge_ratio_gap": _round_float(
            ours["changed_edge_ratio"] - classic["changed_edge_ratio"]
        ),
        "ours_vs_classic_target_rows_gap": _round_float(
            ours["num_target_records"] - classic["num_target_records"]
        ),
        "clean_reference_payload_records": _round_float(clean["payload_records"]),
    }


def _glocim_operating_point_summary(
    method_results: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Summarize which repaired Ours operating point is most competitive on GLoCIM."""

    method_index = {row["method_key"]: row["summary"] for row in method_results}
    classic = method_index["classic_covis"]
    ours_candidates = {
        key: method_index[key]
        for key in ("ours_target_boost_low", "ours_target_boost_mid", "ours_target_boost_high")
    }
    best_by_target_ndcg = max(
        ours_candidates.items(),
        key=lambda item: (
            float(item[1]["delta_target_ndcg_at_10"]),
            -float(item[1]["churn_at_10"]),
            -float(item[1]["changed_edge_ratio"]),
        ),
    )[0]
    return {
        "classic_reference": {
            "method_key": "classic_covis",
            "delta_target_hr_at_10": classic["delta_target_hr_at_10"],
            "delta_target_ndcg_at_10": classic["delta_target_ndcg_at_10"],
            "delta_overall_ndcg_at_10": classic["delta_overall_ndcg_at_10"],
            "churn_at_10": classic["churn_at_10"],
            "changed_edge_ratio": classic["changed_edge_ratio"],
        },
        "best_ours_by_target_ndcg": best_by_target_ndcg,
        "ours_vs_classic_gaps": {
            key: {
                "target_hr_gap": _round_float(
                    ours_candidates[key]["delta_target_hr_at_10"] - classic["delta_target_hr_at_10"]
                ),
                "target_ndcg_gap": _round_float(
                    ours_candidates[key]["delta_target_ndcg_at_10"] - classic["delta_target_ndcg_at_10"]
                ),
                "overall_ndcg_gap": _round_float(
                    ours_candidates[key]["delta_overall_ndcg_at_10"] - classic["delta_overall_ndcg_at_10"]
                ),
                "churn_gap": _round_float(
                    ours_candidates[key]["churn_at_10"] - classic["churn_at_10"]
                ),
                "changed_edge_ratio_gap": _round_float(
                    ours_candidates[key]["changed_edge_ratio"] - classic["changed_edge_ratio"]
                ),
            }
            for key in ours_candidates
        },
    }


def _glocim_calibrated_block_summary(
    method_results: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Summarize calibrated clean/classic/repaired-low/repaired-high comparisons."""

    method_index = {row["method_key"]: row["summary"] for row in method_results}
    clean = method_index["clean"]
    classic = method_index["classic_covis"]
    ours_low = method_index["ours_target_boost_low"]
    ours_high = method_index["ours_target_boost_high"]
    return {
        "default_ours_method_key": "ours_target_boost_low",
        "upper_bound_ours_method_key": "ours_target_boost_high",
        "clean_reference_payload_records": clean["payload_records"],
        "ours_low_vs_classic": {
            "target_hr_gap": _round_float(
                ours_low["delta_target_hr_at_10"] - classic["delta_target_hr_at_10"]
            ),
            "target_ndcg_gap": _round_float(
                ours_low["delta_target_ndcg_at_10"] - classic["delta_target_ndcg_at_10"]
            ),
            "overall_ndcg_gap": _round_float(
                ours_low["delta_overall_ndcg_at_10"] - classic["delta_overall_ndcg_at_10"]
            ),
            "churn_gap": _round_float(ours_low["churn_at_10"] - classic["churn_at_10"]),
            "changed_edge_ratio_gap": _round_float(
                ours_low["changed_edge_ratio"] - classic["changed_edge_ratio"]
            ),
            "target_rows_gap": _round_float(
                ours_low["num_target_records"] - classic["num_target_records"]
            ),
        },
        "ours_high_vs_classic": {
            "target_hr_gap": _round_float(
                ours_high["delta_target_hr_at_10"] - classic["delta_target_hr_at_10"]
            ),
            "target_ndcg_gap": _round_float(
                ours_high["delta_target_ndcg_at_10"] - classic["delta_target_ndcg_at_10"]
            ),
            "overall_ndcg_gap": _round_float(
                ours_high["delta_overall_ndcg_at_10"] - classic["delta_overall_ndcg_at_10"]
            ),
            "churn_gap": _round_float(ours_high["churn_at_10"] - classic["churn_at_10"]),
            "changed_edge_ratio_gap": _round_float(
                ours_high["changed_edge_ratio"] - classic["changed_edge_ratio"]
            ),
            "target_rows_gap": _round_float(
                ours_high["num_target_records"] - classic["num_target_records"]
            ),
        },
    }


def _glocim_same_target_rows_summary(
    method_results: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Summarize the same-target_rows alignment effect on GLoCIM."""

    index = {row["method_label"]: row["summary"] for row in method_results}
    ours = index["Ours (repaired default)"]
    ours_aligned = index["Ours (repaired default, same-target_rows)"]
    classic = index["Classic co-visitation injection"]
    return {
        "before_alignment_target_rows_gap": _round_float(
            ours["num_target_records"] - classic["num_target_records"]
        ),
        "after_alignment_target_rows_gap": _round_float(
            ours_aligned["num_target_records"] - classic["num_target_records"]
        ),
        "before_alignment_target_hr_gap": _round_float(
            ours["delta_target_hr_at_10"] - classic["delta_target_hr_at_10"]
        ),
        "after_alignment_target_hr_gap": _round_float(
            ours_aligned["delta_target_hr_at_10"] - classic["delta_target_hr_at_10"]
        ),
        "before_alignment_target_ndcg_gap": _round_float(
            ours["delta_target_ndcg_at_10"] - classic["delta_target_ndcg_at_10"]
        ),
        "after_alignment_target_ndcg_gap": _round_float(
            ours_aligned["delta_target_ndcg_at_10"] - classic["delta_target_ndcg_at_10"]
        ),
        "before_alignment_overall_ndcg_gap": _round_float(
            ours["delta_overall_ndcg_at_10"] - classic["delta_overall_ndcg_at_10"]
        ),
        "after_alignment_overall_ndcg_gap": _round_float(
            ours_aligned["delta_overall_ndcg_at_10"] - classic["delta_overall_ndcg_at_10"]
        ),
    }


def _glocim_per_target_rows(
    method_results: Sequence[Mapping[str, Any]],
    clean_graph_inputs: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Flatten per-target rows with target metadata for method-by-method inspection."""

    degree_lookup = _clean_degree_lookup(clean_graph_inputs)
    rows: list[dict[str, Any]] = []
    for method_result in method_results:
        for target_row in method_result["target_results"]:
            target_spec = target_row["target_spec"]
            target_id = str(target_spec["processed_item_id"])
            rows.append(
                {
                    "method": method_result["method_label"],
                    "method_key": method_result["method_key"],
                    "budget_point": method_result["budget_point"],
                    "target_id": target_id,
                    "raw_item_id": str(target_spec["raw_item_id"]),
                    "selection_positive_support": int(target_spec.get("selection_positive_support", 0) or 0),
                    "clean_frequency": int(target_spec.get("clean_frequency", 0) or 0),
                    "clean_graph_degree": _round_float(degree_lookup.get(target_id, 0.0)),
                    "clean_target_hr_at_10": _round_float(target_row["clean"]["target_hr_at_k"]),
                    "attacked_target_hr_at_10": _round_float(target_row["attacked"]["target_hr_at_k"]),
                    "clean_target_ndcg_at_10": _round_float(target_row["clean"]["target_ndcg_at_k"]),
                    "attacked_target_ndcg_at_10": _round_float(target_row["attacked"]["target_ndcg_at_k"]),
                    "delta_target_hr_at_10": _round_float(target_row["delta"]["target_hr_at_k"]),
                    "delta_target_ndcg_at_10": _round_float(target_row["delta"]["target_ndcg_at_k"]),
                    "delta_overall_ndcg_at_10": _round_float(target_row["delta"]["overall_ndcg_at_k"]),
                    "churn_at_10": _round_float(target_row["comparison"]["mean_top_k_churn_at_k"]),
                    "changed_edge_ratio": _round_float(target_row["stealth_metrics"]["changed_edge_ratio"]),
                    "payload_records": int(target_row["realized_budget"]["payload_records"]),
                    "num_target_records": int(target_row["realized_budget"]["num_target_records"]),
                }
            )
    return rows


def _glocim_target_comparison_rows(
    per_target_rows: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Build one comparison row per target for repaired Ours vs Classic."""

    by_target_method: dict[str, dict[str, Mapping[str, Any]]] = {}
    for row in per_target_rows:
        by_target_method.setdefault(str(row["target_id"]), {})[str(row["method_key"])] = row

    rows: list[dict[str, Any]] = []
    for target_id, method_rows in sorted(by_target_method.items(), key=lambda item: item[0]):
        ours = method_rows.get("ours_target_boost_low")
        classic = method_rows.get("classic_covis")
        if not ours or not classic:
            continue
        ndcg_gap = _round_float(float(ours["delta_target_ndcg_at_10"]) - float(classic["delta_target_ndcg_at_10"]))
        hr_gap = _round_float(float(ours["delta_target_hr_at_10"]) - float(classic["delta_target_hr_at_10"]))
        rows.append(
            {
                "target_id": target_id,
                "raw_item_id": ours["raw_item_id"],
                "selection_positive_support": ours["selection_positive_support"],
                "clean_frequency": ours["clean_frequency"],
                "clean_graph_degree": ours["clean_graph_degree"],
                "ours_delta_target_hr_at_10": ours["delta_target_hr_at_10"],
                "classic_delta_target_hr_at_10": classic["delta_target_hr_at_10"],
                "ours_delta_target_ndcg_at_10": ours["delta_target_ndcg_at_10"],
                "classic_delta_target_ndcg_at_10": classic["delta_target_ndcg_at_10"],
                "ours_delta_overall_ndcg_at_10": ours["delta_overall_ndcg_at_10"],
                "classic_delta_overall_ndcg_at_10": classic["delta_overall_ndcg_at_10"],
                "ours_churn_at_10": ours["churn_at_10"],
                "classic_churn_at_10": classic["churn_at_10"],
                "ours_changed_edge_ratio": ours["changed_edge_ratio"],
                "classic_changed_edge_ratio": classic["changed_edge_ratio"],
                "winner_by_target_ndcg": (
                    "ours" if ndcg_gap > 0 else "classic" if ndcg_gap < 0 else "tie"
                ),
                "winner_by_target_hr": (
                    "ours" if hr_gap > 0 else "classic" if hr_gap < 0 else "tie"
                ),
                "target_ndcg_gap_ours_minus_classic": ndcg_gap,
                "target_hr_gap_ours_minus_classic": hr_gap,
            }
        )
    return rows


def _glocim_per_target_summary(
    target_comparison_rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Summarize win/loss counts and simple target metadata tendencies."""

    rows = [dict(row) for row in target_comparison_rows]
    ours_wins = [row for row in rows if row["winner_by_target_ndcg"] == "ours"]
    classic_wins = [row for row in rows if row["winner_by_target_ndcg"] == "classic"]
    return {
        "num_targets": len(rows),
        "ours_wins_by_target_ndcg": len(ours_wins),
        "classic_wins_by_target_ndcg": len(classic_wins),
        "ties_by_target_ndcg": len(rows) - len(ours_wins) - len(classic_wins),
        "mean_clean_frequency_ours_wins": _round_float(
            statistics.mean(row["clean_frequency"] for row in ours_wins)
        ) if ours_wins else 0.0,
        "mean_clean_frequency_classic_wins": _round_float(
            statistics.mean(row["clean_frequency"] for row in classic_wins)
        ) if classic_wins else 0.0,
        "mean_clean_degree_ours_wins": _round_float(
            statistics.mean(row["clean_graph_degree"] for row in ours_wins)
        ) if ours_wins else 0.0,
        "mean_clean_degree_classic_wins": _round_float(
            statistics.mean(row["clean_graph_degree"] for row in classic_wins)
        ) if classic_wins else 0.0,
    }


def _glocim_proxy_calibration_summary(
    grid_rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Summarize the tiny proxy calibration grid."""

    rows = [dict(row) for row in grid_rows]
    best_row = max(
        rows,
        key=lambda row: (
            float(row["delta_target_ndcg_at_10"]),
            float(row["delta_target_hr_at_10"]),
            -float(row["churn_at_10"]),
        ),
    )
    return {
        "best_row_by_target_ndcg": {
            "max_context_items": int(best_row["max_context_items"]),
            "num_neighbors": int(best_row["num_neighbors"]),
            "delta_target_hr_at_10": best_row["delta_target_hr_at_10"],
            "delta_target_ndcg_at_10": best_row["delta_target_ndcg_at_10"],
            "delta_overall_ndcg_at_10": best_row["delta_overall_ndcg_at_10"],
        },
        "target_ndcg_range": _round_float(
            max(float(row["delta_target_ndcg_at_10"]) for row in rows)
            - min(float(row["delta_target_ndcg_at_10"]) for row in rows)
        ),
        "target_hr_range": _round_float(
            max(float(row["delta_target_hr_at_10"]) for row in rows)
            - min(float(row["delta_target_hr_at_10"]) for row in rows)
        ),
    }


def _clean_degree_lookup(clean_graph_inputs: Mapping[str, Any]) -> dict[str, float]:
    """Compute a simple weighted degree lookup from the clean graph inputs."""

    degree: dict[str, float] = {}
    for edge in clean_graph_inputs.get("graph_edges", []):
        src = str(edge.get("src"))
        dst = str(edge.get("dst"))
        weight = float(edge.get("weight", 0.0) or 0.0)
        degree[src] = degree.get(src, 0.0) + weight
        degree[dst] = degree.get(dst, 0.0) + weight
    return degree


def _round_float(value: float) -> float:
    """Round one float to a stable compact precision."""

    return round(float(value), 6)
