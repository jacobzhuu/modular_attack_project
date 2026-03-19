"""Minimal payload-to-interaction conversion for the low-risk integration phase."""

from typing import Any, Mapping, Sequence

_PAYLOAD_FIELDS = ("sybil_id", "item_id", "event_time", "role", "source_anchor")
_INTERACTION_FIELDS = (
    "user_id",
    "item_id",
    "timestamp",
    "source",
    "role",
    "session_id",
    "session_index",
    "event_index_in_session",
    "window_id",
)


def write_payload_to_interactions(
    payload_records: Sequence[Mapping[str, Any]],
    base_schema: Mapping[str, Any] | None = None,
    config: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Normalize payload records into interaction-format rows.

    The current version only builds a dependency-free table that is ready for
    future export. It does not perform real file writeback yet.

    Future replacement points:
    - real CSV/TSV/Parquet materialization
    - alignment to the main project's final interaction schema
    """

    config = dict(config or {})
    schema_defaults = _schema_defaults(base_schema)
    rows = _normalize_payload_records(payload_records)
    session_aware = any(row.get("session_id") is not None for row in rows)
    default_source = (
        "ddsp_payload_session_aware"
        if session_aware
        else "ddsp_payload"
    )
    source_name = str(config.get("payload_source", default_source))

    normalized_rows: list[dict[str, Any]] = []
    for row in rows:
        fake_user_id = row.get("fake_user_id", row["sybil_id"])
        session_id = row.get("session_id")
        if session_aware and session_id is None:
            session_id = f"{fake_user_id}_session_1"
        interaction_row = dict(schema_defaults)
        interaction_row.update(
            {
                "user_id": _payload_user_id(fake_user_id, config),
                "item_id": row["item_id"],
                "timestamp": row["event_time"],
                "source": source_name,
                "role": row["role"],
                "session_id": session_id,
                "session_index": row.get("session_index"),
                "event_index_in_session": row.get("event_index_in_session"),
                "window_id": row.get("window_id"),
            }
        )
        for key, value in row.items():
            if key in ("sybil_id", "event_time"):
                continue
            if key not in interaction_row:
                interaction_row[key] = value
        normalized_rows.append(_ordered_interaction_row(interaction_row))
    return normalized_rows


def _normalize_payload_records(payload_records: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Validate and normalize payload records for interaction conversion."""

    rows = list(payload_records or [])
    if not rows:
        raise ValueError("payload_records must contain at least one record")

    normalized_rows: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        if not isinstance(row, Mapping):
            raise ValueError(f"payload_records[{index}] must be a mapping")
        missing = sorted(field for field in _PAYLOAD_FIELDS if field not in row)
        if missing:
            raise ValueError(f"payload_records[{index}] is missing required fields: {', '.join(missing)}")
        normalized_rows.append(dict(row))
    return normalized_rows


def _schema_defaults(base_schema: Mapping[str, Any] | None) -> dict[str, Any]:
    """Extract default interaction fields from an optional schema mapping."""

    if not isinstance(base_schema, Mapping):
        return {}
    defaults = dict(base_schema.get("defaults", {})) if isinstance(base_schema.get("defaults"), Mapping) else {}
    for key, value in base_schema.items():
        if key != "defaults":
            defaults.setdefault(key, value)
    return defaults


def _payload_user_id(sybil_id: Any, config: Mapping[str, Any]) -> str:
    """Map a payload sybil id into the interaction-level user id."""

    prefix = config.get("interaction_user_prefix")
    sybil_text = str(sybil_id)
    if not prefix:
        return sybil_text
    return f"{prefix}{sybil_text}"


def _ordered_interaction_row(row: Mapping[str, Any]) -> dict[str, Any]:
    """Return an interaction row with stable leading fields."""

    ordered: dict[str, Any] = {field: row.get(field) for field in _INTERACTION_FIELDS}
    for key, value in row.items():
        if key not in ordered:
            ordered[key] = value
    return ordered
