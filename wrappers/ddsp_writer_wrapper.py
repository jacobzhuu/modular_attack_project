"""Minimal DDSP writer entry for the low-risk integration phase."""

from typing import Any, Iterable, Mapping, Sequence

from adapters.ddsp import injection_writer
from wrappers.diverse_support_utils import payload_protocol_manifest
from wrappers.session_payload_writer import write_session_payload

_REQUIRED_FIELDS = ("sybil_id", "item_id", "event_time", "role", "source_anchor")


def write_ddsp_payload(
    payload_rows: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any] | None = None,
    output_dir: str | None = None,
) -> dict[str, Any]:
    """Return normalized payload records plus a stable manifest summary.

    This wrapper only fixes the writer boundary in the current phase. It:

    - validates and normalizes dependency-free payload rows
    - tries safe pure-function style helpers in `adapters.ddsp.injection_writer`
    - otherwise builds a generic writer skeleton with `payload_records` and
      `payload_manifest`

    Current phase does not perform real log writeback, graph updates, or DDSP
    training-loop coupling. Future replacement points are:
    - sequence/log export materialization under `output_dir`
    - graph-event writeback and injection manifests
    - coupling to the real DDSP writer stack once its APIs are stable
    """

    config = dict(config or {})
    normalized_rows = _normalize_payload_rows(payload_rows)
    session_output = write_session_payload(
        payload_rows=normalized_rows,
        config=config,
        attack_budget=config.get("attack_budget") or config.get("attack_budget_contract"),
    )
    session_rows = _normalize_payload_rows(session_output["payload_records"])
    session_manifest = dict(session_output["session_manifest"])
    resolved_output_dir = _normalize_output_dir(output_dir or config.get("output_dir"))

    helper_result = _try_writer_helpers(session_rows, config, resolved_output_dir)
    if helper_result is not None:
        helper_manifest = dict(helper_result.get("payload_manifest", {}))
        helper_manifest.update(_session_manifest_fields(session_manifest))
        helper_result["payload_manifest"] = helper_manifest
        return helper_result

    return {
        "payload_records": session_rows,
        "payload_manifest": _build_payload_manifest(
            session_rows,
            resolved_output_dir,
            config=config,
            session_manifest=session_manifest,
        ),
    }


