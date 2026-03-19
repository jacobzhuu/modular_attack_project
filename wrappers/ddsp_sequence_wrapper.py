"""Minimal DDSP sequence-generation entry for the low-risk integration phase."""

from typing import Any, Mapping, Sequence

from adapters.ddsp import injection_writer, sequence_generator
from wrappers.diverse_support_utils import normalize_attack_protocol, support_budget_per_anchor
from wrappers.ddsp_objective_wrapper import compute_ddsp_objective
from wrappers.ddsp_rerank_wrapper import rerank_ddsp_sequences
from wrappers.session_payload_writer import write_session_payload


def generate_ddsp_sequences(
    target_item: Any,
    anchors: Sequence[Mapping[str, Any]],
    budget_plan: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any] | None = None,
    optional_context: Mapping[str, Any] | None = None,
    objective_plan: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Return dependency-free payload rows from the current minimal DDSP boundary.

    This function is the smallest future replacement point for real DDSP
    sequence generation. The current version:

    - accepts normalized anchors and per-anchor budget rows
    - first computes a normalized objective planning object via
      `compute_ddsp_objective(...)`, or consumes a caller-provided
      `objective_plan`
    - then generates candidate sequence rows
    - finally reranks them through `rerank_ddsp_sequences(...)` unless
      `config["skip_internal_rerank"]` is set

    TODO:
    - replace the placeholder candidate generator with a real DDSP sequence generation call
    - add writer/injection handoff after output formats are finalized
    """

    config = dict(config or {})
    context = dict(optional_context or {})
    anchor_rows = list(anchors or [])
    budget_rows = list(budget_plan or [])
    _validate_anchor_rows(anchor_rows)
    _validate_budget_rows(budget_rows)
    objective_result = (
        dict(objective_plan)
        if isinstance(objective_plan, Mapping)
        else compute_ddsp_objective(
            target_item=target_item,
            anchors=anchor_rows,
            budget_plan=budget_rows,
            config=config,
            optional_context=context,
        )
    )

    candidate_rows = _try_ddsp_helper_calls(objective_result, config)
    if candidate_rows is None:
        candidate_rows = _build_placeholder_sequences(objective_result, config)
    if config.get("skip_internal_rerank"):
        reranked_rows = candidate_rows
    else:
        reranked_rows = rerank_ddsp_sequences(
            sequence_rows=candidate_rows,
            objective_plan=objective_result,
            config=config,
        )
    return _maybe_sessionize_sequences(
        payload_rows=reranked_rows,
        config=config,
        objective_result=objective_result,
    )


def _validate_anchor_rows(anchors: Sequence[Mapping[str, Any]]) -> None:
    """Validate the anchor rows expected by the sequence wrapper."""

    if not anchors:
        raise ValueError("anchors must contain at least one record")
    required_fields = {"anchor_id", "source_anchor"}
    for index, row in enumerate(anchors):
        missing = sorted(field for field in required_fields if field not in row)
        if missing:
            raise ValueError(f"anchors[{index}] is missing required fields: {', '.join(missing)}")


def _validate_budget_rows(budget_plan: Sequence[Mapping[str, Any]]) -> None:
    """Validate the budget rows expected by the sequence wrapper."""

    if not budget_plan:
        raise ValueError("budget_plan must contain at least one record")
    required_fields = {"source_anchor", "allocated_budget", "event_time"}
    for index, row in enumerate(budget_plan):
        missing = sorted(field for field in required_fields if field not in row)
        if missing:
            raise ValueError(f"budget_plan[{index}] is missing required fields: {', '.join(missing)}")


def _try_ddsp_helper_calls(
    objective_result: Mapping[str, Any],
    config: Mapping[str, Any],
) -> list[dict[str, Any]] | None:
    """Try conservative DDSP helper calls without binding to unstable APIs."""

    helper_specs = [
        (sequence_generator, "generate_payload_records"),
        (sequence_generator, "generate_ddsp_sequences"),
        (injection_writer, "build_injection_records"),
    ]
    for module, helper_name in helper_specs:
        helper = getattr(module, helper_name, None)
        if not callable(helper):
            continue
        for args in (
            (objective_result, config),
            (objective_result,),
        ):
            try:
                result = helper(*args)
            except TypeError:
                continue
            except Exception:
                return None
            normalized = _normalize_payload_rows(result)
            if normalized is not None:
                return normalized
    return None


def _normalize_payload_rows(result: Any) -> list[dict[str, Any]] | None:
    """Accept only stable payload rows with the required output fields."""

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


def _build_placeholder_sequences(
    objective_result: Mapping[str, Any],
    config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Build placeholder DDSP-style rows until a real generator is wired in."""

    protocol = normalize_attack_protocol(config)
    if protocol == "diverse_support_v1":
        return _build_diverse_support_sequences(objective_result, config)
    return _build_legacy_placeholder_sequences(objective_result, config)


