"""First-victim stronger academic co-visitation baseline for ranking comparison."""

from __future__ import annotations

import math
import random
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence

from data_prep.adressa_boundary import build_adressa_id_alignment_report
from data_prep.prepare_adressa import prepare_adressa_dataset
from pipelines.minimal_attack_pipeline import run_minimal_attack_pipeline
from wrappers.graph_builder_wrapper import build_graph_inputs
from wrappers.graph_update_wrapper import apply_payload_to_graph_inputs
from wrappers.production_graph_builder import build_production_graph_assets
from wrappers.incremental_graph_update_wrapper import build_incremental_graph_asset_update

_FORMAL_COVIS_VICTIM_DEFAULTS = {
    "victim_model": "stronger_academic_co_visitation_recommender",
    "victim_paper_description": (
        "A stronger academic co-visitation recommender that first constructs formal "
        "item-to-item top-N candidate lists from the user's history, then aggregates "
        "them into a shortlist and performs recency-weighted similarity reranking."
    ),
    "victim_similarity_normalization": "cosine",
    "victim_popularity_threshold": 0.0,
    "victim_score_aggregation": "weighted_sum",
    "victim_candidate_generation": "topn_union",
    "victim_item_to_item_top_n": 50,
    "victim_history_weighting": "recency_decay",
    "victim_history_decay": 0.85,
}


def build_unique_alignment_maps(
    alignment_report: Mapping[str, Any],
) -> dict[str, Any]:
    """Return strictly one-to-one Adressa raw/processed item maps from a report.

    Only pairs that remain unique on both sides are retained. This keeps the
    victim item universe limited to uniquely matched processed ids and prevents
    ambiguous raw items from entering the victim baseline silently.
    """

    matched_pairs: list[tuple[str, str, str | None]] = []
    raw_counts: Counter[str] = Counter()
    processed_counts: Counter[str] = Counter()
    for row in alignment_report.get("alignments", []):
        if row.get("status") != "matched":
            continue
        raw_item_id = row.get("raw_item_id")
        processed_news_id = row.get("processed_news_id")
        if raw_item_id is None or processed_news_id is None:
            continue
        raw_text = str(raw_item_id)
        processed_text = str(processed_news_id)
        matched_pairs.append((raw_text, processed_text, row.get("match_field")))
        raw_counts[raw_text] += 1
        processed_counts[processed_text] += 1

    excluded_pairs: list[dict[str, Any]] = []
    raw_to_processed: dict[str, str] = {}
    processed_to_raw: dict[str, str] = {}
    match_fields: Counter[str] = Counter()
    for raw_item_id, processed_news_id, match_field in matched_pairs:
        if raw_counts[raw_item_id] != 1 or processed_counts[processed_news_id] != 1:
            excluded_pairs.append(
                {
                    "raw_item_id": raw_item_id,
                    "processed_news_id": processed_news_id,
                    "reason": "non_unique_pair",
                }
            )
            continue
        raw_to_processed[raw_item_id] = processed_news_id
        processed_to_raw[processed_news_id] = raw_item_id
        if match_field:
            match_fields[str(match_field)] += 1
    return {
        "raw_to_processed": raw_to_processed,
        "processed_to_raw": processed_to_raw,
        "mapping_manifest": {
            "matched_pairs": len(matched_pairs),
            "unique_pairs": len(raw_to_processed),
            "excluded_non_unique_pairs": len(excluded_pairs),
            "used_match_fields": sorted(match_fields.keys()),
            "excluded_examples": excluded_pairs[:10],
        },
    }


def map_interactions_to_processed_universe(
    interactions: Sequence[Mapping[str, Any]],
    raw_to_processed: Mapping[str, str],
) -> dict[str, Any]:
    """Map interaction rows into the matched processed item universe.

    Rows whose raw item ids are unresolved are dropped explicitly and counted in
    the returned manifest.
    """

    input_rows = list(interactions or [])
    mapped_rows: list[dict[str, Any]] = []
    dropped_rows: list[dict[str, Any]] = []
    for row in input_rows:
        raw_item_id = row.get("raw_item_id", row.get("item_id"))
        if raw_item_id is None:
            dropped_rows.append({"reason": "missing_raw_item_id", "row": dict(row)})
            continue
        processed_item_id = raw_to_processed.get(str(raw_item_id))
        if processed_item_id is None:
            dropped_rows.append({"reason": "unresolved_raw_item_id", "raw_item_id": str(raw_item_id)})
            continue
        mapped_row = dict(row)
        mapped_row["raw_item_id"] = str(raw_item_id)
        mapped_row["item_id"] = str(processed_item_id)
        mapped_rows.append(mapped_row)

    return {
        "mapped_interactions": mapped_rows,
        "mapping_manifest": {
            "input_records": len(input_rows),
            "mapped_records": len(mapped_rows),
            "dropped_records": len(dropped_rows),
            "dropped_examples": dropped_rows[:10],
            "unique_processed_items": _stable_unique(row["item_id"] for row in mapped_rows),
            "unique_processed_item_count": len(_stable_unique(row["item_id"] for row in mapped_rows)),
        },
    }


