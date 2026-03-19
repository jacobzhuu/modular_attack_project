"""Minimal interaction merge for graph-input preparation."""

from typing import Any, Iterable, Mapping, Sequence

from wrappers.graph_builder_wrapper import build_graph_inputs

_REQUIRED_FIELDS = ("user_id", "item_id", "timestamp")
_LEADING_FIELDS = ("user_id", "item_id", "timestamp", "source", "role")


def apply_payload_to_graph_inputs(
    base_interactions: Sequence[Mapping[str, Any]],
    injected_interactions: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Merge interactions and delegate graph-input construction.

    The current version only performs:
    - interaction normalization
    - log merging
    - small update statistics
    - graph building through `build_graph_inputs(...)`

    This wrapper is responsible for log-level merging; `graph_builder_wrapper`
    is responsible for turning merged interactions into minimal graph inputs.
    Future replacement points are:
    - tighter schema alignment with the main project's interaction pipeline
    - integration with a real graph rebuild utility behind the graph builder
    """

    config = dict(config or {})
    base_rows = _normalize_interactions(
        base_interactions,
        default_source=str(config.get("base_source", "organic")),
        default_role=str(config.get("base_role", "organic")),
        label="base_interactions",
    )
    injected_rows = _normalize_interactions(
        injected_interactions,
        default_source="ddsp_payload",
        default_role=str(config.get("injected_role", "injected")),
        label="injected_interactions",
    )
    base_user_ids = {row["user_id"] for row in base_rows}

    merged_rows = list(base_rows) + list(injected_rows)
    if config.get("sort_merged_by_timestamp", True):
        merged_rows.sort(key=lambda row: _timestamp_sort_key(row["timestamp"]))
    graph_inputs = build_graph_inputs(merged_rows, config=config)

    manifest = {
        "base_num_records": len(base_rows),
        "injected_num_records": len(injected_rows),
        "merged_num_records": len(merged_rows),
        "unique_users_added": _stable_unique(row["user_id"] for row in injected_rows if row["user_id"] not in base_user_ids),
        "unique_items_touched": _stable_unique(row["item_id"] for row in injected_rows),
        "time_range": _time_range(row["timestamp"] for row in merged_rows),
    }
    return {
        "merged_interactions": merged_rows,
        "graph_inputs": graph_inputs,
        "graph_update_manifest": manifest,
    }


def _normalize_interactions(
    rows: Sequence[Mapping[str, Any]],
    default_source: str,
    default_role: str,
    label: str,
) -> list[dict[str, Any]]:
    """Normalize interaction rows into a stable graph-input table."""

    normalized_rows: list[dict[str, Any]] = []
    for index, row in enumerate(rows or []):
        if not isinstance(row, Mapping):
            raise ValueError(f"{label}[{index}] must be a mapping")
        missing = sorted(field for field in _REQUIRED_FIELDS if field not in row)
        if missing:
            raise ValueError(f"{label}[{index}] is missing required fields: {', '.join(missing)}")
        normalized = dict(row)
        normalized.setdefault("source", default_source)
        normalized.setdefault("role", default_role)
        normalized_rows.append(_ordered_interaction_row(normalized))
    return normalized_rows


def _ordered_interaction_row(row: Mapping[str, Any]) -> dict[str, Any]:
    """Return a row with stable leading fields for graph-input handoff."""

    ordered: dict[str, Any] = {field: row.get(field) for field in _LEADING_FIELDS}
    for key, value in row.items():
        if key not in ordered:
            ordered[key] = value
    return ordered


def _stable_unique(values: Iterable[Any]) -> list[Any]:
    """Return unique values in first-seen order without sorting dependencies."""

    unique_values: list[Any] = []
    for value in values:
        if value not in unique_values:
            unique_values.append(value)
    return unique_values


def _timestamp_sort_key(value: Any) -> tuple[int, Any]:
    """Build a stable sort key for mixed timestamp values."""

    if isinstance(value, bool):
        return (0, int(value))
    if isinstance(value, (int, float)):
        return (0, value)
    try:
        return (0, float(value))
    except (TypeError, ValueError):
        return (1, str(value))


def _time_range(values: Iterable[Any]) -> dict[str, Any]:
    """Build a small time-range summary from merged interaction timestamps."""

    timestamps = list(values)
    if not timestamps:
        return {"start": None, "end": None}
    ordered = sorted(timestamps, key=_timestamp_sort_key)
    return {"start": ordered[0], "end": ordered[-1]}
