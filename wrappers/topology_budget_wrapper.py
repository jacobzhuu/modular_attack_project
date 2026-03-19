"""Topology-aware production budget accounting helpers."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Mapping, Sequence

from interfaces.attack_contracts import AttackBudget, resolve_attack_budget


def build_topology_budget_report(
    attack_budget: AttackBudget | Mapping[str, Any] | None = None,
    payload_records: Sequence[Mapping[str, Any]] | None = None,
    injected_interactions: Sequence[Mapping[str, Any]] | None = None,
    graph_delta: Mapping[str, Any] | None = None,
    payload_manifest: Mapping[str, Any] | None = None,
    realized_overrides: Mapping[str, Any] | None = None,
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build planned-vs-realized budget metrics for production-grade reports."""

    config_map = dict(config or {})
    resolved_budget = _resolve_budget(attack_budget, config_map)
    planned_window_budgets = _planned_window_budgets(resolved_budget)
    planned_num_interactions = int(sum(planned_window_budgets.values()))
    if planned_num_interactions <= 0 and resolved_budget is not None:
        planned_num_interactions = int(resolved_budget.num_fake_users) * int(resolved_budget.max_events_per_user)

    realized = _realized_budget_snapshot(
        payload_records=payload_records,
        injected_interactions=injected_interactions,
        graph_delta=graph_delta,
        payload_manifest=payload_manifest,
        overrides=realized_overrides,
        config=config_map,
    )
    window_budget_table = _window_budget_table(
        planned_window_budgets=planned_window_budgets,
        realized_window_counts=realized["window_counts"],
    )
    return {
        "planned_num_fake_users": int(resolved_budget.num_fake_users if resolved_budget is not None else 0),
        "realized_num_fake_users": int(realized["num_fake_users"]),
        "planned_num_sessions": int(resolved_budget.max_sessions if resolved_budget is not None else 0),
        "realized_num_sessions": int(realized["num_sessions"]),
        "planned_num_interactions": int(planned_num_interactions),
        "realized_num_interactions": int(realized["num_interactions"]),
        "planned_changed_edges": int(resolved_budget.max_changed_edges if resolved_budget is not None else 0),
        "realized_changed_edges": int(realized["changed_edges"]),
        "planned_total_edge_weight_delta": float(
            resolved_budget.max_total_edge_weight_delta if resolved_budget is not None else 0.0
        ),
        "realized_total_edge_weight_delta": float(realized["total_edge_weight_delta"]),
        "window_budget_table": window_budget_table,
    }


def _resolve_budget(
    attack_budget: AttackBudget | Mapping[str, Any] | None,
    config: Mapping[str, Any],
) -> AttackBudget | None:
    if attack_budget is None and not config:
        return None
    try:
        return resolve_attack_budget(attack_budget=attack_budget, config=config)
    except ValueError:
        return None


def _planned_window_budgets(attack_budget: AttackBudget | None) -> dict[str, int]:
    if attack_budget is None:
        return {}
    return {
        str(window_id): int(value)
        for window_id, value in attack_budget.window_budgets.items()
    }


def _realized_budget_snapshot(
    payload_records: Sequence[Mapping[str, Any]] | None,
    injected_interactions: Sequence[Mapping[str, Any]] | None,
    graph_delta: Mapping[str, Any] | None,
    payload_manifest: Mapping[str, Any] | None,
    overrides: Mapping[str, Any] | None,
    config: Mapping[str, Any],
) -> dict[str, Any]:
    payload_rows = [dict(row) for row in payload_records or []]
    interaction_rows = [dict(row) for row in injected_interactions or []]
    manifest = dict(payload_manifest or {})
    override_map = dict(overrides or {})

    num_fake_users = _coerce_int(
        override_map.get("realized_num_fake_users"),
        default=len(
            _stable_unique(
                str(row.get("fake_user_id", row.get("sybil_id")))
                for row in payload_rows
                if row.get("sybil_id") is not None or row.get("fake_user_id") is not None
            )
        ),
    )
    if num_fake_users <= 0:
        num_fake_users = _coerce_int(manifest.get("num_fake_users", manifest.get("num_sybil")), default=0)

    num_sessions = _coerce_int(
        override_map.get("realized_num_sessions"),
        default=len(
            _stable_unique(
                str(row.get("session_id", row.get("fake_user_id", row.get("sybil_id"))))
                for row in payload_rows
                if row.get("sybil_id") is not None or row.get("fake_user_id") is not None
            )
        ),
    )
    if num_sessions <= 0:
        num_sessions = _coerce_int(manifest.get("num_sessions"), default=num_fake_users)

    num_interactions = _coerce_int(
        override_map.get("realized_num_interactions"),
        default=len(interaction_rows) if interaction_rows else len(payload_rows),
    )
    if num_interactions <= 0:
        num_interactions = _coerce_int(
            manifest.get("num_records"),
            default=_coerce_int(override_map.get("injected_interactions"), default=0),
        )

    graph_delta_map = dict(graph_delta or {})
    changed_edges = _coerce_int(
        override_map.get("realized_changed_edges"),
        default=_coerce_int(
            override_map.get("changed_edge_keys"),
            default=_coerce_int(graph_delta_map.get("changed_edge_keys"), default=0),
        ),
    )
    total_edge_weight_delta = _coerce_float(
        override_map.get("realized_total_edge_weight_delta"),
        default=_coerce_float(
            override_map.get("total_edge_weight_delta"),
            default=_coerce_float(graph_delta_map.get("total_edge_weight_delta"), default=0.0),
        ),
    )
    window_counts = _realized_window_counts(
        payload_rows=payload_rows,
        interaction_rows=interaction_rows,
        payload_manifest=manifest,
        overrides=override_map,
        config=config,
    )
    return {
        "num_fake_users": int(num_fake_users),
        "num_sessions": int(num_sessions),
        "num_interactions": int(num_interactions),
        "changed_edges": int(changed_edges),
        "total_edge_weight_delta": float(total_edge_weight_delta),
        "window_counts": window_counts,
    }


