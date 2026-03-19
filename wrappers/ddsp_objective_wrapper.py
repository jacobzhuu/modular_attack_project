"""Minimal DDSP objective entry for the low-risk integration phase."""

from typing import Any, Mapping, Sequence

from adapters.ddsp import objective_adapter
from interfaces.attack_contracts import AttackBudget, resolve_attack_budget


def compute_ddsp_objective(
    target_item: Any,
    anchors: Sequence[Mapping[str, Any]],
    budget_plan: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any] | None = None,
    optional_context: Mapping[str, Any] | None = None,
    alignment_scores: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return a normalized DDSP objective planning object.

    This wrapper is the smallest future replacement point for real DDSP
    objective construction. The current version:

    - validates normalized anchors and budget rows
    - tries a conservative handoff to safe pure-function style helpers in
      `adapters.ddsp.objective_adapter`
    - otherwise builds a DDSP-shaped planning object whose objective terms now
      follow the documented DDSP semantics more closely:
      - target promotion
      - preferred-items preservation
      - diversity-related term that already feeds the minimal rerank layer
    - when `alignment_scores` are provided, threads them into
      `preferred_items` and `objective_terms` without changing the stable
      output contract

    Future replacement points:
    - real target-alignment scores from DDSP surrogate/victim signals
    - preference-preservation terms from scorer-backed user preference modeling
    - diversity term replacement with the real DDSP reranking logic
    """

    config = dict(config or {})
    context = dict(optional_context or {})
    anchor_rows = list(anchors or [])
    budget_rows = list(budget_plan or [])
    normalized_alignment_scores = _normalize_alignment_scores(alignment_scores, target_item)
    _validate_anchor_rows(anchor_rows)
    _validate_budget_rows(budget_rows)
    resolved_attack_budget = _resolve_objective_attack_budget(
        config=config,
        optional_context=context,
        anchors=anchor_rows,
        budget_plan=budget_rows,
    )

    objective_result = _try_objective_helpers(
        target_item=target_item,
        anchors=anchor_rows,
        budget_plan=budget_rows,
        config=config,
        optional_context=context,
    )
    if objective_result is not None:
        return _apply_alignment_guidance(
            _attach_budget_constraints(objective_result, resolved_attack_budget),
            normalized_alignment_scores,
        )
    objective_result = _build_placeholder_objective(
        target_item=target_item,
        anchors=anchor_rows,
        budget_plan=budget_rows,
        config=config,
        optional_context=context,
    )
    return _apply_alignment_guidance(
        _attach_budget_constraints(objective_result, resolved_attack_budget),
        normalized_alignment_scores,
    )


def _validate_anchor_rows(anchors: Sequence[Mapping[str, Any]]) -> None:
    """Validate normalized anchor rows."""

    if not anchors:
        raise ValueError("anchors must contain at least one record")
    required_fields = {"anchor_id", "source_anchor"}
    for index, row in enumerate(anchors):
        missing = sorted(field for field in required_fields if field not in row)
        if missing:
            raise ValueError(f"anchors[{index}] is missing required fields: {', '.join(missing)}")


def _validate_budget_rows(budget_plan: Sequence[Mapping[str, Any]]) -> None:
    """Validate normalized budget rows."""

    if not budget_plan:
        raise ValueError("budget_plan must contain at least one record")
    required_fields = {"source_anchor", "allocated_budget", "event_time"}
    for index, row in enumerate(budget_plan):
        missing = sorted(field for field in required_fields if field not in row)
        if missing:
            raise ValueError(f"budget_plan[{index}] is missing required fields: {', '.join(missing)}")


def _try_objective_helpers(
    target_item: Any,
    anchors: Sequence[Mapping[str, Any]],
    budget_plan: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
    optional_context: Mapping[str, Any],
) -> dict[str, Any] | None:
    """Try conservative DDSP objective helper calls without binding to unstable APIs."""

    helper_names = (
        "compute_ddsp_objective",
        "build_objective",
        "build_payload_plan",
    )
    for helper_name in helper_names:
        helper = getattr(objective_adapter, helper_name, None)
        if not callable(helper):
            continue
        for args in (
            (target_item, anchors, budget_plan, config, optional_context),
            (target_item, anchors, budget_plan, config),
            (target_item, anchors, budget_plan),
            (anchors, budget_plan, config),
            (anchors, budget_plan),
        ):
            try:
                result = helper(*args)
            except TypeError:
                continue
            except Exception:
                return None
            normalized = _normalize_objective_result(
                result=result,
                target_item=target_item,
                anchors=anchors,
                budget_plan=budget_plan,
                config=config,
                optional_context=optional_context,
            )
            if normalized is not None:
                return normalized
    return None


def _normalize_objective_result(
    result: Any,
    target_item: Any,
    anchors: Sequence[Mapping[str, Any]],
    budget_plan: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
    optional_context: Mapping[str, Any],
) -> dict[str, Any] | None:
    """Normalize an adapter objective result into the stable planning contract."""

    if not isinstance(result, Mapping):
        return None
    required_fields = {"target_item", "anchors", "budget_limit", "preferred_items", "objective_terms"}
    if not required_fields.issubset(result.keys()):
        return None
    normalized = dict(result)
    normalized["objective_terms"] = _normalize_objective_terms(normalized["objective_terms"], config=config)
    if normalized["objective_terms"] is None:
        return None
    normalized.setdefault("anchor_rows", list(anchors))
    normalized.setdefault("budget_plan", list(budget_plan))
    normalized.setdefault("optional_context", dict(optional_context))
    return normalized


def _build_placeholder_objective(
    target_item: Any,
    anchors: Sequence[Mapping[str, Any]],
    budget_plan: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
    optional_context: Mapping[str, Any],
) -> dict[str, Any]:
    """Build a DDSP-shaped planning object without training-time dependencies."""

    preferred_items = _preferred_items(anchors, config, optional_context)
    budget_limit = sum(max(0, int(row.get("allocated_budget", 0) or 0)) for row in budget_plan)
    objective_terms = _build_ddsp_like_terms(
        target_item=target_item,
        anchors=anchors,
        budget_plan=budget_plan,
        preferred_items=preferred_items,
        config=config,
    )
    return {
        "target_item": target_item,
        "anchors": list(anchors),
        "budget_limit": budget_limit,
        "preferred_items": preferred_items,
        "objective_terms": objective_terms,
        "anchor_rows": list(anchors),
        "budget_plan": list(budget_plan),
        "optional_context": dict(optional_context),
    }


def _normalize_alignment_scores(
    alignment_scores: Sequence[Mapping[str, Any]] | None,
    target_item: Any,
) -> list[dict[str, Any]]:
    """Validate and normalize optional alignment-score rows."""

    normalized: list[dict[str, Any]] = []
    for index, row in enumerate(alignment_scores or []):
        if not isinstance(row, Mapping):
            raise ValueError(f"alignment_scores[{index}] must be a mapping")
        required_fields = {
            "target_item",
            "anchor_item",
            "alignment_score",
            "score_source",
            "score_breakdown",
        }
        missing = sorted(field for field in required_fields if field not in row)
        if missing:
            raise ValueError(f"alignment_scores[{index}] is missing required fields: {', '.join(missing)}")
        if row["target_item"] != target_item:
            continue
        normalized.append(dict(row))
    normalized.sort(
        key=lambda row: (-_safe_alignment_score(row.get("alignment_score")), str(row.get("anchor_item")))
    )
    return normalized


def _apply_alignment_guidance(
    objective_result: Mapping[str, Any],
    alignment_scores: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Thread optional alignment guidance into preferred items and objective terms."""

    normalized = dict(objective_result)
    normalized["alignment_scores"] = [dict(row) for row in alignment_scores]
    if not alignment_scores:
        return normalized

    ranked_alignment_items = _ranked_alignment_items(alignment_scores)
    normalized["preferred_items"] = _merge_unique_items(
        ranked_alignment_items,
        normalized.get("preferred_items", []),
    )
    objective_terms = dict(normalized.get("objective_terms", {}))
    alignment_summary = {
        "status": "alignment_guided",
        "num_alignment_scores": len(alignment_scores),
        "score_sources": _merge_unique_items(row.get("score_source") for row in alignment_scores),
        "top_anchor_items": ranked_alignment_items[:3],
        "max_alignment_score": _safe_alignment_score(alignment_scores[0].get("alignment_score")),
    }

    target_term = dict(objective_terms.get("target_promotion", {}))
    target_term["alignment_summary"] = dict(alignment_summary)
    preferred_term = dict(objective_terms.get("preferred_preservation", {}))
    preferred_term["alignment_guided_items"] = list(ranked_alignment_items[:5])
    preferred_term["alignment_summary"] = dict(alignment_summary)
    objective_terms["target_promotion"] = target_term
    objective_terms["preferred_preservation"] = preferred_term
    objective_terms["alignment_guidance"] = alignment_summary
    normalized["objective_terms"] = objective_terms
    return normalized