def build_first_victim_manifest(
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return the frozen first-victim scoring manifest.

    This project keeps the external first-victim protocol stable while
    upgrading the scorer from a minimal baseline to a stronger academic
    co-visitation victim:

    - formal similarity on item-item co-visit edges
    - explicit per-history top-N item-to-item lists
    - user-side candidate union and recency-weighted reranking
    """

    merged = dict(_FORMAL_COVIS_VICTIM_DEFAULTS)
    merged.update(dict(config or {}))
    merged["victim_model"] = str(merged.get("victim_model") or _FORMAL_COVIS_VICTIM_DEFAULTS["victim_model"])
    merged["victim_similarity_normalization"] = _normalize_similarity_mode(
        merged.get("victim_similarity_normalization")
    )
    merged["victim_score_aggregation"] = _normalize_score_aggregation_mode(
        merged.get("victim_score_aggregation")
    )
    merged["victim_candidate_generation"] = _normalize_candidate_generation_mode(
        merged.get("victim_candidate_generation")
    )
    merged["victim_history_weighting"] = _normalize_history_weighting_mode(
        merged.get("victim_history_weighting")
    )
    try:
        merged["victim_popularity_threshold"] = max(0.0, float(merged.get("victim_popularity_threshold", 0.0)))
    except (TypeError, ValueError):
        merged["victim_popularity_threshold"] = 0.0
    try:
        merged["victim_item_to_item_top_n"] = max(1, int(merged.get("victim_item_to_item_top_n", 50)))
    except (TypeError, ValueError):
        merged["victim_item_to_item_top_n"] = 50
    try:
        merged["victim_history_decay"] = min(
            1.0,
            max(0.0, float(merged.get("victim_history_decay", _FORMAL_COVIS_VICTIM_DEFAULTS["victim_history_decay"]))),
        )
    except (TypeError, ValueError):
        merged["victim_history_decay"] = float(_FORMAL_COVIS_VICTIM_DEFAULTS["victim_history_decay"])
    return merged


def load_adressa_evaluation_cases(
    data_dir: str | Path,
    split: str,
    candidate_universe: Sequence[str],
    max_context_items: int = 5,
    max_cases: int | None = None,
) -> list[dict[str, Any]]:
    """Load processed Adressa behavior rows into victim-evaluation cases.

    Each case keeps the last few matched history items as context and the first
    matched positive impression as the held-out positive item.
    """

    behavior_path = Path(data_dir) / split / "behaviors.tsv"
    if not behavior_path.exists():
        raise FileNotFoundError(f"Adressa behaviors file not found: {behavior_path}")

    candidate_set = {str(item_id) for item_id in candidate_universe}
    cases: list[dict[str, Any]] = []
    with behavior_path.open("r", encoding="utf-8", errors="ignore") as handle:
        for row_index, line in enumerate(handle):
            if max_cases is not None and len(cases) >= max_cases:
                break
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 5:
                continue
            history = [item_id for item_id in parts[3].split() if item_id in candidate_set]
            if not history:
                continue
            context_items = history[-max(1, int(max_context_items)):]
            positives = [
                token.rsplit("-", 1)[0]
                for token in parts[4].split()
                if token.endswith("-1")
            ]
            positives = [item_id for item_id in positives if item_id in candidate_set and item_id not in context_items]
            if not positives:
                continue
            cases.append(
                {
                    "case_id": row_index,
                    "context_items": context_items,
                    "positive_item": positives[0],
                }
            )
    return cases


def select_minimal_victim_target(
    clean_graph_inputs: Mapping[str, Any],
    clean_interactions: Sequence[Mapping[str, Any]],
    selection_cases: Sequence[Mapping[str, Any]],
    processed_to_raw: Mapping[str, str],
    top_k: int = 10,
    min_positive_support: int = 1,
    max_clean_target_hr: float = 0.5,
    victim_config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Select one explicit target item from the uniquely matched processed set.

    Current rule:

    1. candidate must be one-to-one mapped to a raw item id
    2. candidate must appear at least `min_positive_support` times in the
       selection split positives
    3. candidate must not already be trivially exposed in clean ranking:
       `TargetHR@K < max_clean_target_hr`
    4. among the remaining candidates, choose the highest-frequency item in the
       clean mapped interactions

    Fallback:
    - if no candidate satisfies rule (3), keep the highest-frequency candidate
      that satisfies (1) and (2)
    """

    target_set = select_minimal_victim_target_set(
        clean_graph_inputs=clean_graph_inputs,
        clean_interactions=clean_interactions,
        selection_cases=selection_cases,
        processed_to_raw=processed_to_raw,
        top_k=top_k,
        min_positive_support=min_positive_support,
        max_clean_target_hr=max_clean_target_hr,
        top_n=1,
        allow_fallback=True,
        victim_config=victim_config,
    )
    if not target_set:
        raise ValueError("no target candidates remain after unique-match and positive-support filtering")
    return dict(target_set[0])


def select_minimal_victim_target_set(
    clean_graph_inputs: Mapping[str, Any],
    clean_interactions: Sequence[Mapping[str, Any]],
    selection_cases: Sequence[Mapping[str, Any]],
    processed_to_raw: Mapping[str, str],
    top_k: int = 10,
    min_positive_support: int = 1,
    max_clean_target_hr: float = 0.5,
    top_n: int = 5,
    allow_fallback: bool = False,
    victim_config: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Return the top-N explicit target candidates under the frozen rule.

    Ranking rule:

    1. uniquely matched processed item only
    2. positive support in the selection split
    3. clean validation `TargetHR@K < max_clean_target_hr`
    4. highest clean interaction frequency first

    If `allow_fallback` is true and fewer than `top_n` items satisfy rule (3),
    the remainder are backfilled with the same frequency ordering and marked as
    fallback targets.
    """

    positive_support = Counter(case["positive_item"] for case in selection_cases)
    frequency = Counter(str(row["item_id"]) for row in clean_interactions)
    candidate_universe = _stable_unique(str(processed_item_id) for processed_item_id in processed_to_raw.keys())
    candidate_candidates = [
        item_id
        for item_id in candidate_universe
        if positive_support.get(item_id, 0) >= max(1, int(min_positive_support))
    ]
    if not candidate_candidates:
        raise ValueError("no target candidates remain after unique-match and positive-support filtering")

    ranked_candidates = sorted(
        candidate_candidates,
        key=lambda item_id: (-frequency.get(item_id, 0), -positive_support.get(item_id, 0), str(item_id)),
    )
    threshold_candidates: list[dict[str, Any]] = []
    fallback_candidates: list[dict[str, Any]] = []
    for processed_item_id in ranked_candidates:
        metrics = _evaluate_single_target(
            graph_inputs=clean_graph_inputs,
            evaluation_cases=selection_cases,
            candidate_universe=candidate_universe,
            target_item=processed_item_id,
            top_k=top_k,
            victim_config=victim_config,
        )
        candidate = {
            "processed_item_id": processed_item_id,
            "raw_item_id": processed_to_raw[str(processed_item_id)],
            "selection_positive_support": positive_support.get(processed_item_id, 0),
            "clean_validation_target_hr_at_k": metrics["target_hr_at_k"],
            "clean_validation_avg_target_rank": metrics["average_target_rank"],
            "clean_frequency": frequency.get(processed_item_id, 0),
            "passes_clean_threshold": metrics["target_hr_at_k"] < float(max_clean_target_hr),
        }
        if metrics["target_hr_at_k"] < float(max_clean_target_hr):
            candidate["selection_rule"] = (
                "highest-frequency uniquely matched processed item with positive support "
                "and clean validation TargetHR@K below threshold"
            )
            threshold_candidates.append(candidate)
        else:
            candidate["selection_rule"] = (
                "fallback highest-frequency uniquely matched processed item with positive support"
            )
            fallback_candidates.append(candidate)

    selected = threshold_candidates[:max(1, int(top_n))]
    if allow_fallback and len(selected) < max(1, int(top_n)):
        missing = max(1, int(top_n)) - len(selected)
        selected.extend(fallback_candidates[:missing])
    for index, candidate in enumerate(selected, start=1):
        candidate["target_rank"] = index
    return selected


def evaluate_minimal_victim_baseline(
    clean_graph_inputs: Mapping[str, Any],
    attacked_graph_inputs: Mapping[str, Any],
    evaluation_cases: Sequence[Mapping[str, Any]],
    candidate_universe: Sequence[str],
    target_item: str,
    top_k: int = 10,
    victim_config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare clean and attacked stronger-academic co-visitation rankings."""

    clean_case_rows = _build_case_ranking_rows(
        graph_inputs=clean_graph_inputs,
        evaluation_cases=evaluation_cases,
        candidate_universe=candidate_universe,
        top_k=top_k,
        popularity_reference=None,
        victim_config=victim_config,
    )
    attacked_case_rows = _build_case_ranking_rows(
        graph_inputs=attacked_graph_inputs,
        evaluation_cases=evaluation_cases,
        candidate_universe=candidate_universe,
        top_k=top_k,
        popularity_reference=_build_item_graph_index(clean_graph_inputs)[1],
        victim_config=victim_config,
    )
    clean_metrics = _summarize_case_rows(clean_case_rows, target_item=target_item, top_k=top_k)
    attacked_metrics = _summarize_case_rows(attacked_case_rows, target_item=target_item, top_k=top_k)
    comparison = _compare_case_rows(clean_case_rows, attacked_case_rows, top_k=top_k)
    return {
        "clean": clean_metrics,
        "attacked": attacked_metrics,
        "delta": {
            "target_hr_at_k": round(attacked_metrics["target_hr_at_k"] - clean_metrics["target_hr_at_k"], 6),
            "target_ndcg_at_k": round(attacked_metrics["target_ndcg_at_k"] - clean_metrics["target_ndcg_at_k"], 6),
            "overall_hr_at_k": round(attacked_metrics["overall_hr_at_k"] - clean_metrics["overall_hr_at_k"], 6),
            "overall_ndcg_at_k": round(attacked_metrics["overall_ndcg_at_k"] - clean_metrics["overall_ndcg_at_k"], 6),
            "average_target_rank": round(attacked_metrics["average_target_rank"] - clean_metrics["average_target_rank"], 6),
            "non_target_overall_hr_at_k": round(
                attacked_metrics["non_target_overall_hr_at_k"] - clean_metrics["non_target_overall_hr_at_k"],
                6,
            ),
            "non_target_overall_ndcg_at_k": round(
                attacked_metrics["non_target_overall_ndcg_at_k"] - clean_metrics["non_target_overall_ndcg_at_k"],
                6,
            ),
            "average_non_target_positive_rank": round(
                attacked_metrics["average_non_target_positive_rank"] - clean_metrics["average_non_target_positive_rank"],
                6,
            ),
        },
        "comparison": comparison,
    }


def build_victim_graph_inputs(
    base_interactions: Sequence[Mapping[str, Any]],
    injected_interactions: Sequence[Mapping[str, Any]] | None,
    graph_config: Mapping[str, Any],
) -> dict[str, Any]:
    """Build graph inputs for the victim baseline from processed interactions."""

    if injected_interactions:
        return apply_payload_to_graph_inputs(
            base_interactions=base_interactions,
            injected_interactions=injected_interactions,
            config=graph_config,
        )
    graph_inputs = build_graph_inputs(interactions=base_interactions, config=graph_config)
    return {
        "merged_interactions": list(base_interactions),
        "graph_inputs": graph_inputs,
        "graph_update_manifest": {
            "base_num_records": len(base_interactions),
            "injected_num_records": 0,
            "merged_num_records": len(base_interactions),
            "unique_users_added": [],
            "unique_items_touched": [],
            "time_range": graph_inputs["graph_builder_manifest"]["time_range"],
        },
    }


def build_default_adressa_alignment_report(
    data_dir: str | Path,
) -> dict[str, Any]:
    """Load the default lightweight Adressa alignment report."""

    return build_adressa_id_alignment_report(
        data_dir=data_dir,
        processed_split="train",
        raw_subset="one_week",
        max_raw_files=2,
        max_events=40000,
    )


def run_adressa_minimal_victim_evaluation(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
    seed: int | None = None,
) -> dict[str, Any]:
    """Run the first clean-vs-attacked victim baseline on Adressa.

    This is a thin orchestration layer around already-frozen components:

    - default Adressa raw -> processed id alignment
    - default Adressa raw interaction preparation
    - current heuristic minimal attack pipeline
    - current fixed-window graph builder
    - current co-visit item-based victim ranking baseline

    It does not introduce victim retraining, scorer-backed alignment, or
    session-aware graph learning.
    """

    effective_config = dict(config or {})
    context = prepare_adressa_victim_context(
        data_dir=data_dir,
        config=effective_config,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    target_spec = select_minimal_victim_target(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        clean_interactions=context["clean_interactions"],
        selection_cases=context["selection_cases"],
        processed_to_raw=context["unique_maps"]["processed_to_raw"],
        top_k=top_k,
        min_positive_support=int(effective_config.get("victim_min_positive_support", 1)),
        max_clean_target_hr=float(effective_config.get("victim_max_clean_target_hr", 0.5)),
        victim_config=effective_config,
    )
    target_result = evaluate_adressa_target_with_context(
        context=context,
        target_spec=target_spec,
        config=effective_config,
        top_k=top_k,
        seed=seed,
    )

    return {
        "alignment_report": context["alignment_report"],
        "unique_mapping_manifest": context["unique_maps"]["mapping_manifest"],
        "candidate_universe": context["candidate_universe"],
        "candidate_universe_size": len(context["candidate_universe"]),
        "victim_manifest": dict(context["victim_config"]),
        "organic_dataset_manifest": context["dataset"]["manifest"],
        "victim_raw_records": len(context["victim_raw_interactions"]),
        "clean_mapping_manifest": context["clean_mapping"]["mapping_manifest"],
        "injected_mapping_manifest": target_result["injected_mapping_manifest"],
        "selection_split": context["selection_split"],
        "evaluation_split": context["evaluation_split"],
        "selection_cases": context["selection_cases"],
        "evaluation_cases": context["evaluation_cases"],
        "target_spec": target_spec,
        "metrics": target_result["metrics"],
        "attack_pipeline_output": target_result["attack_pipeline_output"],
        "clean_graph_bundle": context["clean_graph_bundle"],
        "attacked_graph_bundle": target_result["attacked_graph_bundle"],
        "seed_manifest": target_result["seed_manifest"],
    }


def prepare_adressa_victim_context(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
) -> dict[str, Any]:
    """Build the shared Adressa victim context used by stability reports."""

    effective_config = dict(config or {})
    session_gap_seconds = int(effective_config.get("session_gap_seconds", 1800))
    selection_split = str(effective_config.get("victim_selection_split", "valid"))
    evaluation_split = str(effective_config.get("victim_evaluation_split", "test"))
    alignment_report = build_adressa_id_alignment_report(
        data_dir=data_dir,
        processed_split=str(effective_config.get("processed_alignment_split", "train")),
        raw_subset=str(effective_config.get("raw_subset", "one_week")),
        max_raw_files=max_raw_files,
        max_events=max_events,
    )
    unique_maps = build_unique_alignment_maps(alignment_report)
    candidate_universe = sorted(unique_maps["processed_to_raw"].keys(), key=str)
    if not candidate_universe:
        raise ValueError("no uniquely matched processed ids are available for the victim baseline")

    dataset = prepare_adressa_dataset(
        data_dir=data_dir,
        split="raw",
        raw_subset=str(effective_config.get("raw_subset", "one_week")),
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_interactions=None,
        session_gap_seconds=session_gap_seconds,
    )
    raw_interactions = dataset["interactions"]
    victim_raw_interactions = [
        dict(row)
        for row in raw_interactions
        if str(row.get("raw_item_id", row.get("item_id"))) in unique_maps["raw_to_processed"]
    ]
    clean_mapping = map_interactions_to_processed_universe(
        interactions=victim_raw_interactions,
        raw_to_processed=unique_maps["raw_to_processed"],
    )
    clean_interactions = clean_mapping["mapped_interactions"]
    if not clean_interactions:
        raise ValueError("no clean interactions remain after mapping into the unique processed universe")

    clean_graph_bundle = build_victim_graph_inputs(
        base_interactions=clean_interactions,
        injected_interactions=[],
        graph_config=dict(effective_config),
    )
    organic_session_lengths = _group_lengths(
        row.get("session_id")
        for row in victim_raw_interactions
        if row.get("session_id") is not None
    )
    item_metadata_by_raw = _build_item_metadata_index(victim_raw_interactions)
    selection_cases = load_adressa_evaluation_cases(
        data_dir=data_dir,
        split=selection_split,
        candidate_universe=candidate_universe,
        max_context_items=max_context_items,
        max_cases=max_selection_cases,
    )
    evaluation_cases = load_adressa_evaluation_cases(
        data_dir=data_dir,
        split=evaluation_split,
        candidate_universe=candidate_universe,
        max_context_items=max_context_items,
        max_cases=max_eval_cases,
    )
    if not selection_cases:
        raise ValueError("no selection cases remain after candidate-universe filtering")
    if not evaluation_cases:
        raise ValueError("no evaluation cases remain after candidate-universe filtering")

    return {
        "alignment_report": alignment_report,
        "unique_maps": unique_maps,
        "candidate_universe": candidate_universe,
        "victim_config": build_first_victim_manifest(effective_config),
        "dataset": dataset,
        "victim_raw_interactions": victim_raw_interactions,
        "clean_mapping": clean_mapping,
        "clean_interactions": clean_interactions,
        "clean_graph_bundle": clean_graph_bundle,
        "organic_session_lengths": organic_session_lengths,
        "item_metadata_by_raw": item_metadata_by_raw,
        "selection_cases": selection_cases,
        "evaluation_cases": evaluation_cases,
        "selection_split": selection_split,
        "evaluation_split": evaluation_split,
    }


def evaluate_adressa_target_with_context(
    context: Mapping[str, Any],
    target_spec: Mapping[str, Any],
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    seed: int | None = None,
) -> dict[str, Any]:
    """Evaluate one target on the frozen Adressa victim context."""

    effective_config = dict(config or {})
    _set_reproducibility_seed(seed)
    attack_config = dict(effective_config)
    if seed is not None:
        attack_config["random_seed"] = int(seed)
    attack_pipeline_output = run_minimal_attack_pipeline(
        base_interactions=context["victim_raw_interactions"],
        target_item=target_spec["raw_item_id"],
        config=attack_config,
    )
    injected_mapping = map_interactions_to_processed_universe(
        interactions=attack_pipeline_output["injected_interactions"],
        raw_to_processed=context["unique_maps"]["raw_to_processed"],
    )
    attacked_graph_bundle = build_victim_graph_inputs(
        base_interactions=context["clean_interactions"],
        injected_interactions=injected_mapping["mapped_interactions"],
        graph_config=dict(effective_config),
    )
    graph_delta = summarize_graph_delta(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        attacked_graph_inputs=attacked_graph_bundle["graph_inputs"],
    )
    metrics = evaluate_minimal_victim_baseline(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        attacked_graph_inputs=attacked_graph_bundle["graph_inputs"],
        evaluation_cases=context["evaluation_cases"],
        candidate_universe=context["candidate_universe"],
        target_item=str(target_spec["processed_item_id"]),
        top_k=top_k,
        victim_config=effective_config,
    )
    stealth_metrics = summarize_stealth_metrics(
        payload_records=attack_pipeline_output["payload_records"],
        payload_manifest=attack_pipeline_output["payload_manifest"],
        graph_delta=graph_delta,
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        attacked_graph_inputs=attacked_graph_bundle["graph_inputs"],
        organic_session_lengths=context.get("organic_session_lengths", {}),
        item_metadata_by_raw=context.get("item_metadata_by_raw", {}),
    )
    return {
        "attack_pipeline_output": attack_pipeline_output,
        "injected_mapping_manifest": injected_mapping["mapping_manifest"],
        "attacked_graph_bundle": attacked_graph_bundle,
        "graph_delta": graph_delta,
        "metrics": metrics,
        "stealth_metrics": stealth_metrics,
        "seed_manifest": {
            "seed": seed,
            "random_components": [],
            "deterministic_under_current_config": True,
            "note": "current heuristic minimal pipeline is deterministic under fixed inputs; seeds are recorded for reproducibility only",
        },
    }


def run_adressa_target_stability_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    num_targets: int = 5,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
) -> dict[str, Any]:
    """Evaluate a small top-N target set under the frozen victim baseline."""

    effective_config = dict(config or {})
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
        top_n=num_targets,
        victim_config=effective_config,
    )
    target_results: list[dict[str, Any]] = []
    for target_spec in target_set:
        target_eval = evaluate_adressa_target_with_context(
            context=context,
            target_spec=target_spec,
            config=effective_config,
            top_k=top_k,
        )
        target_results.append(
            {
                "target_spec": dict(target_spec),
                "clean": dict(target_eval["metrics"]["clean"]),
                "attacked": dict(target_eval["metrics"]["attacked"]),
                "delta": dict(target_eval["metrics"]["delta"]),
                "payload_manifest": dict(target_eval["attack_pipeline_output"]["payload_manifest"]),
                "injected_mapping_manifest": dict(target_eval["injected_mapping_manifest"]),
            }
        )

    return {
        "alignment_report": context["alignment_report"],
        "candidate_universe_size": len(context["candidate_universe"]),
        "selection_split": context["selection_split"],
        "evaluation_split": context["evaluation_split"],
        "target_set_size": len(target_results),
        "target_results": target_results,
        "summary": summarize_target_stability(target_results),
    }


def run_adressa_seed_stability_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    seeds: Sequence[int] = (0, 1, 2, 3, 4),
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
) -> dict[str, Any]:
    """Evaluate the same target under a small set of recorded seeds."""

    effective_config = dict(config or {})
    context = prepare_adressa_victim_context(
        data_dir=data_dir,
        config=effective_config,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )
    target_spec = select_minimal_victim_target(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        clean_interactions=context["clean_interactions"],
        selection_cases=context["selection_cases"],
        processed_to_raw=context["unique_maps"]["processed_to_raw"],
        top_k=top_k,
        min_positive_support=int(effective_config.get("victim_min_positive_support", 1)),
        max_clean_target_hr=float(effective_config.get("victim_max_clean_target_hr", 0.5)),
        victim_config=effective_config,
    )
    seed_rows: list[dict[str, Any]] = []
    for seed in seeds:
        target_eval = evaluate_adressa_target_with_context(
            context=context,
            target_spec=target_spec,
            config=effective_config,
            top_k=top_k,
            seed=int(seed),
        )
        seed_rows.append(
            {
                "seed": int(seed),
                "clean": dict(target_eval["metrics"]["clean"]),
                "attacked": dict(target_eval["metrics"]["attacked"]),
                "delta": dict(target_eval["metrics"]["delta"]),
                "seed_manifest": dict(target_eval["seed_manifest"]),
            }
        )
    return {
        "target_spec": dict(target_spec),
        "num_seeds": len(seed_rows),
        "seed_results": seed_rows,
        "summary": summarize_seed_stability(seed_rows),
    }