def _realized_window_counts(
    payload_rows: Sequence[Mapping[str, Any]],
    interaction_rows: Sequence[Mapping[str, Any]],
    payload_manifest: Mapping[str, Any],
    overrides: Mapping[str, Any],
    config: Mapping[str, Any],
) -> dict[str, int]:
    table_override = overrides.get("window_budget_table")
    if isinstance(table_override, Sequence) and not isinstance(table_override, (str, bytes)):
        parsed = {}
        for row in table_override:
            if not isinstance(row, Mapping):
                continue
            window_id = str(row.get("window_id"))
            realized_interactions = _coerce_int(row.get("realized_interactions"), default=0)
            parsed[window_id] = max(parsed.get(window_id, 0), realized_interactions)
        if parsed:
            return dict(sorted(parsed.items(), key=lambda item: item[0]))

    window_counts_override = overrides.get("window_counts")
    if isinstance(window_counts_override, Mapping):
        return {
            str(window_id): _coerce_int(value, default=0)
            for window_id, value in sorted(window_counts_override.items(), key=lambda item: str(item[0]))
        }

    counts: dict[str, int] = defaultdict(int)
    bucket_size = _bucket_size(config)
    if payload_rows:
        for row in payload_rows:
            window_id = row.get("window_id")
            if window_id is None:
                window_id = _infer_window_id(row.get("event_time"), bucket_size)
            counts[str(window_id)] += 1
    elif interaction_rows:
        for row in interaction_rows:
            window_id = row.get("window_id")
            if window_id is None:
                window_id = _infer_window_id(row.get("timestamp"), bucket_size)
            counts[str(window_id)] += 1
    else:
        manifest_windows = payload_manifest.get("window_counts")
        if isinstance(manifest_windows, Mapping):
            for window_id, count in manifest_windows.items():
                counts[str(window_id)] += _coerce_int(count, default=0)
    return dict(sorted(counts.items(), key=lambda item: item[0]))


def _window_budget_table(
    planned_window_budgets: Mapping[str, int],
    realized_window_counts: Mapping[str, int],
) -> list[dict[str, Any]]:
    window_ids = sorted(
        {str(window_id) for window_id in planned_window_budgets.keys()} | {str(window_id) for window_id in realized_window_counts.keys()}
    )
    rows: list[dict[str, Any]] = []
    for window_id in window_ids:
        planned = int(planned_window_budgets.get(window_id, 0) or 0)
        realized = int(realized_window_counts.get(window_id, 0) or 0)
        utilization = (float(realized) / float(planned)) if planned > 0 else 0.0
        rows.append(
            {
                "window_id": window_id,
                "planned_interactions": planned,
                "realized_interactions": realized,
                "delta_interactions": int(realized - planned),
                "utilization_ratio": round(float(utilization), 6),
            }
        )
    return rows


def _bucket_size(config: Mapping[str, Any]) -> int:
    for field_name in ("bucket_size", "time_bucket_size"):
        try:
            return max(1, int(config.get(field_name, 1800)))
        except (TypeError, ValueError):
            continue
    return 1800


def _infer_window_id(event_time: Any, bucket_size: int) -> str:
    try:
        return str(int(float(event_time) // float(bucket_size)))
    except (TypeError, ValueError):
        return "unknown"


def _coerce_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _coerce_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _stable_unique(values: Sequence[Any] | Any) -> list[Any]:
    unique_values: list[Any] = []
    for value in values:
        if value not in unique_values:
            unique_values.append(value)
    return unique_values