def _normalize_payload_rows(payload_rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Normalize payload rows into a JSON/CSV-ready table-like structure."""

    rows = list(payload_rows or [])
    if not rows:
        raise ValueError("payload_rows must contain at least one record")

    extra_fields: set[str] = set()
    normalized_source_rows: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        if not isinstance(row, Mapping):
            raise ValueError(f"payload_rows[{index}] must be a mapping")
        missing = sorted(field for field in _REQUIRED_FIELDS if field not in row)
        if missing:
            raise ValueError(f"payload_rows[{index}] is missing required fields: {', '.join(missing)}")
        normalized_row = dict(row)
        normalized_source_rows.append(normalized_row)
        extra_fields.update(key for key in normalized_row if key not in _REQUIRED_FIELDS)

    ordered_fields = list(_REQUIRED_FIELDS) + sorted(extra_fields)
    normalized_rows: list[dict[str, Any]] = []
    for row in normalized_source_rows:
        normalized_rows.append({field: row.get(field) for field in ordered_fields})
    return normalized_rows


def _try_writer_helpers(
    payload_rows: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any],
    output_dir: str | None,
) -> dict[str, Any] | None:
    """Try conservative writer helper calls without binding to unstable APIs."""

    helper_names = (
        "write_ddsp_payload",
        "package_payload",
        "build_payload_output",
    )
    for helper_name in helper_names:
        helper = getattr(injection_writer, helper_name, None)
        if not callable(helper):
            continue
        for args in (
            (payload_rows, config, output_dir),
            (payload_rows, config),
            (payload_rows,),
        ):
            try:
                result = helper(*args)
            except TypeError:
                continue
            except Exception:
                return None
            normalized = _normalize_writer_result(result, config, output_dir)
            if normalized is not None:
                return normalized
    return None


def _normalize_writer_result(
    result: Any,
    config: Mapping[str, Any],
    output_dir: str | None,
) -> dict[str, Any] | None:
    """Normalize a helper result into the stable writer-output contract."""

    if isinstance(result, Mapping):
        raw_records = result.get("payload_records", result.get("records"))
        if raw_records is None:
            return None
        normalized_rows = _normalize_payload_rows(raw_records)
        session_output = write_session_payload(
            payload_rows=normalized_rows,
            config=config,
            attack_budget=config.get("attack_budget") or config.get("attack_budget_contract"),
        )
        session_rows = _normalize_payload_rows(session_output["payload_records"])
        session_manifest = dict(session_output["session_manifest"])
        base_manifest = _build_payload_manifest(
            session_rows,
            _normalize_output_dir(output_dir or config.get("output_dir")),
            config=config,
            session_manifest=session_manifest,
        )
        helper_manifest = result.get("payload_manifest", result.get("manifest"))
        if isinstance(helper_manifest, Mapping):
            merged_manifest = dict(helper_manifest)
            merged_manifest.update(base_manifest)
        else:
            merged_manifest = base_manifest
        return {
            "payload_records": session_rows,
            "payload_manifest": merged_manifest,
        }

    if isinstance(result, Sequence) and not isinstance(result, (str, bytes)):
        normalized_rows = _normalize_payload_rows(result)
        session_output = write_session_payload(
            payload_rows=normalized_rows,
            config=config,
            attack_budget=config.get("attack_budget") or config.get("attack_budget_contract"),
        )
        session_rows = _normalize_payload_rows(session_output["payload_records"])
        session_manifest = dict(session_output["session_manifest"])
        return {
            "payload_records": session_rows,
            "payload_manifest": _build_payload_manifest(
                session_rows,
                _normalize_output_dir(output_dir or config.get("output_dir")),
                config=config,
                session_manifest=session_manifest,
            ),
        }
    return None


def _build_payload_manifest(
    payload_rows: Sequence[Mapping[str, Any]],
    output_dir: str | None,
    config: Mapping[str, Any] | None = None,
    session_manifest: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a small manifest summary for downstream checks and export."""

    rows = list(payload_rows)
    unique_items = _stable_unique(row["item_id"] for row in rows)
    sybil_ids = _stable_unique(row["sybil_id"] for row in rows)
    manifest = {
        "num_sybil": len(sybil_ids),
        "num_records": len(rows),
        "unique_items": unique_items,
        "num_target_records": sum(1 for row in rows if row["role"] == "target"),
        "num_anchor_records": sum(1 for row in rows if row["role"] == "anchor"),
        "num_filler_records": sum(1 for row in rows if row["role"] == "filler"),
        "time_range": _time_range(row["event_time"] for row in rows),
        "record_fields": list(rows[0].keys()) if rows else list(_REQUIRED_FIELDS),
        "output_dir": output_dir,
    }
    manifest.update(payload_protocol_manifest(rows, config=config))
    manifest.update(_session_manifest_fields(session_manifest))
    manifest.setdefault("num_fake_users", manifest.get("num_sybil", 0))
    manifest.setdefault("num_sessions", manifest.get("num_fake_users", 0))
    return manifest


def _normalize_output_dir(output_dir: Any) -> str | None:
    """Normalize an optional output directory into a stable string value."""

    if output_dir is None:
        return None
    return str(output_dir)


def _stable_unique(values: Iterable[Any]) -> list[Any]:
    """Return unique values in first-seen order without requiring sorting."""

    unique_values: list[Any] = []
    for value in values:
        if value not in unique_values:
            unique_values.append(value)
    return unique_values


def _time_range(event_times: Iterable[Any]) -> dict[str, Any]:
    """Build a small time-range summary from raw event-time values."""

    values = list(event_times)
    if not values:
        return {"start": None, "end": None}
    try:
        return {"start": min(values), "end": max(values)}
    except TypeError:
        ordered = sorted(values, key=lambda value: str(value))
        return {"start": ordered[0], "end": ordered[-1]}


def _session_manifest_fields(
    session_manifest: Mapping[str, Any] | None,
) -> dict[str, Any]:
    manifest = dict(session_manifest or {})
    return {
        "session_aware_generation": bool(manifest.get("session_aware_generation", False)),
        "num_fake_users": int(manifest.get("num_fake_users", 0) or 0),
        "num_sessions": int(manifest.get("num_sessions", 0) or 0),
        "avg_session_length": float(manifest.get("avg_session_length", 0.0) or 0.0),
        "max_session_length": int(manifest.get("max_session_length", 0) or 0),
        "fake_user_session_counts": dict(manifest.get("fake_user_session_counts", {})),
        "window_counts": dict(manifest.get("window_counts", {})),
    }