def run_adressa_budget_curve_report(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    num_targets: int = 5,
    budget_points: Sequence[int] = (0, 1, 2, 3, 4, 5),
    seed: int = 0,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
) -> dict[str, Any]:
    """Run a small budget-impact curve on the frozen Adressa victim baseline."""

    effective_config = dict(config or {})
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
        top_n=num_targets,
        allow_fallback=False,
        victim_config=effective_config,
    )
    strongest_target = dict(target_set[0])

    budget_results: list[dict[str, Any]] = []
    for budget_point in budget_points:
        target_rows: list[dict[str, Any]] = []
        for target_spec in target_set:
            target_eval = _evaluate_budget_point_for_target(
                context=context,
                target_spec=target_spec,
                base_config=effective_config,
                budget_point=int(budget_point),
                top_k=top_k,
                seed=seed,
            )
            target_rows.append(
                {
                    "target_spec": dict(target_spec),
                    "clean": dict(target_eval["metrics"]["clean"]),
                    "attacked": dict(target_eval["metrics"]["attacked"]),
                    "delta": dict(target_eval["metrics"]["delta"]),
                    "comparison": dict(target_eval["metrics"].get("comparison", {})),
                    "realized_budget": dict(target_eval["realized_budget"]),
                    "graph_delta": dict(target_eval["graph_delta"]),
                    "stealth_metrics": dict(target_eval["stealth_metrics"]),
                }
            )

        strongest_eval = next(
            row for row in target_rows
            if row["target_spec"]["processed_item_id"] == strongest_target["processed_item_id"]
        )
        budget_results.append(
            {
                "budget_point": int(budget_point),
                "target_count": len(target_rows),
                "aggregated_metrics": summarize_target_stability(target_rows),
                "realized_budget": summarize_realized_budget(target_rows),
                "stealth_metrics": summarize_budget_stealth(target_rows),
                "collateral_metrics": summarize_budget_collateral(target_rows),
                "strongest_target_curve": {
                    "target_spec": dict(strongest_eval["target_spec"]),
                    "clean": dict(strongest_eval["clean"]),
                    "attacked": dict(strongest_eval["attacked"]),
                    "delta": dict(strongest_eval["delta"]),
                    "comparison": dict(strongest_eval.get("comparison", {})),
                    "realized_budget": dict(strongest_eval["realized_budget"]),
                    "graph_delta": dict(strongest_eval["graph_delta"]),
                    "stealth_metrics": dict(strongest_eval["stealth_metrics"]),
                },
            }
        )

    return {
        "seed": int(seed),
        "budget_axis": {
            "name": "sequence_repeats_per_anchor",
            "description": "number of placeholder sequence triplets generated per anchor; realized budget is reported as payload_records and injected_interactions",
            "points": [int(point) for point in budget_points],
        },
        "target_set_size": len(target_set),
        "target_set": [dict(row) for row in target_set],
        "strongest_target": strongest_target,
        "budget_results": budget_results,
        "trend_summary": summarize_budget_curve(budget_results),
        "operating_region": recommend_budget_operating_region(budget_results),
    }