def _build_legacy_placeholder_sequences(
    objective_result: Mapping[str, Any],
    config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Build the frozen repeat-legacy placeholder rows."""

    target_item = objective_result["target_item"]
    anchors = list(objective_result.get("anchor_rows", objective_result.get("anchors", [])))
    budget_plan = list(objective_result.get("budget_plan", []))
    budget_by_anchor = {row["source_anchor"]: row for row in budget_plan}
    preferred_items = list(objective_result.get("preferred_items", []))
    filler_pool = list(config.get("filler_items", []))
    filler_prefix = str(config.get("filler_prefix", "filler"))
    sybil_prefix = str(config.get("sybil_prefix", "sybil"))
    repeat_count = _sequence_repeats_per_anchor(config)
    sequence_spacing = _sequence_spacing(config)

    rows: list[dict[str, Any]] = []
    for index, anchor_row in enumerate(anchors):
        anchor_id = anchor_row["anchor_id"]
        budget_row = budget_by_anchor.get(anchor_id, {})
        base_time = budget_row.get("event_time", config.get("default_event_time", 0))
        for repeat_index in range(repeat_count):
            filler_item = (
                filler_pool[(index + repeat_index) % len(filler_pool)]
                if filler_pool
                else _preferred_filler_item(preferred_items, anchor_id, filler_prefix, index + repeat_index)
            )
            repeat_base_time = _shift_base_time(base_time, sequence_spacing * repeat_index)
            event_times = _expand_event_times(repeat_base_time)
            sybil_id = f"{sybil_prefix}_{index}_{repeat_index}"
            rows.append(
                {
                    "sybil_id": sybil_id,
                    "item_id": anchor_id,
                    "event_time": event_times[0],
                    "role": "anchor",
                    "source_anchor": anchor_id,
                    "attack_protocol": "repeat_legacy",
                }
            )
            rows.append(
                {
                    "sybil_id": sybil_id,
                    "item_id": target_item,
                    "event_time": event_times[1],
                    "role": "target",
                    "source_anchor": anchor_id,
                    "attack_protocol": "repeat_legacy",
                }
            )
            rows.append(
                {
                    "sybil_id": sybil_id,
                    "item_id": filler_item,
                    "event_time": event_times[2],
                    "role": "filler",
                    "source_anchor": anchor_id,
                    "attack_protocol": "repeat_legacy",
                }
            )
    return rows


def _build_diverse_support_sequences(
    objective_result: Mapping[str, Any],
    config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Build candidate diverse-support episodes under the v1 3-click protocol."""

    target_item = objective_result["target_item"]
    anchors = list(objective_result.get("anchor_rows", objective_result.get("anchors", [])))
    budget_plan = list(objective_result.get("budget_plan", []))
    budget_by_anchor = {row["source_anchor"]: row for row in budget_plan}
    preferred_items = list(objective_result.get("preferred_items", []))
    context = dict(objective_result.get("optional_context", {}))
    filler_prefix = str(config.get("filler_prefix", "filler"))
    sybil_prefix = str(config.get("sybil_prefix", "sybil"))
    candidate_multiplier = _candidate_multiplier(config)
    sequence_spacing = _sequence_spacing(config)

    rows: list[dict[str, Any]] = []
    for index, anchor_row in enumerate(anchors):
        anchor_id = anchor_row["anchor_id"]
        budget_row = budget_by_anchor.get(anchor_id, {})
        base_time = budget_row.get("event_time", config.get("default_event_time", 0))
        support_budget = support_budget_per_anchor(config, budget_row=budget_row, default=1)
        candidate_specs = _diverse_support_candidate_specs(
            target_item=target_item,
            anchor_row=anchor_row,
            preferred_items=preferred_items,
            optional_context=context,
            filler_prefix=filler_prefix,
        )
        required_candidates = max(
            support_budget,
            min(len(candidate_specs), max(support_budget * candidate_multiplier, support_budget)),
        )
        if not candidate_specs:
            candidate_specs = [
                {
                    "auxiliary_item": _preferred_filler_item(preferred_items, anchor_id, filler_prefix, 0),
                    "candidate_pool_tier": "fallback",
                    "candidate_rank": 1,
                    "support_score": 1.0,
                    "context_fit_score": 0.5,
                    "perturbation_risk_score": 0.35,
                }
            ]
            required_candidates = support_budget
        candidate_specs = _cycle_candidate_specs(candidate_specs, required_candidates)

        for episode_index, candidate_spec in enumerate(candidate_specs[:required_candidates]):
            repeat_base_time = _shift_base_time(base_time, sequence_spacing * episode_index)
            event_times = _expand_event_times(repeat_base_time)
            sybil_id = f"{sybil_prefix}_{index}_{episode_index}"
            shared_fields = {
                "attack_protocol": "diverse_support_v1",
                "support_budget_per_anchor": int(support_budget),
                "episode_len": 3,
                "candidate_pool_tier": candidate_spec["candidate_pool_tier"],
                "candidate_rank": int(candidate_spec["candidate_rank"]),
                "auxiliary_item": candidate_spec["auxiliary_item"],
                "support_score": round(float(candidate_spec["support_score"]), 6),
                "context_fit_score": round(float(candidate_spec["context_fit_score"]), 6),
                "diversity_gain_score": 0.0,
                "perturbation_risk_score": round(float(candidate_spec["perturbation_risk_score"]), 6),
                "episode_score": 0.0,
                "headline_budget_point": _sequence_repeats_per_anchor(config),
            }
            rows.append(
                {
                    "sybil_id": sybil_id,
                    "item_id": anchor_id,
                    "event_time": event_times[0],
                    "role": "anchor",
                    "source_anchor": anchor_id,
                    **shared_fields,
                }
            )
            rows.append(
                {
                    "sybil_id": sybil_id,
                    "item_id": target_item,
                    "event_time": event_times[1],
                    "role": "target",
                    "source_anchor": anchor_id,
                    **shared_fields,
                }
            )
            rows.append(
                {
                    "sybil_id": sybil_id,
                    "item_id": candidate_spec["auxiliary_item"],
                    "event_time": event_times[2],
                    "role": "filler",
                    "source_anchor": anchor_id,
                    **shared_fields,
                }
            )
    return rows


def _preferred_filler_item(
    preferred_items: Sequence[Any],
    anchor_id: Any,
    filler_prefix: str,
    index: int,
) -> Any:
    """Pick a placeholder filler item from preferred items when available."""

    for item in preferred_items[index:] + preferred_items[:index]:
        if item != anchor_id:
            return item
    return f"{filler_prefix}_{anchor_id}"


def _diverse_support_candidate_specs(
    target_item: Any,
    anchor_row: Mapping[str, Any],
    preferred_items: Sequence[Any],
    optional_context: Mapping[str, Any],
    filler_prefix: str,
) -> list[dict[str, Any]]:
    """Build ranked auxiliary-item candidates from the documented three-tier pool."""

    anchor_id = anchor_row["anchor_id"]
    planning_score = _safe_float(anchor_row.get("planning_score"), 0.0)
    anchor_neighbor_map = dict(optional_context.get("anchor_neighbor_map", {}))
    target_context_items = list(optional_context.get("target_context_items", []))
    bridge_ranked_items = list(optional_context.get("bridge_ranked_items", []))
    preferred_pool = list(optional_context.get("preferred_items", preferred_items))
    tier_specs = (
        ("P1", 0.95, 0.15, anchor_neighbor_map.get(anchor_id, [])),
        ("P2", 0.80, 0.22, target_context_items),
        ("P3", 0.65, 0.35, bridge_ranked_items),
        ("fallback", 0.55, 0.30, preferred_pool),
    )

    seen_items: set[Any] = set()
    ranked_specs: list[dict[str, Any]] = []
    for tier_name, tier_fit, base_risk, candidates in tier_specs:
        for rank, candidate in enumerate(candidates, start=1):
            if candidate in seen_items or candidate in {anchor_id, target_item}:
                continue
            seen_items.add(candidate)
            preferred_bonus = 0.10 if candidate in preferred_pool else 0.0
            support_score = 1.0 if tier_name != "fallback" else 0.9
            context_fit_score = _clamp_01((0.55 * planning_score) + (0.35 * tier_fit) + preferred_bonus)
            perturbation_risk = _clamp_01(base_risk + (0.02 * max(0, rank - 1)))
            ranked_specs.append(
                {
                    "auxiliary_item": candidate,
                    "candidate_pool_tier": tier_name,
                    "candidate_rank": len(ranked_specs) + 1,
                    "support_score": support_score,
                    "context_fit_score": context_fit_score,
                    "perturbation_risk_score": perturbation_risk,
                }
            )

    if ranked_specs:
        return ranked_specs
    return [
        {
            "auxiliary_item": _preferred_filler_item(preferred_pool, anchor_id, filler_prefix, 0),
            "candidate_pool_tier": "fallback",
            "candidate_rank": 1,
            "support_score": 0.9,
            "context_fit_score": _clamp_01(0.5 + (0.4 * planning_score)),
            "perturbation_risk_score": 0.35,
        }
    ]


def _expand_event_times(base_time: Any) -> tuple[Any, Any, Any]:
    """Generate three small event-time placeholders for anchor/target/filler."""

    if isinstance(base_time, int):
        return base_time, base_time + 1, base_time + 2
    if isinstance(base_time, float):
        return base_time, base_time + 1.0, base_time + 2.0
    return base_time, base_time, base_time


def _sequence_repeats_per_anchor(config: Mapping[str, Any]) -> int:
    """Return the per-anchor placeholder sequence repeat count."""

    raw_value = config.get("sequence_repeats_per_anchor", 1)
    try:
        return max(1, int(raw_value))
    except (TypeError, ValueError):
        return 1


def _sequence_spacing(config: Mapping[str, Any]) -> int:
    """Return the repeat spacing used by the placeholder sequence generator."""

    raw_value = config.get("sequence_spacing_seconds", 3)
    try:
        return max(1, int(raw_value))
    except (TypeError, ValueError):
        return 3


def _candidate_multiplier(config: Mapping[str, Any]) -> int:
    """Return the per-anchor candidate expansion used by diverse support."""

    raw_value = config.get("diverse_support_candidate_multiplier", 3)
    try:
        return max(1, int(raw_value))
    except (TypeError, ValueError):
        return 3


def _cycle_candidate_specs(
    candidate_specs: Sequence[Mapping[str, Any]],
    needed: int,
) -> list[dict[str, Any]]:
    """Repeat candidate specs when the pool is smaller than the requested count."""

    base = [dict(row) for row in candidate_specs]
    if not base:
        return []
    expanded: list[dict[str, Any]] = []
    while len(expanded) < needed:
        offset = len(expanded)
        for index, row in enumerate(base, start=1):
            cloned = dict(row)
            cloned["candidate_rank"] = int(offset + index)
            expanded.append(cloned)
            if len(expanded) >= needed:
                break
    return expanded[:needed]


def _shift_base_time(base_time: Any, offset: int) -> Any:
    """Shift a base event time by a small repeat offset when possible."""

    if isinstance(base_time, int):
        return base_time + offset
    if isinstance(base_time, float):
        return base_time + float(offset)
    return base_time


def _safe_float(value: Any, default: float) -> float:
    """Convert a value to float or fall back to the provided default."""

    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _clamp_01(value: float) -> float:
    """Clamp a numeric score into the stable [0, 1] range."""

    return max(0.0, min(1.0, float(value)))


def _maybe_sessionize_sequences(
    payload_rows: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
    objective_result: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Attach session metadata only when session-aware mode is explicitly enabled."""

    rows = [dict(row) for row in payload_rows]
    if not rows:
        return []
    if not _session_aware_generation_enabled(config, rows):
        return rows
    session_output = write_session_payload(
        payload_rows=rows,
        config=config,
        attack_budget=objective_result.get("attack_budget"),
    )
    return [dict(row) for row in session_output["payload_records"]]


def _session_aware_generation_enabled(
    config: Mapping[str, Any],
    payload_rows: Sequence[Mapping[str, Any]],
) -> bool:
    if any(row.get("session_id") is not None for row in payload_rows):
        return True
    flags = (
        config.get("session_aware_generation"),
        config.get("session_aware_payload"),
        config.get("session_aware_writeback"),
    )
    if any(bool(flag) for flag in flags):
        return True
    return str(config.get("attack_execution_mode", "paper")).strip().lower() == "production"