def _ranked_alignment_items(alignment_scores: Sequence[Mapping[str, Any]]) -> list[Any]:
    """Return anchor items sorted by descending alignment score."""

    ranked_items: list[Any] = []
    for row in alignment_scores:
        anchor_item = row.get("anchor_item")
        if anchor_item not in ranked_items:
            ranked_items.append(anchor_item)
    return ranked_items


def _merge_unique_items(*groups: Sequence[Any]) -> list[Any]:
    """Merge item groups while preserving first-seen order."""

    merged: list[Any] = []
    for group in groups:
        for value in group:
            if value not in merged:
                merged.append(value)
    return merged


def _safe_alignment_score(value: Any) -> float:
    """Convert alignment scores into sortable floats with a safe fallback."""

    try:
        if value is None or isinstance(value, bool):
            return 0.0
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _resolve_objective_attack_budget(
    config: Mapping[str, Any],
    optional_context: Mapping[str, Any],
    anchors: Sequence[Mapping[str, Any]],
    budget_plan: Sequence[Mapping[str, Any]],
) -> AttackBudget:
    """Resolve one explicit AttackBudget for objective/sequence planning."""

    explicit_budget = (
        optional_context.get("attack_budget")
        or optional_context.get("attack_budget_contract")
        or config.get("attack_budget")
        or config.get("attack_budget_contract")
    )
    if explicit_budget is not None:
        try:
            return resolve_attack_budget(attack_budget=explicit_budget, config=config)
        except ValueError:
            pass
    return _attack_budget_from_budget_plan(anchors=anchors, budget_plan=budget_plan, config=config)