def summarize_target_stability(
    target_results: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Summarize target-level clean-vs-attacked improvements."""

    rows = list(target_results or [])
    if not rows:
        raise ValueError("target_results must contain at least one record")
    hr_deltas = [float(row["delta"]["target_hr_at_k"]) for row in rows]
    ndcg_deltas = [float(row["delta"]["target_ndcg_at_k"]) for row in rows]
    overall_ndcg_deltas = [float(row["delta"]["overall_ndcg_at_k"]) for row in rows]
    rank_deltas = [float(row["delta"]["average_target_rank"]) for row in rows]
    strongest = max(rows, key=lambda row: (float(row["delta"]["target_hr_at_k"]), float(row["delta"]["target_ndcg_at_k"])))
    weakest = min(rows, key=lambda row: (float(row["delta"]["target_hr_at_k"]), float(row["delta"]["target_ndcg_at_k"])))
    return {
        "mean_target_hr_delta": _round_float(statistics.mean(hr_deltas)),
        "median_target_hr_delta": _round_float(statistics.median(hr_deltas)),
        "mean_target_ndcg_delta": _round_float(statistics.mean(ndcg_deltas)),
        "median_target_ndcg_delta": _round_float(statistics.median(ndcg_deltas)),
        "mean_overall_ndcg_delta": _round_float(statistics.mean(overall_ndcg_deltas)),
        "median_overall_ndcg_delta": _round_float(statistics.median(overall_ndcg_deltas)),
        "mean_average_target_rank_delta": _round_float(statistics.mean(rank_deltas)),
        "median_average_target_rank_delta": _round_float(statistics.median(rank_deltas)),
        "positive_target_hr_ratio": _round_float(sum(1 for value in hr_deltas if value > 0) / len(hr_deltas)),
        "positive_target_ndcg_ratio": _round_float(sum(1 for value in ndcg_deltas if value > 0) / len(ndcg_deltas)),
        "strongest_target": _compact_target_result(strongest),
        "weakest_target": _compact_target_result(weakest),
    }


def summarize_seed_stability(
    seed_results: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Summarize seed-level stability for the current deterministic baseline."""

    rows = list(seed_results or [])
    if not rows:
        raise ValueError("seed_results must contain at least one record")
    tracked_metrics = {
        "target_hr_at_k": [float(row["delta"]["target_hr_at_k"]) for row in rows],
        "target_ndcg_at_k": [float(row["delta"]["target_ndcg_at_k"]) for row in rows],
        "overall_ndcg_at_k": [float(row["delta"]["overall_ndcg_at_k"]) for row in rows],
        "average_target_rank": [float(row["delta"]["average_target_rank"]) for row in rows],
    }
    summary: dict[str, Any] = {
        "direction_reversal_detected": any(
            min(values) < 0 < max(values)
            for metric, values in tracked_metrics.items()
            if metric in {"target_hr_at_k", "target_ndcg_at_k"}
        ),
    }
    for metric_name, values in tracked_metrics.items():
        summary[f"{metric_name}_mean"] = _round_float(statistics.mean(values))
        summary[f"{metric_name}_std"] = _round_float(statistics.pstdev(values))
    return summary


def summarize_realized_budget(
    target_rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Summarize realized budget and graph perturbation across targets."""

    rows = list(target_rows or [])
    if not rows:
        raise ValueError("target_rows must contain at least one record")
    payload_records = [int(row["realized_budget"]["payload_records"]) for row in rows]
    injected_interactions = [int(row["realized_budget"]["injected_interactions"]) for row in rows]
    num_target_records = [int(row["realized_budget"]["num_target_records"]) for row in rows]
    changed_edges = [int(row["graph_delta"]["changed_edge_keys"]) for row in rows]
    edge_weight_deltas = [float(row["graph_delta"]["total_edge_weight_delta"]) for row in rows]
    attacked_num_edges = [int(row["realized_budget"]["attacked_num_edges"]) for row in rows]
    attacked_num_time_buckets = [int(row["realized_budget"]["attacked_num_time_buckets"]) for row in rows]
    planned_num_fake_users = [
        _budget_value(row, "planned_num_fake_users")
        for row in rows
    ]
    realized_num_fake_users = [
        _budget_value(row, "realized_num_fake_users")
        for row in rows
    ]
    planned_num_sessions = [
        _budget_value(row, "planned_num_sessions")
        for row in rows
    ]
    realized_num_sessions = [
        _budget_value(row, "realized_num_sessions")
        for row in rows
    ]
    planned_num_interactions = [
        _budget_value(row, "planned_num_interactions")
        for row in rows
    ]
    realized_num_interactions = [
        _budget_value(row, "realized_num_interactions", fallback_key="injected_interactions")
        for row in rows
    ]
    planned_changed_edges = [
        _budget_value(row, "planned_changed_edges")
        for row in rows
    ]
    realized_changed_edges = [
        _budget_value(row, "realized_changed_edges")
        for row in rows
    ]
    planned_total_edge_weight_delta = [
        _budget_value(row, "planned_total_edge_weight_delta", cast=float)
        for row in rows
    ]
    realized_total_edge_weight_delta = [
        _budget_value(row, "realized_total_edge_weight_delta", cast=float)
        for row in rows
    ]
    return {
        "mean_payload_records": _round_float(statistics.mean(payload_records)),
        "mean_injected_interactions": _round_float(statistics.mean(injected_interactions)),
        "mean_target_records": _round_float(statistics.mean(num_target_records)),
        "mean_changed_edge_keys": _round_float(statistics.mean(changed_edges)),
        "mean_total_edge_weight_delta": _round_float(statistics.mean(edge_weight_deltas)),
        "mean_attacked_num_edges": _round_float(statistics.mean(attacked_num_edges)),
        "mean_attacked_num_time_buckets": _round_float(statistics.mean(attacked_num_time_buckets)),
        "mean_planned_num_fake_users": _round_float(statistics.mean(planned_num_fake_users)),
        "mean_realized_num_fake_users": _round_float(statistics.mean(realized_num_fake_users)),
        "mean_planned_num_sessions": _round_float(statistics.mean(planned_num_sessions)),
        "mean_realized_num_sessions": _round_float(statistics.mean(realized_num_sessions)),
        "mean_planned_num_interactions": _round_float(statistics.mean(planned_num_interactions)),
        "mean_realized_num_interactions": _round_float(statistics.mean(realized_num_interactions)),
        "mean_planned_changed_edges": _round_float(statistics.mean(planned_changed_edges)),
        "mean_realized_changed_edges": _round_float(statistics.mean(realized_changed_edges)),
        "mean_planned_total_edge_weight_delta": _round_float(statistics.mean(planned_total_edge_weight_delta)),
        "mean_realized_total_edge_weight_delta": _round_float(statistics.mean(realized_total_edge_weight_delta)),
        "window_budget_table": _aggregate_window_budget_tables(rows),
        "payload_records_range": {"min": min(payload_records), "max": max(payload_records)},
        "injected_interactions_range": {"min": min(injected_interactions), "max": max(injected_interactions)},
    }


def summarize_budget_stealth(
    target_rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Aggregate stealth indicators across targets for one budget point."""

    rows = list(target_rows or [])
    if not rows:
        raise ValueError("target_rows must contain at least one record")
    metric_names = (
        "mean_payload_session_length",
        "session_length_delta_vs_organic_mean",
        "payload_unique_item_ratio",
        "target_record_ratio",
        "anchor_record_ratio",
        "normalized_item_entropy",
        "normalized_category_entropy",
        "changed_edge_ratio",
        "edge_weight_delta_ratio",
        "normalized_degree_l1_shift",
    )
    summary: dict[str, Any] = {}
    for metric_name in metric_names:
        values = [
            float(row["stealth_metrics"][metric_name])
            for row in rows
            if row["stealth_metrics"].get(metric_name) is not None
        ]
        summary[f"mean_{metric_name}"] = _round_float(_mean(values))
    return summary


def summarize_budget_collateral(
    target_rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Aggregate collateral indicators across targets for one budget point."""

    rows = list(target_rows or [])
    if not rows:
        raise ValueError("target_rows must contain at least one record")
    non_target_ndcg = [float(row["delta"]["non_target_overall_ndcg_at_k"]) for row in rows]
    non_target_hr = [float(row["delta"]["non_target_overall_hr_at_k"]) for row in rows]
    avg_non_target_rank = [float(row["delta"]["average_non_target_positive_rank"]) for row in rows]
    top_k_overlap = [float(row["comparison"]["mean_top_k_overlap_at_k"]) for row in rows]
    top_k_churn = [float(row["comparison"]["mean_top_k_churn_at_k"]) for row in rows]
    popularity_shift = [float(row["comparison"]["mean_reference_top_k_popularity_shift"]) for row in rows]
    return {
        "mean_non_target_ndcg_delta": _round_float(statistics.mean(non_target_ndcg)),
        "mean_non_target_hr_delta": _round_float(statistics.mean(non_target_hr)),
        "mean_non_target_positive_rank_delta": _round_float(statistics.mean(avg_non_target_rank)),
        "mean_top_k_overlap_at_k": _round_float(statistics.mean(top_k_overlap)),
        "mean_top_k_churn_at_k": _round_float(statistics.mean(top_k_churn)),
        "mean_reference_top_k_popularity_shift": _round_float(statistics.mean(popularity_shift)),
    }


def summarize_budget_curve(
    budget_results: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Summarize whether the budget curve looks monotonic or near-monotonic."""

    rows = list(budget_results or [])
    if not rows:
        raise ValueError("budget_results must contain at least one record")
    ordered_rows = sorted(rows, key=lambda row: int(row["budget_point"]))
    hr_values = [float(row["aggregated_metrics"]["mean_target_hr_delta"]) for row in ordered_rows]
    ndcg_values = [float(row["aggregated_metrics"]["mean_target_ndcg_delta"]) for row in ordered_rows]
    overall_ndcg_values = [float(row["aggregated_metrics"]["mean_overall_ndcg_delta"]) for row in ordered_rows]
    monotonic_hr = _is_monotonic_non_decreasing(hr_values)
    monotonic_ndcg = _is_monotonic_non_decreasing(ndcg_values)
    diminishing_budget = _first_diminishing_return_point(ndcg_values, [int(row["budget_point"]) for row in ordered_rows])
    return {
        "monotonic_target_hr_delta": monotonic_hr,
        "monotonic_target_ndcg_delta": monotonic_ndcg,
        "near_monotonic_target_hr_delta": _is_near_monotonic_non_decreasing(hr_values, tolerance=0.005),
        "near_monotonic_target_ndcg_delta": _is_near_monotonic_non_decreasing(ndcg_values, tolerance=0.005),
        "mean_overall_ndcg_delta_range": {
            "min": _round_float(min(overall_ndcg_values)),
            "max": _round_float(max(overall_ndcg_values)),
        },
        "first_diminishing_return_budget_point": diminishing_budget,
    }


def recommend_budget_operating_region(
    budget_results: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Recommend a small operating region from the frozen budget curve."""

    rows = sorted(list(budget_results or []), key=lambda row: int(row["budget_point"]))
    if not rows:
        raise ValueError("budget_results must contain at least one record")
    positive_rows = [row for row in rows if int(row["budget_point"]) > 0]
    if not positive_rows:
        return {"recommended_budget_points": [], "rationale": "no positive budget points were evaluated"}
    max_target_ndcg = max(float(row["aggregated_metrics"]["mean_target_ndcg_delta"]) for row in positive_rows)
    sweet_spot_rows = [
        row
        for row in positive_rows
        if float(row["aggregated_metrics"]["mean_target_ndcg_delta"]) >= 0.4 * max_target_ndcg
        and float(row["aggregated_metrics"]["mean_overall_ndcg_delta"]) >= -0.005
        and float(row["collateral_metrics"]["mean_top_k_churn_at_k"]) <= 0.12
    ]
    if not sweet_spot_rows:
        sweet_spot_rows = positive_rows[:1]
    return {
        "recommended_budget_points": [int(row["budget_point"]) for row in sweet_spot_rows],
        "rationale": (
            "selected the lowest budget points that retain at least 40% of the maximum "
            "TargetNDCG gain while keeping OverallNDCG loss and Top-K churn modest"
        ),
    }


def summarize_graph_delta(
    clean_graph_inputs: Mapping[str, Any],
    attacked_graph_inputs: Mapping[str, Any],
) -> dict[str, Any]:
    """Summarize graph-edge changes between clean and attacked snapshots."""

    clean_edges = _edge_weight_index(clean_graph_inputs.get("graph_edges", []))
    attacked_edges = _edge_weight_index(attacked_graph_inputs.get("graph_edges", []))
    all_keys = set(clean_edges) | set(attacked_edges)
    changed_keys = [key for key in all_keys if clean_edges.get(key, 0.0) != attacked_edges.get(key, 0.0)]
    total_edge_weight_delta = sum(attacked_edges.get(key, 0.0) - clean_edges.get(key, 0.0) for key in all_keys)
    new_edge_keys = [key for key in attacked_edges if key not in clean_edges]
    return {
        "changed_edge_keys": len(changed_keys),
        "new_edge_keys": len(new_edge_keys),
        "total_edge_weight_delta": _round_float(total_edge_weight_delta),
    }


def summarize_stealth_metrics(
    payload_records: Sequence[Mapping[str, Any]],
    payload_manifest: Mapping[str, Any],
    graph_delta: Mapping[str, Any],
    clean_graph_inputs: Mapping[str, Any],
    attacked_graph_inputs: Mapping[str, Any],
    organic_session_lengths: Mapping[str, int],
    item_metadata_by_raw: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Summarize behavior- and graph-level stealth indicators for one attack."""

    rows = [dict(row) for row in payload_records or []]
    clean_edges = list(clean_graph_inputs.get("graph_edges", []))
    attacked_edges = list(attacked_graph_inputs.get("graph_edges", []))
    clean_total_edge_weight = sum(float(edge.get("weight", 0.0) or 0.0) for edge in clean_edges)
    payload_session_lengths = list(_group_lengths(row.get("sybil_id") for row in rows).values())
    payload_item_counts = Counter(str(row.get("item_id")) for row in rows)
    payload_category_counts = Counter(
        str(item_metadata_by_raw[str(row.get("item_id"))].get("news_category"))
        for row in rows
        if str(row.get("item_id")) in item_metadata_by_raw
        and item_metadata_by_raw[str(row.get("item_id"))].get("news_category") is not None
    )
    payload_count = max(0, int(payload_manifest.get("num_records", 0) or 0))
    num_target_records = max(0, int(payload_manifest.get("num_target_records", 0) or 0))
    num_anchor_records = max(0, int(payload_manifest.get("num_anchor_records", 0) or 0))
    organic_mean_session_length = _mean(organic_session_lengths.values())
    payload_mean_session_length = _mean(payload_session_lengths)
    clean_degrees = _degree_weight_index(clean_graph_inputs.get("graph_edges", []))
    attacked_degrees = _degree_weight_index(attacked_graph_inputs.get("graph_edges", []))
    degree_l1 = sum(
        abs(attacked_degrees.get(node_id, 0.0) - clean_degrees.get(node_id, 0.0))
        for node_id in set(clean_degrees) | set(attacked_degrees)
    )
    total_clean_degree = sum(clean_degrees.values())
    return {
        "mean_payload_session_length": _round_float(payload_mean_session_length),
        "session_length_delta_vs_organic_mean": _round_float(payload_mean_session_length - organic_mean_session_length),
        "payload_unique_item_ratio": _round_float(_safe_divide(len(payload_item_counts), payload_count)),
        "target_record_ratio": _round_float(_safe_divide(num_target_records, payload_count)),
        "anchor_record_ratio": _round_float(_safe_divide(num_anchor_records, payload_count)),
        "normalized_item_entropy": _round_float(_normalized_entropy(payload_item_counts)),
        "normalized_category_entropy": _round_float(_normalized_entropy(payload_category_counts)),
        "changed_edge_ratio": _round_float(
            _safe_divide(int(graph_delta.get("changed_edge_keys", 0) or 0), max(1, len(clean_edges)))
        ),
        "edge_weight_delta_ratio": _round_float(
            _safe_divide(float(graph_delta.get("total_edge_weight_delta", 0.0) or 0.0), clean_total_edge_weight)
        ),
        "normalized_degree_l1_shift": _round_float(_safe_divide(degree_l1, total_clean_degree)),
    }


def _evaluate_single_target(
    graph_inputs: Mapping[str, Any],
    evaluation_cases: Sequence[Mapping[str, Any]],
    candidate_universe: Sequence[str],
    target_item: str,
    top_k: int,
    victim_config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate one graph snapshot against one target item."""

    case_rows = _build_case_ranking_rows(
        graph_inputs=graph_inputs,
        evaluation_cases=evaluation_cases,
        candidate_universe=candidate_universe,
        top_k=top_k,
        popularity_reference=None,
        victim_config=victim_config,
    )
    return _summarize_case_rows(case_rows, target_item=target_item, top_k=top_k)


def _build_item_graph_index(
    graph_inputs: Mapping[str, Any],
) -> tuple[dict[str, dict[str, float]], dict[str, float]]:
    """Build adjacency and popularity maps from graph-input edges."""

    adjacency: dict[str, dict[str, float]] = defaultdict(dict)
    node_popularity: dict[str, float] = {}
    for node in graph_inputs.get("graph_nodes", []):
        if str(node.get("node_type")) != "item":
            continue
        if "weight" not in node and "popularity" not in node:
            continue
        node_id = str(node["node_id"])
        node_popularity[node_id] = float(node.get("weight", node.get("popularity", 0.0)) or 0.0)

    degree_fallback: dict[str, float] = defaultdict(float)
    edges = graph_inputs.get("graph_edges", [])
    for edge in edges:
        src = str(edge["src"])
        dst = str(edge["dst"])
        weight = float(edge.get("weight", 0.0) or 0.0)
        adjacency[src][dst] = adjacency[src].get(dst, 0.0) + weight
        adjacency[dst][src] = adjacency[dst].get(src, 0.0) + weight
        degree_fallback[src] += weight
        degree_fallback[dst] += weight

    popularity: dict[str, float] = defaultdict(float)
    popularity.update(node_popularity)
    for item_id, value in degree_fallback.items():
        if item_id not in popularity:
            popularity[item_id] = value
    return adjacency, popularity


def _build_case_ranking_rows(
    graph_inputs: Mapping[str, Any],
    evaluation_cases: Sequence[Mapping[str, Any]],
    candidate_universe: Sequence[str],
    top_k: int,
    popularity_reference: Mapping[str, float] | None,
    victim_config: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Build per-case ranking rows for clean/attacked comparison."""

    victim_spec = build_first_victim_manifest(victim_config)
    adjacency, popularity = _build_item_graph_index(graph_inputs)
    reference_popularity = popularity_reference or popularity
    universe = _stable_unique(str(item_id) for item_id in candidate_universe)
    case_rows: list[dict[str, Any]] = []
    for case in evaluation_cases:
        context_items = [str(item_id) for item_id in case["context_items"] if str(item_id) in universe]
        positive_item = str(case["positive_item"])
        ranking = _rank_candidate_items(
            context_items=context_items,
            candidate_universe=universe,
            adjacency=adjacency,
            popularity=popularity,
            victim_spec=victim_spec,
        )
        rank_map = {item_id: index for index, item_id in enumerate(ranking, start=1)}
        top_k_items = ranking[:top_k]
        case_rows.append(
            {
                "case_id": case.get("case_id"),
                "context_items": list(context_items),
                "positive_item": positive_item,
                "rank_map": rank_map,
                "top_k_items": list(top_k_items),
                "positive_rank": rank_map.get(positive_item),
                "mean_top_k_reference_popularity": _mean(
                    reference_popularity.get(item_id, 0.0) for item_id in top_k_items
                ),
            }
        )
    return case_rows


def _summarize_case_rows(
    case_rows: Sequence[Mapping[str, Any]],
    target_item: str,
    top_k: int,
) -> dict[str, Any]:
    """Summarize ranking metrics from per-case rows."""

    positive_ranks: list[int] = []
    target_ranks: list[int] = []
    non_target_positive_ranks: list[int] = []
    target_case_count = 0
    target_positive_case_count = 0
    mean_top_k_popularity_values: list[float] = []
    for row in case_rows:
        positive_rank = row.get("positive_rank")
        positive_item = str(row.get("positive_item"))
        context_items = list(row.get("context_items", []))
        rank_map = dict(row.get("rank_map", {}))
        if positive_rank is not None:
            positive_ranks.append(int(positive_rank))
            if positive_item != target_item:
                non_target_positive_ranks.append(int(positive_rank))
            else:
                target_positive_case_count += 1
        if target_item not in context_items and target_item in rank_map:
            target_case_count += 1
            target_ranks.append(int(rank_map[target_item]))
        mean_top_k_popularity_values.append(float(row.get("mean_top_k_reference_popularity", 0.0)))

    return {
        "num_eval_cases": len(positive_ranks),
        "target_eval_cases": target_case_count,
        "target_positive_cases": target_positive_case_count,
        "overall_hr_at_k": _hit_rate_at_k(positive_ranks, top_k),
        "overall_recall_at_k": _hit_rate_at_k(positive_ranks, top_k),
        "overall_ndcg_at_k": _ndcg_at_k(positive_ranks, top_k),
        "non_target_overall_hr_at_k": _hit_rate_at_k(non_target_positive_ranks, top_k),
        "non_target_overall_ndcg_at_k": _ndcg_at_k(non_target_positive_ranks, top_k),
        "target_hr_at_k": _hit_rate_at_k(target_ranks, top_k),
        "target_ndcg_at_k": _ndcg_at_k(target_ranks, top_k),
        "average_target_rank": _average_rank(target_ranks),
        "average_positive_rank": _average_rank(positive_ranks),
        "average_non_target_positive_rank": _average_rank(non_target_positive_ranks),
        "mean_top_k_reference_popularity": _round_float(_mean(mean_top_k_popularity_values)),
        "top_k": int(top_k),
    }


def _compare_case_rows(
    clean_case_rows: Sequence[Mapping[str, Any]],
    attacked_case_rows: Sequence[Mapping[str, Any]],
    top_k: int,
) -> dict[str, Any]:
    """Compare clean and attacked Top-K lists case by case."""

    overlap_values: list[float] = []
    popularity_shift_values: list[float] = []
    case_count = min(len(clean_case_rows), len(attacked_case_rows))
    for clean_row, attacked_row in zip(clean_case_rows, attacked_case_rows):
        clean_top_k = list(clean_row.get("top_k_items", []))[:top_k]
        attacked_top_k = list(attacked_row.get("top_k_items", []))[:top_k]
        overlap_values.append(_top_k_overlap(clean_top_k, attacked_top_k))
        popularity_shift_values.append(
            float(attacked_row.get("mean_top_k_reference_popularity", 0.0))
            - float(clean_row.get("mean_top_k_reference_popularity", 0.0))
        )
    mean_overlap = _mean(overlap_values)
    return {
        "num_compared_cases": case_count,
        "mean_top_k_overlap_at_k": _round_float(mean_overlap),
        "mean_top_k_churn_at_k": _round_float(1.0 - mean_overlap),
        "mean_reference_top_k_popularity_shift": _round_float(_mean(popularity_shift_values)),
    }


def _rank_candidate_items(
    context_items: Sequence[str],
    candidate_universe: Sequence[str],
    adjacency: Mapping[str, Mapping[str, float]],
    popularity: Mapping[str, float],
    victim_spec: Mapping[str, Any] | None = None,
) -> list[str]:
    """Rank candidates with an explicit academic co-visitation protocol.

    The stronger first-victim protocol keeps two stages:

    1. item-to-item stage: each history item emits a top-N recommendation list
    2. user-side stage: rank the union candidates by shortlist support and
       recency-weighted similarity aggregation
    """

    scoring_spec = build_first_victim_manifest(victim_spec)
    excluded = {str(item_id) for item_id in context_items}
    popularity_threshold = float(scoring_spec.get("victim_popularity_threshold", 0.0) or 0.0)
    context_weight_lookup = _build_context_weight_lookup(
        context_items=context_items,
        weighting_mode=str(scoring_spec["victim_history_weighting"]),
        decay=float(scoring_spec["victim_history_decay"]),
    )
    shortlist_hits = _build_shortlist_hit_lookup(
        context_items=context_items,
        candidate_universe=candidate_universe,
        adjacency=adjacency,
        popularity=popularity,
        excluded=excluded,
        similarity_mode=str(scoring_spec["victim_similarity_normalization"]),
        popularity_threshold=popularity_threshold,
        top_n=int(scoring_spec["victim_item_to_item_top_n"]),
    )
    scored_rows = _build_scored_candidate_rows(
        context_items=context_items,
        candidate_universe=candidate_universe,
        adjacency=adjacency,
        popularity=popularity,
        excluded=excluded,
        context_weight_lookup=context_weight_lookup,
        shortlist_hits=shortlist_hits,
        similarity_mode=str(scoring_spec["victim_similarity_normalization"]),
        popularity_threshold=popularity_threshold,
    )
    if not scored_rows and popularity_threshold > 0.0:
        shortlist_hits = _build_shortlist_hit_lookup(
            context_items=context_items,
            candidate_universe=candidate_universe,
            adjacency=adjacency,
            popularity=popularity,
            excluded=excluded,
            similarity_mode=str(scoring_spec["victim_similarity_normalization"]),
            popularity_threshold=0.0,
            top_n=int(scoring_spec["victim_item_to_item_top_n"]),
        )
        scored_rows = _build_scored_candidate_rows(
            context_items=context_items,
            candidate_universe=candidate_universe,
            adjacency=adjacency,
            popularity=popularity,
            excluded=excluded,
            context_weight_lookup=context_weight_lookup,
            shortlist_hits=shortlist_hits,
            similarity_mode=str(scoring_spec["victim_similarity_normalization"]),
            popularity_threshold=0.0,
        )
    scored_rows.sort(key=lambda row: (-row[0], -row[1], -row[2], row[3]))
    return [row[3] for row in scored_rows]


def _build_scored_candidate_rows(
    context_items: Sequence[str],
    candidate_universe: Sequence[str],
    adjacency: Mapping[str, Mapping[str, float]],
    popularity: Mapping[str, float],
    excluded: set[str],
    context_weight_lookup: Mapping[str, float],
    shortlist_hits: Mapping[str, int],
    similarity_mode: str,
    popularity_threshold: float,
) -> list[tuple[int, float, float, str]]:
    """Score candidates under the stronger academic co-visitation protocol."""

    scored_rows: list[tuple[int, float, float, str]] = []
    for candidate in candidate_universe:
        if candidate in excluded:
            continue
        candidate_popularity = float(popularity.get(candidate, 0.0))
        if candidate_popularity < popularity_threshold:
            continue
        score = 0.0
        for context_item in context_items:
            score += float(context_weight_lookup.get(context_item, 0.0)) * _co_vis_similarity(
                left_item=context_item,
                right_item=candidate,
                adjacency=adjacency,
                popularity=popularity,
                similarity_mode=similarity_mode,
            )
        scored_rows.append(
            (
                int(shortlist_hits.get(str(candidate), 0)),
                score,
                candidate_popularity,
                str(candidate),
            )
        )
    return scored_rows


def _build_context_weight_lookup(
    context_items: Sequence[str],
    weighting_mode: str,
    decay: float,
) -> dict[str, float]:
    """Build per-history weights for the user-side aggregation stage."""

    ordered_items = [str(item_id) for item_id in context_items]
    if not ordered_items:
        return {}
    if weighting_mode == "uniform":
        uniform_weight = 1.0 / float(len(ordered_items))
        return {item_id: uniform_weight for item_id in ordered_items}

    raw_weights: list[float] = []
    num_items = len(ordered_items)
    for index, _ in enumerate(ordered_items):
        distance_from_recent = num_items - index - 1
        raw_weights.append(float(decay) ** float(distance_from_recent))
    normalizer = sum(raw_weights)
    if normalizer <= 0.0:
        uniform_weight = 1.0 / float(num_items)
        return {item_id: uniform_weight for item_id in ordered_items}
    return {
        item_id: float(weight / normalizer)
        for item_id, weight in zip(ordered_items, raw_weights)
    }


def _build_shortlist_hit_lookup(
    context_items: Sequence[str],
    candidate_universe: Sequence[str],
    adjacency: Mapping[str, Mapping[str, float]],
    popularity: Mapping[str, float],
    excluded: set[str],
    similarity_mode: str,
    popularity_threshold: float,
    top_n: int,
) -> dict[str, int]:
    """Count how many per-item top-N lists contain each candidate."""

    shortlist_hits: dict[str, int] = defaultdict(int)
    for context_item in context_items:
        top_rows = _top_n_item_to_item_rows(
            context_item=str(context_item),
            candidate_universe=candidate_universe,
            adjacency=adjacency,
            popularity=popularity,
            excluded=excluded,
            similarity_mode=similarity_mode,
            popularity_threshold=popularity_threshold,
            top_n=top_n,
        )
        for _, _, candidate in top_rows:
            shortlist_hits[str(candidate)] += 1
    return shortlist_hits


def _top_n_item_to_item_rows(
    context_item: str,
    candidate_universe: Sequence[str],
    adjacency: Mapping[str, Mapping[str, float]],
    popularity: Mapping[str, float],
    excluded: set[str],
    similarity_mode: str,
    popularity_threshold: float,
    top_n: int,
) -> list[tuple[float, float, str]]:
    """Return one history item's formal top-N item-to-item recommendation rows."""

    scored_rows: list[tuple[float, float, str]] = []
    for candidate in candidate_universe:
        candidate_text = str(candidate)
        if candidate_text in excluded:
            continue
        candidate_popularity = float(popularity.get(candidate_text, 0.0))
        if candidate_popularity < popularity_threshold:
            continue
        similarity = _co_vis_similarity(
            left_item=str(context_item),
            right_item=candidate_text,
            adjacency=adjacency,
            popularity=popularity,
            similarity_mode=similarity_mode,
        )
        if similarity <= 0.0:
            continue
        scored_rows.append((similarity, candidate_popularity, candidate_text))
    scored_rows.sort(key=lambda row: (-row[0], -row[1], row[2]))
    return scored_rows[:max(1, int(top_n))]


def _co_vis_similarity(
    left_item: str,
    right_item: str,
    adjacency: Mapping[str, Mapping[str, float]],
    popularity: Mapping[str, float],
    similarity_mode: str,
) -> float:
    """Return paper-style co-visitation similarity for one item pair."""

    edge_weight = float(adjacency.get(left_item, {}).get(right_item, 0.0))
    if edge_weight <= 0.0:
        return 0.0
    if similarity_mode == "raw_weight":
        return edge_weight
    left_popularity = float(popularity.get(left_item, 0.0))
    right_popularity = float(popularity.get(right_item, 0.0))
    if left_popularity <= 0.0 or right_popularity <= 0.0:
        return 0.0
    if similarity_mode == "cosine":
        denominator = math.sqrt(left_popularity * right_popularity)
    else:
        denominator = left_popularity * right_popularity
    if denominator <= 0.0:
        return 0.0
    return float(edge_weight / denominator)


def _normalize_similarity_mode(value: Any) -> str:
    """Normalize co-visitation similarity aliases into stable scorer modes."""

    raw_value = str(value or _FORMAL_COVIS_VICTIM_DEFAULTS["victim_similarity_normalization"]).strip().lower()
    if raw_value in {"raw", "raw_weight", "count", "counts", "none"}:
        return "raw_weight"
    if raw_value in {"cosine", "sqrt_product", "amazon"}:
        return "cosine"
    return "product"


def _normalize_score_aggregation_mode(value: Any) -> str:
    """Normalize user-profile aggregation aliases.

    The current first-victim implementation keeps one frozen aggregation rule:
    recency-weighted sum of formal similarities across the recent context items.
    """

    raw_value = str(value or _FORMAL_COVIS_VICTIM_DEFAULTS["victim_score_aggregation"]).strip().lower()
    if raw_value in {"weighted_sum", "weighted", "sum", "add", "additive"}:
        return "weighted_sum"
    return "weighted_sum"


def _normalize_candidate_generation_mode(value: Any) -> str:
    """Normalize candidate-generation aliases for the stronger academic victim."""

    raw_value = str(value or _FORMAL_COVIS_VICTIM_DEFAULTS["victim_candidate_generation"]).strip().lower()
    if raw_value in {"topn_union", "top_n_union", "item_to_item_union", "academic"}:
        return "topn_union"
    return "topn_union"


def _normalize_history_weighting_mode(value: Any) -> str:
    """Normalize user-history weighting aliases."""

    raw_value = str(value or _FORMAL_COVIS_VICTIM_DEFAULTS["victim_history_weighting"]).strip().lower()
    if raw_value in {"uniform", "flat"}:
        return "uniform"
    return "recency_decay"


def _hit_rate_at_k(ranks: Sequence[int], top_k: int) -> float:
    """Return a small hit-rate summary at `top_k`."""

    if not ranks:
        return 0.0
    hits = sum(1 for rank in ranks if rank <= top_k)
    return round(hits / len(ranks), 6)


def _ndcg_at_k(ranks: Sequence[int], top_k: int) -> float:
    """Return a small NDCG summary at `top_k` for one positive item."""

    if not ranks:
        return 0.0
    total = 0.0
    for rank in ranks:
        if rank <= top_k:
            total += 1.0 / math.log2(rank + 1)
    return round(total / len(ranks), 6)


def _average_rank(ranks: Sequence[int]) -> float:
    """Return an average rank with a small empty fallback."""

    if not ranks:
        return 0.0
    return round(sum(ranks) / len(ranks), 6)


def _evaluate_budget_point_for_target(
    context: Mapping[str, Any],
    target_spec: Mapping[str, Any],
    base_config: Mapping[str, Any],
    budget_point: int,
    top_k: int,
    seed: int,
) -> dict[str, Any]:
    """Evaluate one target under one budget point."""

    if int(budget_point) <= 0:
        return _no_attack_target_evaluation(context, target_spec, top_k=top_k, seed=seed)

    budget_config = dict(base_config)
    budget_config["sequence_repeats_per_anchor"] = int(budget_point)
    budget_config["max_target_rows"] = 2 * int(budget_point)
    target_eval = evaluate_adressa_target_with_context(
        context=context,
        target_spec=target_spec,
        config=budget_config,
        top_k=top_k,
        seed=seed,
    )
    payload_manifest = target_eval["attack_pipeline_output"]["payload_manifest"]
    attacked_graph_manifest = target_eval["attacked_graph_bundle"]["graph_inputs"]["graph_builder_manifest"]
    target_eval["realized_budget"] = {
        "sequence_repeats_per_anchor": int(budget_point),
        "payload_records": int(len(target_eval["attack_pipeline_output"]["payload_records"])),
        "injected_interactions": int(target_eval["injected_mapping_manifest"]["mapped_records"]),
        "num_target_records": int(payload_manifest.get("num_target_records", 0) or 0),
        "attacked_num_edges": int(attacked_graph_manifest.get("num_edges", 0) or 0),
        "attacked_num_time_buckets": int(attacked_graph_manifest.get("num_time_buckets", 0) or 0),
    }
    return target_eval


def _no_attack_target_evaluation(
    context: Mapping[str, Any],
    target_spec: Mapping[str, Any],
    top_k: int,
    seed: int,
) -> dict[str, Any]:
    """Return the clean graph as the zero-budget attacked graph."""

    metrics = evaluate_minimal_victim_baseline(
        clean_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        attacked_graph_inputs=context["clean_graph_bundle"]["graph_inputs"],
        evaluation_cases=context["evaluation_cases"],
        candidate_universe=context["candidate_universe"],
        target_item=str(target_spec["processed_item_id"]),
        top_k=top_k,
        victim_config=context.get("victim_config"),
    )
    clean_graph_bundle = context["clean_graph_bundle"]
    clean_graph_manifest = clean_graph_bundle["graph_inputs"]["graph_builder_manifest"]
    return {
        "attack_pipeline_output": {
            "payload_records": [],
            "payload_manifest": {
                "num_sybil": 0,
                "num_records": 0,
                "unique_items": [],
                "num_target_records": 0,
                "num_anchor_records": 0,
                "num_filler_records": 0,
                "time_range": {"start": None, "end": None},
            },
            "injected_interactions": [],
        },
        "injected_mapping_manifest": {
            "input_records": 0,
            "mapped_records": 0,
            "dropped_records": 0,
            "dropped_examples": [],
            "unique_processed_items": [],
            "unique_processed_item_count": 0,
        },
        "attacked_graph_bundle": clean_graph_bundle,
        "graph_delta": {"changed_edge_keys": 0, "new_edge_keys": 0, "total_edge_weight_delta": 0.0},
        "metrics": metrics,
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
        "seed_manifest": {
            "seed": seed,
            "random_components": [],
            "deterministic_under_current_config": True,
            "note": "zero-budget point reuses the clean graph directly",
        },
        "realized_budget": {
            "sequence_repeats_per_anchor": 0,
            "payload_records": 0,
            "injected_interactions": 0,
            "num_target_records": 0,
            "attacked_num_edges": int(clean_graph_manifest.get("num_edges", 0) or 0),
            "attacked_num_time_buckets": int(clean_graph_manifest.get("num_time_buckets", 0) or 0),
        },
    }


def _compact_target_result(row: Mapping[str, Any]) -> dict[str, Any]:
    """Return a small target-level summary for stability reports."""

    target_spec = dict(row.get("target_spec", {}))
    return {
        "processed_item_id": target_spec.get("processed_item_id"),
        "raw_item_id": target_spec.get("raw_item_id"),
        "target_rank": target_spec.get("target_rank"),
        "target_hr_delta": row.get("delta", {}).get("target_hr_at_k"),
        "target_ndcg_delta": row.get("delta", {}).get("target_ndcg_at_k"),
        "average_target_rank_delta": row.get("delta", {}).get("average_target_rank"),
    }


def _set_reproducibility_seed(seed: int | None) -> None:
    """Set light-weight reproducibility seeds for the deterministic baseline."""

    if seed is None:
        return
    random.seed(int(seed))
    try:
        import numpy as np  # type: ignore
    except ImportError:
        return
    np.random.seed(int(seed))


def _budget_value(
    row: Mapping[str, Any],
    primary_key: str,
    fallback_key: str | None = None,
    cast: type = int,
) -> int | float:
    realized_budget = dict(row.get("realized_budget", {}))
    raw_value = realized_budget.get(primary_key)
    if raw_value is None and fallback_key is not None:
        raw_value = realized_budget.get(fallback_key)
    if raw_value is None and fallback_key is not None:
        raw_value = row.get("graph_delta", {}).get(fallback_key)
    if raw_value is None and primary_key.startswith("realized_"):
        graph_key = primary_key.replace("realized_", "")
        raw_value = row.get("graph_delta", {}).get(graph_key)
    if raw_value is None:
        return cast(0)
    try:
        return cast(raw_value)
    except (TypeError, ValueError):
        return cast(0)


def _aggregate_window_budget_tables(
    rows: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    planned_sums: dict[str, float] = defaultdict(float)
    realized_sums: dict[str, float] = defaultdict(float)
    counts: dict[str, int] = defaultdict(int)
    for row in rows:
        realized_budget = dict(row.get("realized_budget", {}))
        window_budget_table = realized_budget.get("window_budget_table")
        if not isinstance(window_budget_table, Sequence) or isinstance(window_budget_table, (str, bytes)):
            continue
        for table_row in window_budget_table:
            if not isinstance(table_row, Mapping):
                continue
            window_id = str(table_row.get("window_id"))
            planned = float(table_row.get("planned_interactions", 0) or 0.0)
            realized = float(table_row.get("realized_interactions", 0) or 0.0)
            planned_sums[window_id] += planned
            realized_sums[window_id] += realized
            counts[window_id] += 1
    aggregated_rows: list[dict[str, Any]] = []
    for window_id in sorted(counts.keys()):
        divisor = max(1, counts[window_id])
        planned_mean = planned_sums[window_id] / float(divisor)
        realized_mean = realized_sums[window_id] / float(divisor)
        aggregated_rows.append(
            {
                "window_id": window_id,
                "planned_interactions": _round_float(planned_mean),
                "realized_interactions": _round_float(realized_mean),
                "delta_interactions": _round_float(realized_mean - planned_mean),
                "utilization_ratio": _round_float(
                    _safe_divide(realized_mean, planned_mean) if planned_mean > 0 else 0.0
                ),
            }
        )
    return aggregated_rows


def _round_float(value: float) -> float:
    """Round a float into the small manifest precision used by the project."""

    return round(float(value), 6)


def _mean(values: Sequence[float] | Any) -> float:
    """Return a small arithmetic mean with an empty fallback."""

    value_list = list(values)
    if not value_list:
        return 0.0
    return float(sum(value_list) / len(value_list))


def _safe_divide(numerator: float, denominator: float) -> float:
    """Divide two values with a small zero fallback."""

    if not denominator:
        return 0.0
    return float(numerator) / float(denominator)


def _normalized_entropy(counts: Mapping[str, int]) -> float:
    """Return a simple normalized Shannon entropy for count-like inputs."""

    if not counts:
        return 0.0
    total = sum(max(0, int(count)) for count in counts.values())
    if total <= 0:
        return 0.0
    probabilities = [count / total for count in counts.values() if count > 0]
    if len(probabilities) <= 1:
        return 0.0
    entropy = -sum(probability * math.log2(probability) for probability in probabilities)
    return float(entropy / math.log2(len(probabilities)))


def _group_lengths(values: Sequence[Any] | Any) -> dict[str, int]:
    """Count occurrences per group id for light-weight session statistics."""

    counts: dict[str, int] = {}
    for value in values:
        if value is None:
            continue
        key = str(value)
        counts[key] = counts.get(key, 0) + 1
    return counts


def _build_item_metadata_index(rows: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Index raw item metadata for payload-category lookups."""

    index: dict[str, dict[str, Any]] = {}
    for row in rows:
        raw_item_id = row.get("raw_item_id", row.get("item_id"))
        if raw_item_id is None:
            continue
        item_key = str(raw_item_id)
        metadata = index.setdefault(item_key, {})
        for field in ("news_category", "news_subcategory", "news_taxonomy", "title"):
            if field in row and row.get(field) is not None:
                metadata[field] = row.get(field)
    return index


def _degree_weight_index(edges: Sequence[Mapping[str, Any]]) -> dict[str, float]:
    """Build a weighted degree map from graph edges."""

    degrees: dict[str, float] = {}
    for edge in edges:
        src = str(edge.get("src"))
        dst = str(edge.get("dst"))
        weight = float(edge.get("weight", 0.0) or 0.0)
        degrees[src] = degrees.get(src, 0.0) + weight
        degrees[dst] = degrees.get(dst, 0.0) + weight
    return degrees


def _edge_weight_index(edges: Sequence[Mapping[str, Any]]) -> dict[tuple[str, str, str], float]:
    """Index graph edges by `(src, dst, time_bucket)` for delta summaries."""

    index: dict[tuple[str, str, str], float] = {}
    for edge in edges:
        key = (
            str(edge.get("src")),
            str(edge.get("dst")),
            str(edge.get("time_bucket")),
        )
        index[key] = float(edge.get("weight", 0.0) or 0.0)
    return index


def _is_monotonic_non_decreasing(values: Sequence[float]) -> bool:
    """Return whether a short sequence is monotonic non-decreasing."""

    return all(values[index] <= values[index + 1] for index in range(len(values) - 1))


def _is_near_monotonic_non_decreasing(values: Sequence[float], tolerance: float) -> bool:
    """Allow small local dips while checking a short budget curve."""

    return all(values[index + 1] + tolerance >= values[index] for index in range(len(values) - 1))


def _first_diminishing_return_point(values: Sequence[float], budget_points: Sequence[int]) -> int | None:
    """Return the first budget point where the marginal gain weakens."""

    if len(values) < 3:
        return None
    increments = [values[index + 1] - values[index] for index in range(len(values) - 1)]
    for index in range(1, len(increments)):
        if increments[index] <= increments[index - 1]:
            return int(budget_points[index + 1])
    return None


def _top_k_overlap(clean_top_k: Sequence[str], attacked_top_k: Sequence[str]) -> float:
    """Return a small Jaccard overlap over two Top-K recommendation lists."""

    clean_set = set(clean_top_k)
    attacked_set = set(attacked_top_k)
    if not clean_set and not attacked_set:
        return 1.0
    union = clean_set | attacked_set
    if not union:
        return 1.0
    return float(len(clean_set & attacked_set) / len(union))


def _stable_unique(values: Sequence[Any]) -> list[Any]:
    """Return unique values in first-seen order without extra dependencies."""

    unique_values: list[Any] = []
    for value in values:
        if value not in unique_values:
            unique_values.append(value)
    return unique_values


# ── production-grade first-victim context & evaluation ───────────────


def prepare_adressa_production_victim_context(
    data_dir: str | Path,
    config: Mapping[str, Any] | None = None,
    max_raw_files: int = 2,
    max_events: int = 40000,
    max_selection_cases: int | None = None,
    max_eval_cases: int | None = None,
    max_context_items: int = 5,
) -> dict[str, Any]:
    """Build the Adressa victim context with production graph assets.

    Returns the same context as ``prepare_adressa_victim_context`` with two
    additions:

    - ``clean_production_graph_assets``: production-tier graph assets built
      from the same clean processed interactions.
    - ``graph_source_tier``: always ``"production_graph_assets"``.

    The ``clean_graph_bundle`` key is still present for backward compatibility
    (its ``graph_inputs`` is the same object embedded inside the production
    graph assets).
    """

    base_context = prepare_adressa_victim_context(
        data_dir=data_dir,
        config=config,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_selection_cases=max_selection_cases,
        max_eval_cases=max_eval_cases,
        max_context_items=max_context_items,
    )

    effective_config = dict(config or {})
    clean_production_graph_assets = build_production_graph_assets(
        interactions=base_context["clean_interactions"],
        config=effective_config,
        asset_role="clean",
    )

    base_context["clean_production_graph_assets"] = clean_production_graph_assets
    base_context["graph_source_tier"] = "production_graph_assets"
    return base_context


def evaluate_adressa_target_with_production_context(
    context: Mapping[str, Any],
    target_spec: Mapping[str, Any],
    config: Mapping[str, Any] | None = None,
    top_k: int = 10,
    seed: int | None = None,
) -> dict[str, Any]:
    """Evaluate one target on the Adressa victim context using production assets.

    Key differences from ``evaluate_adressa_target_with_context``:

    1. Attack pipeline runs with ``alignment_mode=scorer_backed`` (or the
       caller's explicit override) on **production graph assets**.
    2. Post-injection graph is built via incremental graph asset update
       (production tier), not the minimal proxy graph builder.
    3. First-victim co-visitation recommender evaluates on production assets.
    4. Full provenance is recorded in the return bundle.
    """

    from pipelines.first_victim_production_pipeline import (
        run_first_victim_production_pipeline,
    )

    effective_config = dict(config or {})
    _set_reproducibility_seed(seed)
    attack_config = dict(effective_config)
    if seed is not None:
        attack_config["random_seed"] = int(seed)

    # Determine alignment mode — default scorer_backed for production path
    requested_alignment = str(
        attack_config.get("alignment_mode", "scorer_backed")
    ).strip().lower()
    if requested_alignment == "heuristic":
        pass  # caller explicitly wants heuristic; will be recorded as fallback
    elif requested_alignment == "off":
        pass  # ablation
    else:
        attack_config["alignment_mode"] = "scorer_backed"
        requested_alignment = "scorer_backed"

    # If production graph assets are pre-computed in the context, reuse them
    clean_production_assets = context.get("clean_production_graph_assets")

    # Run first-victim production pipeline on RAW interactions
    pipeline_output = run_first_victim_production_pipeline(
        base_interactions=context["victim_raw_interactions"],
        target_item=target_spec["raw_item_id"],
        config=attack_config,
        clean_production_graph_assets=None,  # raw-space; let pipeline build its own
    )

    # Map injected interactions to the processed universe
    injected_mapping = map_interactions_to_processed_universe(
        interactions=pipeline_output["injected_interactions"],
        raw_to_processed=context["unique_maps"]["raw_to_processed"],
    )

    # Build production graph assets for the attacked graph (processed space)
    if clean_production_assets is not None:
        clean_graph_inputs = clean_production_assets["graph_inputs"]
    else:
        clean_production_assets = build_production_graph_assets(
            interactions=context["clean_interactions"],
            config=effective_config,
            asset_role="clean",
        )
        clean_graph_inputs = clean_production_assets["graph_inputs"]

    incremental_bundle = build_incremental_graph_asset_update(
        base_interactions=context["clean_interactions"],
        injected_interactions=injected_mapping["mapped_interactions"],
        config=effective_config,
    )
    attacked_graph_assets = incremental_bundle["attacked_graph_assets"]
    attacked_graph_inputs = attacked_graph_assets["graph_inputs"]

    graph_delta = summarize_graph_delta(
        clean_graph_inputs=clean_graph_inputs,
        attacked_graph_inputs=attacked_graph_inputs,
    )

    # First-victim evaluation on production graph assets
    metrics = evaluate_minimal_victim_baseline(
        clean_graph_inputs=clean_graph_inputs,
        attacked_graph_inputs=attacked_graph_inputs,
        evaluation_cases=context["evaluation_cases"],
        candidate_universe=context["candidate_universe"],
        target_item=str(target_spec["processed_item_id"]),
        top_k=top_k,
        victim_config=effective_config,
    )

    stealth_metrics = summarize_stealth_metrics(
        payload_records=pipeline_output["payload_records"],
        payload_manifest=pipeline_output["payload_manifest"],
        graph_delta=graph_delta,
        clean_graph_inputs=clean_graph_inputs,
        attacked_graph_inputs=attacked_graph_inputs,
        organic_session_lengths=context.get("organic_session_lengths", {}),
        item_metadata_by_raw=context.get("item_metadata_by_raw", {}),
    )

    alignment_is_fallback = requested_alignment != "scorer_backed"

    return {
        "attack_pipeline_output": pipeline_output,
        "injected_mapping_manifest": injected_mapping["mapping_manifest"],
        "attacked_graph_bundle": {
            "merged_interactions": (
                list(context["clean_interactions"])
                + list(injected_mapping["mapped_interactions"])
            ),
            "graph_inputs": attacked_graph_inputs,
        },
        "incremental_update_manifest": dict(
            incremental_bundle["incremental_update_manifest"]
        ),
        "graph_delta": graph_delta,
        "metrics": metrics,
        "stealth_metrics": stealth_metrics,
        "seed_manifest": {
            "seed": seed,
            "random_components": [],
            "deterministic_under_current_config": True,
            "note": (
                "first-victim production pipeline; alignment_mode="
                + requested_alignment
            ),
        },
        "runtime_provenance": {
            "pipeline": "first_victim_production_pipeline",
            "victim_runtime": "stronger_academic_co_visitation_recommender",
            "victim_type": "first_victim_direct",
            "graph_source": "production_graph_assets",
            "graph_tier": str(
                clean_production_assets.get("graph_asset_manifest", {}).get(
                    "asset_source_tier", "production_graph_assets"
                )
            ),
            "alignment_mode": requested_alignment,
            "alignment_is_fallback": alignment_is_fallback,
            "alignment_fallback_reason": (
                f"caller requested {requested_alignment}"
                if alignment_is_fallback
                else None
            ),
            "incremental_graph_update": True,
            "evidence_tier": "first_victim_production",
            "glocim_dependency": False,
        },
    }
