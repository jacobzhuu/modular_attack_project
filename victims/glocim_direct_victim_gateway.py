"""Direct-runtime-first GLoCIM victim gateway on top of current Adressa protocol."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Sequence

from adapters.glocim.wrappers.glocim_loader_wrapper import build_glocim_runtime_manifest
from adapters.glocim.wrappers.glocim_proxy_victim_wrapper import evaluate_glocim_victim_baseline
from interfaces.attack_contracts import resolve_victim_runtime_bundle
from victims.glocim_victim_gateway import (
    _build_stage1_config,
    _resolve_graph_asset_source,
    _summarize_target_rows,
)
from wrappers.incremental_graph_update_wrapper import build_incremental_graph_asset_update
from wrappers.victim_baseline_wrapper import (
    evaluate_adressa_target_with_context,
    prepare_adressa_victim_context,
    select_minimal_victim_target_set,
)


def evaluate_glocim_direct_runtime_on_graphs(
    clean_graph_inputs: Mapping[str, Any],
    attacked_graph_inputs: Mapping[str, Any],
    evaluation_cases: Sequence[Mapping[str, Any]],
    candidate_universe: Sequence[str],
    target_item: str,
    runtime_manifest: Mapping[str, Any],
    top_k: int = 10,
    config: Mapping[str, Any] | None = None,
    clean_graph_assets: Mapping[str, Any] | None = None,
    attacked_graph_assets: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate one clean/attacked pair with direct-runtime-first victim scoring."""

    metrics = evaluate_glocim_victim_baseline(
        clean_graph_inputs=clean_graph_inputs,
        attacked_graph_inputs=attacked_graph_inputs,
        evaluation_cases=evaluation_cases,
        candidate_universe=candidate_universe,
        target_item=str(target_item),
        top_k=int(top_k),
        config=config,
        clean_graph_assets=clean_graph_assets,
        attacked_graph_assets=attacked_graph_assets,
        runtime_manifest=runtime_manifest,
        scoring_mode="auto",
    )
    scoring_manifest = dict(metrics.get("scoring_manifest", {}))
    direct_runtime_used = bool(scoring_manifest.get("direct_runtime_used"))
    return {
        "victim_name": "glocim_direct_victim" if direct_runtime_used else "glocim_proxy_victim",
        "path_type": "direct" if direct_runtime_used else "proxy_fallback",
        "direct_runtime_used": direct_runtime_used,
        "metrics": metrics,
    }


def run_adressa_glocim_direct_runtime_smoke(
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
    glocim_root: str | Path | None = None,
    glocim_config_name: str = "small",
    glocim_dataset_name: str | None = None,
    graph_asset_source: str = "production_graph_assets",
    runtime_manifest: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Run one direct-runtime-first clean-vs-attacked smoke report on Adressa."""

    effective_config = _build_stage1_config(config)
    effective_config.setdefault("allow_proxy_fallback", True)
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

    resolved_runtime_manifest = (
        dict(runtime_manifest)
        if runtime_manifest is not None
        else build_glocim_runtime_manifest(
            glocim_root=glocim_root,
            config_name=glocim_config_name,
            dataset_name=glocim_dataset_name,
        )
    )
    runtime_bundle = resolve_victim_runtime_bundle(runtime_manifest=resolved_runtime_manifest)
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

        direct_eval = evaluate_glocim_direct_runtime_on_graphs(
            clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
            attacked_graph_inputs=target_eval["attacked_graph_bundle"]["graph_inputs"],
            evaluation_cases=context["evaluation_cases"],
            candidate_universe=context["candidate_universe"],
            target_item=str(target_spec["processed_item_id"]),
            runtime_manifest=resolved_runtime_manifest,
            top_k=top_k,
            config=effective_config,
            clean_graph_assets=clean_asset_bundle,
            attacked_graph_assets=attacked_asset_bundle,
        )
        scoring_manifest = dict(direct_eval["metrics"].get("scoring_manifest", {}))
        target_results.append(
            {
                "target_spec": dict(target_spec),
                "clean": dict(direct_eval["metrics"]["clean"]),
                "attacked": dict(direct_eval["metrics"]["attacked"]),
                "delta": dict(direct_eval["metrics"]["delta"]),
                "comparison": dict(direct_eval["metrics"].get("comparison", {})),
                "payload_manifest": dict(target_eval["attack_pipeline_output"]["payload_manifest"]),
                "graph_delta": dict(target_eval["graph_delta"]),
                "injected_mapping_manifest": dict(target_eval["injected_mapping_manifest"]),
                "attacked_graph_manifest": dict(
                    target_eval["attacked_graph_bundle"]["graph_inputs"]["graph_builder_manifest"]
                ),
                "direct_runtime_used": bool(scoring_manifest.get("direct_runtime_used", False)),
                "execution_modes_clean": list(scoring_manifest.get("execution_modes_clean", [])),
                "execution_modes_attacked": list(scoring_manifest.get("execution_modes_attacked", [])),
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

    summary = _summarize_target_rows(target_results)
    direct_runtime_used_count = sum(1 for row in target_results if row["direct_runtime_used"])
    proxy_fallback_count = len(target_results) - direct_runtime_used_count

    return {
        "victim_name": "glocim_direct_victim",
        "gateway_name": "glocim_direct_runtime_gateway",
        "path_type": "direct_preferred",
        "dataset": "Adressa",
        "top_k": int(top_k),
        "target_protocol": {
            "selection_rule": "current_top_n_target_protocol",
            "requested_num_targets": int(num_targets),
            "evaluated_num_targets": len(target_results),
        },
        "attack_config_manifest": {
            "attack_protocol": str(effective_config.get("attack_protocol", "repeat_legacy")),
            "sequence_repeats_per_anchor": int(effective_config.get("sequence_repeats_per_anchor", 0) or 0),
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
        },
        "target_set": [dict(row) for row in target_set],
        "target_results": target_results,
        "summary": summary,
        "direct_runtime_summary": {
            "requested": True,
            "ready_for_direct_victim_inference": bool(
                resolved_runtime_manifest.get("ready_for_direct_victim_inference", False)
            ),
            "direct_runtime_used_count": int(direct_runtime_used_count),
            "proxy_fallback_count": int(proxy_fallback_count),
        },
        "runtime_manifest": resolved_runtime_manifest,
        "victim_runtime_bundle": runtime_bundle.to_dict() if runtime_bundle is not None else None,
    }