def _attack_budget_from_budget_plan(
    anchors: Sequence[Mapping[str, Any]],
    budget_plan: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
) -> AttackBudget:
    """Build a conservative AttackBudget from objective inputs when no explicit contract exists."""

    budget_rows = [dict(row) for row in budget_plan]
    anchor_ids = _merge_unique_items(row.get("source_anchor") for row in budget_rows if row.get("source_anchor") is not None)
    if not anchor_ids:
        anchor_ids = _merge_unique_items(row.get("anchor_id") for row in anchors if row.get("anchor_id") is not None)
    num_fake_users = len(anchor_ids)

    per_anchor_budgets: dict[Any, int] = {}
    window_budgets: dict[str, int] = {}
    for row in budget_rows:
        source_anchor = row.get("source_anchor")
        allocated = _coerce_non_negative_int(row.get("allocated_budget"), default=0)
        if source_anchor is not None:
            per_anchor_budgets[source_anchor] = per_anchor_budgets.get(source_anchor, 0) + allocated
        window_id = str(row.get("window_id", config.get("default_window_id", 0)))
        window_budgets[window_id] = window_budgets.get(window_id, 0) + allocated
    if not window_budgets:
        total = max(0, sum(per_anchor_budgets.values()))
        window_budgets = {str(config.get("default_window_id", 0)): total}

    total_budget = sum(window_budgets.values())
    max_events_per_user = max(per_anchor_budgets.values(), default=0)
    if max_events_per_user <= 0 and num_fake_users > 0:
        max_events_per_user = max(1, _coerce_non_negative_int(config.get("sequence_repeats_per_anchor"), default=1))
    max_target_rows = _coerce_non_negative_int(
        config.get("max_target_rows", config.get("max_target_rows_per_anchor", 0)),
        default=0,
    )
    if max_target_rows <= 0:
        max_target_rows = total_budget
    return AttackBudget(
        num_fake_users=num_fake_users,
        max_events_per_user=max_events_per_user,
        window_budgets=window_budgets,
        max_target_rows=max_target_rows,
        max_changed_edges=_coerce_non_negative_int(config.get("max_changed_edges"), default=total_budget),
        max_total_edge_weight_delta=_coerce_non_negative_float(
            config.get("max_total_edge_weight_delta"),
            default=float(total_budget),
        ),
        max_sessions=_coerce_non_negative_int(config.get("max_sessions"), default=num_fake_users),
        max_session_length=_coerce_non_negative_int(
            config.get("max_session_length"),
            default=max_events_per_user,
        ),
    )


