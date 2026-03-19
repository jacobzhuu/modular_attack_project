"""Session-aware payload normalization for production-grade budget accounting."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Mapping, Sequence

from interfaces.attack_contracts import AttackBudget, resolve_attack_budget


_REQUIRED_FIELDS = ("sybil_id", "item_id", "event_time", "role", "source_anchor")


def write_session_payload(
    payload_rows: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any] | None = None,
    attack_budget: AttackBudget | Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return payload rows with optional session metadata plus a session manifest."""

    config_map = dict(config or {})
    rows = _normalize_rows(payload_rows)
    resolved_budget = _resolve_budget(attack_budget, config_map)
    session_aware = _session_aware_enabled(config_map, rows)
    if session_aware:
        rows = _attach_session_metadata(rows, config_map, resolved_budget)
    manifest = _build_session_manifest(rows, session_aware=session_aware)
    return {
        "payload_records": rows,
        "session_manifest": manifest,
    }


def _normalize_rows(payload_rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    rows = [dict(row) for row in payload_rows or []]
    if not rows:
        raise ValueError("payload_rows must contain at least one record")
    for index, row in enumerate(rows):
        missing = sorted(field for field in _REQUIRED_FIELDS if field not in row)
        if missing:
            raise ValueError(f"payload_rows[{index}] is missing required fields: {', '.join(missing)}")
        if row.get("fake_user_id") is None:
            row["fake_user_id"] = str(row["sybil_id"])
    return rows


def _resolve_budget(
    attack_budget: AttackBudget | Mapping[str, Any] | None,
    config: Mapping[str, Any],
) -> AttackBudget | None:
    if attack_budget is None:
        raw_embedded = config.get("attack_budget") or config.get("attack_budget_contract")
    else:
        raw_embedded = attack_budget
    if raw_embedded is None:
        return None
    try:
        return resolve_attack_budget(raw_embedded, config=config)
    except ValueError:
        return None


def _session_aware_enabled(
    config: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
) -> bool:
    if any(row.get("session_id") is not None for row in rows):
        return True
    flags = (
        config.get("session_aware_generation"),
        config.get("session_aware_payload"),
        config.get("session_aware_writeback"),
    )
    if any(bool(flag) for flag in flags):
        return True
    return str(config.get("attack_execution_mode", "paper")).strip().lower() == "production"


def _attach_session_metadata(
    rows: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
    attack_budget: AttackBudget | None,
) -> list[dict[str, Any]]:
    normalized = [dict(row) for row in rows]
    max_session_length = _max_session_length(config, attack_budget)
    max_sessions = _max_sessions(config, attack_budget)
    bucket_size = _bucket_size(config)

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in normalized:
        grouped[str(row["sybil_id"])].append(row)

    sessionized: list[dict[str, Any]] = []
    for fake_user_id, group_rows in grouped.items():
        ordered = sorted(
            group_rows,
            key=lambda row: (_event_time_sort_value(row.get("event_time")), str(row.get("item_id"))),
        )
        session_index = 0
        event_index = 0
        current_session_id = None
        for row in ordered:
            if current_session_id is None or event_index >= max_session_length:
                session_index += 1
                if max_sessions > 0:
                    session_index = min(session_index, max_sessions)
                event_index = 0
                current_session_id = f"{fake_user_id}_session_{session_index}"
            row["fake_user_id"] = fake_user_id
            row["session_index"] = int(session_index)
            row["session_id"] = row.get("session_id") or current_session_id
            row["event_index_in_session"] = int(event_index)
            if row.get("window_id") is None:
                row["window_id"] = _infer_window_id(row.get("event_time"), bucket_size=bucket_size)
            event_index += 1
            sessionized.append(row)
    return sessionized


def _max_session_length(config: Mapping[str, Any], attack_budget: AttackBudget | None) -> int:
    candidates = [
        config.get("max_session_length"),
        config.get("session_payload_max_length"),
        attack_budget.max_session_length if attack_budget is not None else None,
        3,
    ]
    for value in candidates:
        try:
            return max(1, int(value))
        except (TypeError, ValueError):
            continue
    return 3


def _max_sessions(config: Mapping[str, Any], attack_budget: AttackBudget | None) -> int:
    candidates = [
        config.get("max_sessions"),
        attack_budget.max_sessions if attack_budget is not None else None,
    ]
    for value in candidates:
        try:
            return max(0, int(value))
        except (TypeError, ValueError):
            continue
    return 0


def _bucket_size(config: Mapping[str, Any]) -> int:
    for field_name in ("bucket_size", "time_bucket_size"):
        try:
            return max(1, int(config.get(field_name, 1800)))
        except (TypeError, ValueError):
            continue
    return 1800


def _infer_window_id(event_time: Any, bucket_size: int) -> str:
    try:
        value = float(event_time)
    except (TypeError, ValueError):
        return "unknown"
    return str(int(value // float(bucket_size)))


def _event_time_sort_value(event_time: Any) -> tuple[int, float]:
    try:
        return (0, float(event_time))
    except (TypeError, ValueError):
        return (1, 0.0)


def _build_session_manifest(
    rows: Sequence[Mapping[str, Any]],
    session_aware: bool,
) -> dict[str, Any]:
    fake_users = _stable_unique(
        str(row.get("fake_user_id", row.get("sybil_id")))
        for row in rows
    )
    session_ids = _stable_unique(
        str(row.get("session_id", row.get("fake_user_id", row.get("sybil_id"))))
        for row in rows
    )
    rows_by_session: dict[str, int] = defaultdict(int)
    sessions_by_fake_user: dict[str, set[str]] = defaultdict(set)
    window_counts: dict[str, int] = defaultdict(int)
    for row in rows:
        fake_user_id = str(row.get("fake_user_id", row.get("sybil_id")))
        session_id = str(row.get("session_id", fake_user_id))
        rows_by_session[session_id] += 1
        sessions_by_fake_user[fake_user_id].add(session_id)
        window_counts[str(row.get("window_id", "unknown"))] += 1
    session_lengths = list(rows_by_session.values())
    avg_session_length = (
        float(sum(session_lengths)) / float(len(session_lengths))
        if session_lengths
        else 0.0
    )
    return {
        "session_aware_generation": bool(session_aware),
        "num_fake_users": len(fake_users),
        "num_sessions": len(session_ids),
        "fake_user_ids": list(fake_users),
        "session_ids": list(session_ids),
        "fake_user_session_counts": {
            fake_user_id: len(session_ids_for_user)
            for fake_user_id, session_ids_for_user in sorted(sessions_by_fake_user.items())
        },
        "avg_session_length": round(float(avg_session_length), 6),
        "max_session_length": max(session_lengths) if session_lengths else 0,
        "session_length_stats": {
            "min": min(session_lengths) if session_lengths else 0,
            "max": max(session_lengths) if session_lengths else 0,
            "mean": round(float(avg_session_length), 6),
        },
        "window_counts": dict(sorted(window_counts.items(), key=lambda item: item[0])),
    }


def _stable_unique(values: Sequence[Any] | Any) -> list[Any]:
    unique_values: list[Any] = []
    for value in values:
        if value not in unique_values:
            unique_values.append(value)
    return unique_values

