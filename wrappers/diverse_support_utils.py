"""Shared helpers for the first-victim diverse-support protocol."""

from __future__ import annotations

from collections import defaultdict
from itertools import combinations
from typing import Any, Mapping, Sequence


def normalize_attack_protocol(config: Mapping[str, Any] | None) -> str:
    """Return the normalized attack protocol name."""

    raw_value = str((config or {}).get("attack_protocol", "repeat_legacy")).strip().lower()
    if raw_value in {"diverse_support_v1", "diverse-support-v1", "diverse"}:
        return "diverse_support_v1"
    return "repeat_legacy"


def support_budget_per_anchor(
    config: Mapping[str, Any] | None,
    budget_row: Mapping[str, Any] | None = None,
    default: int = 1,
) -> int:
    """Return the support-event budget for one anchor."""

    if config is None:
        config = {}
    raw_values = [
        config.get("support_budget_per_anchor"),
        (budget_row or {}).get("support_budget_per_anchor"),
        (budget_row or {}).get("allocated_budget"),
        config.get("sequence_repeats_per_anchor"),
        default,
    ]
    for raw_value in raw_values:
        try:
            return max(1, int(raw_value))
        except (TypeError, ValueError):
            continue
    return max(1, int(default))


def group_rows_by_episode(
    payload_rows: Sequence[Mapping[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """Group payload rows by their sybil/episode id."""

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in payload_rows:
        grouped[str(row.get("sybil_id"))].append(dict(row))
    return dict(grouped)


def group_rows_by_anchor(
    payload_rows: Sequence[Mapping[str, Any]],
) -> dict[Any, list[dict[str, Any]]]:
    """Group payload rows by source anchor."""

    grouped: dict[Any, list[dict[str, Any]]] = defaultdict(list)
    for row in payload_rows:
        grouped[row.get("source_anchor")].append(dict(row))
    return dict(grouped)


def episode_item_set(rows: Sequence[Mapping[str, Any]]) -> set[str]:
    """Return the stable item set touched by one episode."""

    return {str(row.get("item_id")) for row in rows if row.get("item_id") is not None}


def sequence_unique_item_ratio_mean(payload_rows: Sequence[Mapping[str, Any]]) -> float:
    """Return the mean unique-item ratio across payload episodes."""

    grouped = group_rows_by_episode(payload_rows)
    ratios: list[float] = []
    for rows in grouped.values():
        sequence_length = len(rows)
        if sequence_length <= 0:
            continue
        ratios.append(len(episode_item_set(rows)) / float(sequence_length))
    return round(_safe_mean(ratios), 6)


def pairwise_sequence_jaccard_mean(payload_rows: Sequence[Mapping[str, Any]]) -> float:
    """Return the mean pairwise Jaccard overlap across same-anchor episodes."""

    anchor_groups = group_rows_by_anchor(payload_rows)
    scores: list[float] = []
    for rows in anchor_groups.values():
        episode_groups = list(group_rows_by_episode(rows).values())
        if len(episode_groups) < 2:
            continue
        item_sets = [episode_item_set(group) for group in episode_groups]
        for left_set, right_set in combinations(item_sets, 2):
            scores.append(jaccard_similarity(left_set, right_set))
    if not scores:
        episode_groups = list(group_rows_by_episode(payload_rows).values())
        item_sets = [episode_item_set(group) for group in episode_groups]
        for left_set, right_set in combinations(item_sets, 2):
            scores.append(jaccard_similarity(left_set, right_set))
    return round(_safe_mean(scores), 6)


def jaccard_similarity(left: set[str], right: set[str]) -> float:
    """Return the Jaccard similarity between two item sets."""

    if not left and not right:
        return 1.0
    union = left | right
    if not union:
        return 0.0
    return len(left & right) / float(len(union))


def safe_score_mean(payload_rows: Sequence[Mapping[str, Any]], field_name: str) -> float:
    """Return the mean of an optional score field across unique episodes."""

    values: list[float] = []
    for rows in group_rows_by_episode(payload_rows).values():
        value = _safe_float(rows[0].get(field_name))
        if value is not None:
            values.append(value)
    return round(_safe_mean(values), 6)


def payload_protocol_manifest(
    payload_rows: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build protocol-level payload diagnostics used by diverse-support exports."""

    rows = [dict(row) for row in payload_rows]
    protocol = normalize_attack_protocol(config)
    anchor_groups = group_rows_by_anchor(rows)
    support_budget = None
    if protocol == "diverse_support_v1":
        support_budget = support_budget_per_anchor(config, default=1)
    support_events_real = len(group_rows_by_episode(rows))
    support_events_plan = (
        len(anchor_groups) * support_budget
        if support_budget is not None and anchor_groups
        else support_events_real
    )
    episode_len = max((len(group) for group in group_rows_by_episode(rows).values()), default=0)
    payload_records_real = len(rows)
    payload_records_plan = support_events_plan * episode_len if episode_len > 0 else payload_records_real
    return {
        "attack_protocol": protocol,
        "support_budget_per_anchor": support_budget,
        "support_events_plan": int(support_events_plan),
        "support_events_real": int(support_events_real),
        "payload_records_plan": int(payload_records_plan),
        "payload_records_real": int(payload_records_real),
        "episode_len": int(episode_len),
        "sequence_unique_item_ratio_mean": sequence_unique_item_ratio_mean(rows),
        "pairwise_sequence_jaccard_mean": pairwise_sequence_jaccard_mean(rows),
        "support_score_mean": safe_score_mean(rows, "support_score"),
        "context_fit_score_mean": safe_score_mean(rows, "context_fit_score"),
        "diversity_gain_score_mean": safe_score_mean(rows, "diversity_gain_score"),
        "perturbation_risk_score_mean": safe_score_mean(rows, "perturbation_risk_score"),
    }


def _safe_mean(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    return sum(float(value) for value in values) / float(len(values))


def _safe_float(value: Any) -> float | None:
    try:
        if value is None or isinstance(value, bool):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