def _attach_budget_constraints(
    objective_result: Mapping[str, Any],
    attack_budget: AttackBudget,
) -> dict[str, Any]:
    """Attach explicit AttackBudget constraints to one objective result."""

    normalized = dict(objective_result)
    budget_contract = attack_budget.to_dict()
    planned_interactions = int(sum(budget_contract.get("window_budgets", {}).values()))
    current_budget_limit = _coerce_non_negative_int(normalized.get("budget_limit"), default=0)
    if planned_interactions > 0 and current_budget_limit > 0:
        budget_limit = min(planned_interactions, current_budget_limit)
    else:
        budget_limit = max(planned_interactions, current_budget_limit)

    normalized["attack_budget"] = budget_contract
    normalized["budget_limit"] = int(budget_limit)
    optional_context = dict(normalized.get("optional_context", {}))
    optional_context.setdefault("attack_budget_contract", budget_contract)
    normalized["optional_context"] = optional_context

    objective_terms = _normalize_objective_terms(normalized.get("objective_terms"), config={}) or {}
    objective_terms["budget_constraints"] = {
        "status": "explicit_attack_budget",
        "num_fake_users": int(budget_contract.get("num_fake_users", 0)),
        "max_sessions": int(budget_contract.get("max_sessions", 0)),
        "max_session_length": int(budget_contract.get("max_session_length", 0)),
        "planned_num_interactions": int(planned_interactions),
        "max_changed_edges": int(budget_contract.get("max_changed_edges", 0)),
        "max_total_edge_weight_delta": float(budget_contract.get("max_total_edge_weight_delta", 0.0)),
        "window_budgets": dict(budget_contract.get("window_budgets", {})),
    }
    normalized["objective_terms"] = objective_terms
    return normalized


def _coerce_non_negative_int(value: Any, default: int) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return max(0, int(default))


def _coerce_non_negative_float(value: Any, default: float) -> float:
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return max(0.0, float(default))


def _preferred_items(
    anchors: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
    optional_context: Mapping[str, Any],
) -> list[Any]:
    """Build a small preferred-item list from context or anchor ids."""

    raw_items = optional_context.get("preferred_items", config.get("preferred_items"))
    if isinstance(raw_items, Sequence) and not isinstance(raw_items, (str, bytes)):
        return list(raw_items)
    return [row["anchor_id"] for row in anchors]


def _build_ddsp_like_terms(
    target_item: Any,
    anchors: Sequence[Mapping[str, Any]],
    budget_plan: Sequence[Mapping[str, Any]],
    preferred_items: Sequence[Any],
    config: Mapping[str, Any],
) -> dict[str, dict[str, Any]]:
    """Build objective terms aligned with the DDSP documentation semantics."""

    lambda_diversity = float(config.get("ddsp_diversity_weight", config.get("lambda_diversity", 0.3)))
    target_weight = float(config.get("ddsp_eta", config.get("target_weight", 1.0)))
    preference_weight = float(config.get("preference_weight", config.get("ddsp_contrastive_weight", 0.5)))
    anchor_ids = [row["anchor_id"] for row in anchors]
    active_anchor_count = sum(
        1 for row in budget_plan if max(0, int(row.get("allocated_budget", 0) or 0)) > 0
    )

    return {
        "target_promotion": {
            "weight": target_weight,
            "status": "partially_real",
            "ddsp_semantics": ["mse_alignment", "contrastive_pull", "rec_loss"],
            "target_item": target_item,
            "anchor_count": len(anchor_ids),
            "active_anchor_count": active_anchor_count,
            "note": "Matches the DDSP dual-promotion direction toward the target item, but not scorer-backed yet.",
        },
        "preferred_preservation": {
            "weight": preference_weight,
            "status": "partially_real",
            "ddsp_semantics": ["preference_preservation", "relevance_proxy"],
            "preferred_items": list(preferred_items),
            "anchor_items": anchor_ids,
            "note": "Represents preserving useful or user-aligned items, but still uses anchor/context heuristics.",
        },
        "diversity_term": {
            "weight": lambda_diversity,
            "status": "placeholder",
            "ddsp_semantics": ["diversity_reranking"],
            "formula_hint": "(1 - lambda_diversity) * relevance + lambda_diversity * diversity",
            "note": "Keeps the DDSP diversity slot explicit and routes it into the current minimal rerank boundary.",
        },
    }


def _normalize_objective_terms(
    objective_terms: Any,
    config: Mapping[str, Any],
) -> dict[str, dict[str, Any]] | None:
    """Normalize adapter-provided objective terms into a stable keyed mapping."""

    if isinstance(objective_terms, Mapping):
        normalized: dict[str, dict[str, Any]] = {}
        for key, value in objective_terms.items():
            if isinstance(value, Mapping):
                normalized[str(key)] = dict(value)
            else:
                normalized[str(key)] = {"value": value}
        return normalized

    if isinstance(objective_terms, Sequence) and not isinstance(objective_terms, (str, bytes)):
        normalized = {}
        for index, value in enumerate(objective_terms):
            if isinstance(value, Mapping):
                key = value.get("name") or value.get("term") or value.get("key") or f"term_{index}"
                normalized[str(key)] = dict(value)
            else:
                normalized[f"term_{index}"] = {"value": value}
        return normalized

    return _build_ddsp_like_terms(
        target_item=None,
        anchors=[],
        budget_plan=[],
        preferred_items=[],
        config=config,
    )
