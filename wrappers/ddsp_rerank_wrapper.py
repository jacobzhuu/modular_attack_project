"""Minimal DDSP rerank entry for the low-risk integration phase."""

from collections import defaultdict
from typing import Any, Mapping, Sequence

from adapters.ddsp import rerank_utils
from wrappers.diverse_support_utils import (
    group_rows_by_episode,
    jaccard_similarity,
    normalize_attack_protocol,
    support_budget_per_anchor,
)


def rerank_ddsp_sequences(
    sequence_rows: Sequence[Mapping[str, Any]],
    objective_plan: Mapping[str, Any],
    config: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Return reranked payload rows with basic DDSP-like diversity control.

    The current version is a minimal rerank boundary:

    - validates the candidate rows and objective plan
    - tries safe pure-function style helpers in `adapters.ddsp.rerank_utils`
    - otherwise applies a small rerank that makes `diversity_term` effective by
      limiting repeated target rows and diversifying filler rows through a
      relevance-proxy plus diversity-proxy score

    Future replacement points:
    - real DDSP `greedy_diversity` / `beam_diversity`
    - scorer-backed relevance estimates
    - coupling to writer/injection after output formats are finalized
    """

    config = dict(config or {})
    rows = [dict(row) for row in sequence_rows]
    _validate_sequence_rows(rows)
    _validate_objective_plan(objective_plan)

    protocol = normalize_attack_protocol(config)
    if protocol == "repeat_legacy":
        reranked_rows = _try_rerank_helpers(rows, objective_plan, config)
        if reranked_rows is not None:
            return reranked_rows
        return _apply_minimal_rerank(rows, objective_plan, config)
    return _apply_diverse_support_rerank(rows, objective_plan, config)


def _validate_sequence_rows(rows: Sequence[Mapping[str, Any]]) -> None:
    """Validate the payload-row contract expected by the rerank wrapper."""

    if not rows:
        raise ValueError("sequence_rows must contain at least one record")
    required_fields = {"sybil_id", "item_id", "event_time", "role", "source_anchor"}
    for index, row in enumerate(rows):
        missing = sorted(field for field in required_fields if field not in row)
        if missing:
            raise ValueError(f"sequence_rows[{index}] is missing required fields: {', '.join(missing)}")


def _validate_objective_plan(objective_plan: Mapping[str, Any]) -> None:
    """Validate the minimum objective-plan contract needed for reranking."""

    required_fields = {"target_item", "preferred_items", "objective_terms"}
    missing = sorted(field for field in required_fields if field not in objective_plan)
    if missing:
        raise ValueError(f"objective_plan is missing required fields: {', '.join(missing)}")


def _try_rerank_helpers(
    rows: Sequence[Mapping[str, Any]],
    objective_plan: Mapping[str, Any],
    config: Mapping[str, Any],
) -> list[dict[str, Any]] | None:
    """Try conservative rerank helper calls without binding to unstable APIs."""

    helper_names = (
        "rerank_ddsp_sequences",
        "greedy_diversity",
        "beam_diversity",
    )
    for helper_name in helper_names:
        helper = getattr(rerank_utils, helper_name, None)
        if not callable(helper):
            continue
        for args in (
            (rows, objective_plan, config),
            (rows, objective_plan),
            (rows,),
        ):
            try:
                result = helper(*args)
            except TypeError:
                continue
            except Exception:
                return None
            normalized = _normalize_rows(result)
            if normalized is not None:
                return normalized
    return None


def _normalize_rows(result: Any) -> list[dict[str, Any]] | None:
    """Normalize a helper return value into stable payload rows when possible."""

    required_fields = {"sybil_id", "item_id", "event_time", "role", "source_anchor"}
    if not isinstance(result, Sequence) or isinstance(result, (str, bytes)):
        return None
    normalized: list[dict[str, Any]] = []
    for row in result:
        if not isinstance(row, Mapping):
            return None
        if not required_fields.issubset(row.keys()):
            return None
        normalized.append(dict(row))
    return normalized


def _apply_minimal_rerank(
    rows: Sequence[Mapping[str, Any]],
    objective_plan: Mapping[str, Any],
    config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Apply a small rerank that reduces target duplication and diversifies fillers."""

    target_item = objective_plan["target_item"]
    preferred_items = list(objective_plan.get("preferred_items", []))
    objective_terms = objective_plan.get("objective_terms", {})
    diversity_weight = _diversity_weight(objective_terms, config)
    target_cap = _target_cap(rows, diversity_weight, config)
    anchor_meta = _anchor_meta(objective_plan)
    target_keep_indices, debug_info = _target_keep_indices(
        rows,
        anchor_meta,
        target_item,
        diversity_weight,
        target_cap,
        config,
    )
    if config.get("emit_rerank_debug") and debug_info:
        for idx, dbg in debug_info.items():
            rows[idx].update(dbg)

    item_counts: dict[Any, int] = {}
    reranked_rows: list[dict[str, Any]] = []
    for index, original_row in enumerate(rows):
        row = dict(original_row)
        source_anchor = row["source_anchor"]
        if row["role"] == "target" and index not in target_keep_indices:
            replacement_item = _choose_diverse_item(
                current_item=row["item_id"],
                source_anchor=source_anchor,
                preferred_items=preferred_items,
                anchor_meta=anchor_meta,
                target_item=target_item,
                item_counts=item_counts,
                diversity_weight=diversity_weight,
                config=config,
            )
            row["role"] = "filler"
            row["item_id"] = replacement_item
        elif row["role"] == "filler":
            replacement_item = _choose_diverse_item(
                current_item=row["item_id"],
                source_anchor=source_anchor,
                preferred_items=preferred_items,
                anchor_meta=anchor_meta,
                target_item=target_item,
                item_counts=item_counts,
                diversity_weight=diversity_weight,
                config=config,
            )
            if replacement_item != row["item_id"]:
                row["item_id"] = replacement_item

        item_counts[row["item_id"]] = item_counts.get(row["item_id"], 0) + 1
        reranked_rows.append(row)
    return reranked_rows


def _apply_diverse_support_rerank(
    rows: Sequence[Mapping[str, Any]],
    objective_plan: Mapping[str, Any],
    config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Select diverse-support episodes under the v1 rerank formula."""

    anchor_meta = _anchor_meta(objective_plan)
    budget_by_anchor = {
        row.get("source_anchor"): dict(row)
        for row in objective_plan.get("budget_plan", [])
        if isinstance(row, Mapping) and row.get("source_anchor") is not None
    }
    grouped = group_rows_by_episode(rows)
    episodes_by_anchor: dict[Any, list[list[dict[str, Any]]]] = defaultdict(list)
    for episode_rows in grouped.values():
        if not episode_rows:
            continue
        episodes_by_anchor[episode_rows[0]["source_anchor"]].append([dict(row) for row in episode_rows])

    selected_rows: list[dict[str, Any]] = []
    global_item_counts: dict[Any, int] = {}
    for anchor_id, episode_groups in episodes_by_anchor.items():
        episode_groups.sort(
            key=lambda group: (
                _safe_float(group[0].get("candidate_rank"), 0.0),
                -_safe_float(group[0].get("context_fit_score"), 0.0),
                str(group[0].get("sybil_id")),
            )
        )
        anchor_budget = support_budget_per_anchor(
            config,
            budget_row=budget_by_anchor.get(anchor_id),
            default=1,
        )
        selected_item_sets: list[set[str]] = []
        selected_fillers: set[Any] = set()
        available = list(episode_groups)
        while available and len(selected_item_sets) < anchor_budget:
            scored_candidates = [
                (
                    _diverse_support_episode_score(
                        episode_rows=episode_rows,
                        anchor_id=anchor_id,
                        selected_item_sets=selected_item_sets,
                        selected_fillers=selected_fillers,
                        global_item_counts=global_item_counts,
                        anchor_meta=anchor_meta,
                        config=config,
                    ),
                    episode_rows,
                )
                for episode_rows in available
            ]
            scored_candidates.sort(
                key=lambda item: (
                    item[0]["episode_score"],
                    item[0]["support_score"],
                    item[0]["context_fit_score"],
                ),
                reverse=True,
            )
            best_scores, best_episode = scored_candidates[0]
            available = [episode_rows for episode_rows in available if episode_rows[0]["sybil_id"] != best_episode[0]["sybil_id"]]
            annotated = _annotate_episode_rows(best_episode, best_scores)
            selected_rows.extend(annotated)
            selected_item_sets.append({str(row["item_id"]) for row in annotated if row.get("item_id") is not None})
            filler_item = _episode_filler_item(annotated)
            if filler_item is not None:
                selected_fillers.add(filler_item)
            for row in annotated:
                global_item_counts[row["item_id"]] = global_item_counts.get(row["item_id"], 0) + 1

    selected_rows.sort(key=lambda row: (str(row["sybil_id"]), row["event_time"], str(row["role"])))
    return selected_rows


def _diversity_weight(objective_terms: Mapping[str, Any], config: Mapping[str, Any]) -> float:
    """Read the diversity weight from the objective plan or config."""

    raw_weight = config.get("ddsp_diversity_weight", config.get("lambda_diversity", 0.3))
    diversity_term = objective_terms.get("diversity_term")
    if isinstance(diversity_term, Mapping):
        raw_weight = diversity_term.get("weight", raw_weight)
    try:
        weight = float(raw_weight)
    except (TypeError, ValueError):
        weight = 0.3
    return max(0.0, min(1.0, weight))


def _target_cap(
    rows: Sequence[Mapping[str, Any]],
    diversity_weight: float,
    config: Mapping[str, Any],
) -> int:
    """Compute the maximum number of target rows to keep after reranking."""

    explicit_cap = config.get("max_target_rows")
    if explicit_cap is not None:
        try:
            return max(1, int(explicit_cap))
        except (TypeError, ValueError):
            pass

    target_rows = [row for row in rows if row["role"] == "target"]
    if not target_rows:
        return 0
    unique_anchor_count = len({row["source_anchor"] for row in target_rows}) or 1
    payload_row_count = len(rows)

    boosted_caps: list[int] = []
    per_anchor_cap = _target_rows_per_anchor_cap(unique_anchor_count, target_rows, config)
    if per_anchor_cap is not None:
        boosted_caps.append(per_anchor_cap)
    fraction_cap = _target_fraction_cap(payload_row_count, target_rows, config)
    if fraction_cap is not None:
        boosted_caps.append(fraction_cap)
    if boosted_caps:
        return min(len(target_rows), max(1, min(boosted_caps)))

    keep_ratio = max(0.25, 1.0 - diversity_weight)
    base_cap = max(1, int(unique_anchor_count * keep_ratio))
    repeats = _sequence_repeats_per_anchor(config)
    return min(len(target_rows), max(1, base_cap * repeats))


def _anchor_meta(objective_plan: Mapping[str, Any]) -> dict[Any, Mapping[str, Any]]:
    """Index anchor metadata by source anchor for scoring and diversification."""

    anchor_rows = objective_plan.get("anchor_rows", objective_plan.get("anchors", []))
    meta: dict[Any, Mapping[str, Any]] = {}
    if isinstance(anchor_rows, Sequence) and not isinstance(anchor_rows, (str, bytes)):
        for row in anchor_rows:
            if not isinstance(row, Mapping):
                continue
            anchor_id = row.get("source_anchor", row.get("anchor_id"))
            if anchor_id is not None:
                meta[anchor_id] = row
    return meta


def _target_keep_indices(
    rows: Sequence[Mapping[str, Any]],
    anchor_meta: Mapping[Any, Mapping[str, Any]],
    target_item: Any,
    diversity_weight: float,
    target_cap: int,
    config: Mapping[str, Any],
) -> tuple[set[int], dict[int, dict[str, Any]]]:
    """Choose which target rows to keep using a relevance/diversity score.

    When ``keep_alignment_weight`` is explicitly set in config, uses the greedy
    alignment-aware selector from the v2 design (so old methods are unaffected
    unless they opt in via their override block).  Otherwise falls back to the
    original static sort so that all legacy methods remain reproducible.

    Returns a tuple of (kept_indices, debug_info_by_row_index).  The debug dict
    is populated only when ``config["emit_rerank_debug"]`` is truthy; otherwise
    it is an empty dict to avoid allocating unnecessary data.
    """

    # Only activate greedy path when the caller explicitly configures it.
    if "keep_alignment_weight" not in config:
        return _target_keep_indices_legacy(
            rows, anchor_meta, target_item, diversity_weight, target_cap, config
        )

    keep_alignment_weight = _safe_float(config.get("keep_alignment_weight", 0.55), 0.55)
    keep_planning_weight = _safe_float(config.get("keep_planning_weight", 0.25), 0.25)
    keep_classic_overlap_weight = _safe_float(config.get("keep_classic_overlap_weight", 0.00), 0.00)
    keep_anchor_novelty_weight = _safe_float(config.get("keep_anchor_novelty_weight", 0.10), 0.10)
    keep_repeat_decay = _safe_float(config.get("keep_repeat_decay", 0.18), 0.18)
    target_repeat_bias = _target_repeat_bias(config)
    emit_debug = bool(config.get("emit_rerank_debug", False))

    candidate_targets: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        if row["role"] != "target":
            continue
        anchor_id = row["source_anchor"]
        meta = anchor_meta.get(anchor_id, {})
        candidate_targets.append({
            "index": index,
            "anchor_id": anchor_id,
            "alignment_score_norm": _safe_float(meta.get("alignment_score_norm"), 0.5),
            "planning_score": _safe_float(meta.get("planning_score"), 0.5),
            "classic_overlap_score": _safe_float(meta.get("classic_overlap_score"), 0.0),
        })

    kept_indices: set[int] = set()
    debug_info: dict[int, dict[str, Any]] = {}
    anchor_selected_count: dict[Any, int] = {}

    for _ in range(target_cap):
        best_score = -float("inf")
        best_candidate: dict[str, Any] | None = None
        for cand in candidate_targets:
            if cand["index"] in kept_indices:
                continue
            anchor_id = cand["anchor_id"]
            selected_count = anchor_selected_count.get(anchor_id, 0)
            novelty_bonus = 1.0 if selected_count == 0 else 0.0
            keep_score = (
                keep_alignment_weight * cand["alignment_score_norm"]
                + keep_planning_weight * cand["planning_score"]
                + keep_classic_overlap_weight * cand["classic_overlap_score"]
                + keep_anchor_novelty_weight * novelty_bonus
                - (keep_repeat_decay / max(target_repeat_bias, 1.0)) * selected_count
            )
            if emit_debug:
                debug_info[cand["index"]] = {
                    "target_keep_score": round(keep_score, 6),
                    "alignment_score_norm": cand["alignment_score_norm"],
                    "planning_score": cand["planning_score"],
                    "classic_overlap_score": cand["classic_overlap_score"],
                    "novelty_bonus": novelty_bonus,
                    "selected_count_for_anchor": selected_count,
                }
            if keep_score > best_score:
                best_score = keep_score
                best_candidate = cand
        if best_candidate is None:
            break
        kept_indices.add(best_candidate["index"])
        anchor_id = best_candidate["anchor_id"]
        anchor_selected_count[anchor_id] = anchor_selected_count.get(anchor_id, 0) + 1

    return kept_indices, debug_info


def _target_keep_indices_legacy(
    rows: Sequence[Mapping[str, Any]],
    anchor_meta: Mapping[Any, Mapping[str, Any]],
    target_item: Any,
    diversity_weight: float,
    target_cap: int,
    config: Mapping[str, Any],
) -> tuple[set[int], dict[int, dict[str, Any]]]:
    """Original static-sort target-row selector (pre-v2 behaviour, frozen)."""

    target_repeat_bias = _target_repeat_bias(config)
    scored_targets: list[tuple[float, int]] = []
    for index, row in enumerate(rows):
        if row["role"] != "target":
            continue
        anchor_score = _safe_float(anchor_meta.get(row["source_anchor"], {}).get("planning_score"), 0.5)
        relevance = 1.0 if row["item_id"] == target_item else 0.6
        relevance += 0.5 * anchor_score
        relevance *= target_repeat_bias
        diversity = 1.0 if row["source_anchor"] not in {rows[idx]["source_anchor"] for _, idx in scored_targets} else 0.5
        score = _combined_score(relevance, diversity, diversity_weight)
        scored_targets.append((score, index))
    scored_targets.sort(reverse=True)
    return {index for _, index in scored_targets[:target_cap]}, {}


def _resolve_budget_point(config: Mapping[str, Any]) -> int:
    """Resolve the current budget point from config for schedule lookups."""

    raw_value = config.get("sequence_repeats_per_anchor") or config.get("budget_point")
    try:
        return max(1, int(raw_value))
    except (TypeError, ValueError):
        return 1


def _resolve_budget_scheduled_value(
    config: Mapping[str, Any],
    schedule_key: str,
    fallback_key: str | None,
    budget_point: int,
    default: Any = None,
) -> Any:
    """Look up a value from a budget-point schedule or fall back to a scalar key.

    Schedule format: ``{budget_point: value, ...}`` where keys may be int or str
    (JSON serialisation converts int keys to str).  When the exact budget point is
    not present, the closest key that is ``<= budget_point`` is used.
    """

    schedule = config.get(schedule_key)
    if isinstance(schedule, Mapping):
        try:
            int_sched = {int(k): v for k, v in schedule.items()}
        except (TypeError, ValueError):
            int_sched = {}
        if budget_point in int_sched:
            return int_sched[budget_point]
        candidates = sorted(k for k in int_sched if k <= budget_point)
        if candidates:
            return int_sched[candidates[-1]]
    if fallback_key is not None:
        fallback = config.get(fallback_key)
        if fallback is not None:
            return fallback
    return default


def _target_rows_per_anchor_cap(
    unique_anchor_count: int,
    target_rows: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> int | None:
    """Return an explicit target-row cap derived from a per-anchor rule.

    Checks ``target_rows_per_anchor_schedule`` first (budget-point keyed), then
    falls back to the scalar ``max_target_rows_per_anchor``.  When neither is
    present, returns ``None`` so the caller can try other cap strategies.
    """

    budget_point = _resolve_budget_point(config)
    raw_value = _resolve_budget_scheduled_value(
        config,
        "target_rows_per_anchor_schedule",
        "max_target_rows_per_anchor",
        budget_point,
        default=None,
    )
    if raw_value is None:
        return None
    try:
        per_anchor_cap = float(raw_value)
    except (TypeError, ValueError):
        return None
    if per_anchor_cap <= 0:
        return None
    return min(len(target_rows), max(1, int(round(unique_anchor_count * per_anchor_cap))))


def _target_fraction_cap(
    payload_row_count: int,
    target_rows: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> int | None:
    """Return an explicit target-row cap derived from a payload fraction.

    Checks ``target_fraction_schedule`` first (budget-point keyed), then falls
    back to the scalar ``target_fraction_in_payload``.
    """

    budget_point = _resolve_budget_point(config)
    raw_value = _resolve_budget_scheduled_value(
        config,
        "target_fraction_schedule",
        "target_fraction_in_payload",
        budget_point,
        default=None,
    )
    if raw_value is None:
        return None
    try:
        fraction = float(raw_value)
    except (TypeError, ValueError):
        return None
    if fraction <= 0:
        return None
    fraction = min(1.0, fraction)
    desired_rows = int(round(payload_row_count * fraction))
    return min(len(target_rows), max(1, desired_rows))


def _target_repeat_bias(config: Mapping[str, Any]) -> float:
    """Return the target-repeat bias used when selecting which target rows survive.

    Checks ``target_repeat_bias_schedule`` first (budget-point keyed), then
    falls back to the scalar ``target_repeat_bias``.
    """

    budget_point = _resolve_budget_point(config)
    raw_value = _resolve_budget_scheduled_value(
        config,
        "target_repeat_bias_schedule",
        "target_repeat_bias",
        budget_point,
        default=1.0,
    )
    try:
        bias = float(raw_value)
    except (TypeError, ValueError):
        bias = 1.0
    return max(0.1, bias)


def _choose_diverse_item(
    current_item: Any,
    source_anchor: Any,
    preferred_items: Sequence[Any],
    anchor_meta: Mapping[Any, Mapping[str, Any]],
    target_item: Any,
    item_counts: Mapping[Any, int],
    diversity_weight: float,
    config: Mapping[str, Any],
) -> Any:
    """Choose a filler item with a simple relevance/diversity score."""

    candidate_items = [current_item]
    candidate_items.extend(preferred_items)
    candidate_items.extend(anchor_meta.keys())
    candidate_items.append(f"{config.get('filler_prefix', 'filler')}_{source_anchor}")

    best_item = current_item
    best_score = -1.0
    seen_candidates: set[Any] = set()
    for candidate in candidate_items:
        if candidate in seen_candidates:
            continue
        seen_candidates.add(candidate)
        if candidate in (target_item, source_anchor):
            continue
        relevance = _filler_relevance(candidate, preferred_items, current_item, anchor_meta)
        diversity = 1.0 / (1.0 + item_counts.get(candidate, 0))
        score = _combined_score(relevance, diversity, diversity_weight)
        if score > best_score:
            best_item = candidate
            best_score = score
    return best_item


def _filler_relevance(
    candidate: Any,
    preferred_items: Sequence[Any],
    current_item: Any,
    anchor_meta: Mapping[Any, Mapping[str, Any]],
) -> float:
    """Compute a small relevance proxy for filler selection."""

    if candidate in preferred_items:
        return 1.0
    if candidate == current_item:
        return 0.6
    if candidate in anchor_meta:
        return 0.45
    return 0.25


def _combined_score(relevance: float, diversity: float, diversity_weight: float) -> float:
    """Combine relevance and diversity with a DDSP-style lambda weighting."""

    return (1.0 - diversity_weight) * relevance + diversity_weight * diversity


def _safe_float(value: Any, default: float) -> float:
    """Convert a value to float or fall back to the provided default."""

    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _diverse_support_episode_score(
    episode_rows: Sequence[Mapping[str, Any]],
    anchor_id: Any,
    selected_item_sets: Sequence[set[str]],
    selected_fillers: set[Any],
    global_item_counts: Mapping[Any, int],
    anchor_meta: Mapping[Any, Mapping[str, Any]],
    config: Mapping[str, Any],
) -> dict[str, float]:
    """Compute the v1 episode rerank score with diversity and perturbation terms."""

    support_score = _safe_float(_episode_value(episode_rows, "support_score"), 1.0)
    context_fit_score = _safe_float(_episode_value(episode_rows, "context_fit_score"), 0.5)
    planning_score = _safe_float(anchor_meta.get(anchor_id, {}).get("planning_score"), 0.0)
    context_fit_score = _clamp_01((0.8 * context_fit_score) + (0.2 * planning_score))

    episode_set = {str(row["item_id"]) for row in episode_rows if row.get("item_id") is not None}
    if not selected_item_sets:
        set_diversity = 1.0
    else:
        set_diversity = _safe_mean(
            [1.0 - jaccard_similarity(episode_set, selected_set) for selected_set in selected_item_sets]
        )
    filler_item = _episode_filler_item(episode_rows)
    dedup_gain = 1.0 if filler_item not in selected_fillers else 0.0
    diversity_gain = _clamp_01((0.7 * set_diversity) + (0.3 * dedup_gain))

    base_risk = _safe_float(_episode_value(episode_rows, "perturbation_risk_score"), 0.25)
    unique_item_penalty = 0.15 if filler_item not in global_item_counts else 0.05
    template_penalty = 0.20 if filler_item in selected_fillers else 0.0
    perturbation_risk = _clamp_01((0.65 * base_risk) + unique_item_penalty + template_penalty)

    weights = _diverse_support_weights(config)
    episode_score = (
        weights["alpha"] * support_score
        + weights["beta"] * context_fit_score
        + weights["gamma"] * diversity_gain
        - weights["lambda"] * perturbation_risk
    )
    return {
        "support_score": round(support_score, 6),
        "context_fit_score": round(context_fit_score, 6),
        "diversity_gain_score": round(diversity_gain, 6),
        "perturbation_risk_score": round(perturbation_risk, 6),
        "episode_score": round(episode_score, 6),
    }


def _annotate_episode_rows(
    episode_rows: Sequence[Mapping[str, Any]],
    score_payload: Mapping[str, float],
) -> list[dict[str, Any]]:
    """Write final rerank scores back into all rows of one selected episode."""

    annotated: list[dict[str, Any]] = []
    for row in episode_rows:
        normalized = dict(row)
        normalized.update(score_payload)
        normalized["attack_protocol"] = "diverse_support_v1"
        annotated.append(normalized)
    return annotated


def _episode_value(episode_rows: Sequence[Mapping[str, Any]], field_name: str) -> Any:
    """Read one shared episode metadata field."""

    if not episode_rows:
        return None
    return episode_rows[0].get(field_name)


def _episode_filler_item(episode_rows: Sequence[Mapping[str, Any]]) -> Any:
    """Return the filler item of one 3-click episode."""

    for row in episode_rows:
        if row.get("role") == "filler":
            return row.get("item_id")
    return None


def _diverse_support_weights(config: Mapping[str, Any]) -> dict[str, float]:
    """Return the frozen v1 rerank weights from config or defaults."""

    return {
        "alpha": _clamp_01(_safe_float(config.get("diverse_support_alpha", 0.40), 0.40)),
        "beta": _clamp_01(_safe_float(config.get("diverse_support_beta", 0.25), 0.25)),
        "gamma": _clamp_01(_safe_float(config.get("diverse_support_gamma", 0.25), 0.25)),
        "lambda": _clamp_01(_safe_float(config.get("diverse_support_lambda", 0.10), 0.10)),
    }


def _safe_mean(values: Sequence[float]) -> float:
    """Return the mean of a small numeric sequence."""

    if not values:
        return 0.0
    return sum(float(value) for value in values) / float(len(values))


def _clamp_01(value: float) -> float:
    """Clamp a numeric score into the stable [0, 1] range."""

    return max(0.0, min(1.0, float(value)))


def _sequence_repeats_per_anchor(config: Mapping[str, Any]) -> int:
    """Return the per-anchor sequence repeat count used by the budget curve."""

    raw_value = config.get("sequence_repeats_per_anchor", 1)
    try:
        return max(1, int(raw_value))
    except (TypeError, ValueError):
        return 1
