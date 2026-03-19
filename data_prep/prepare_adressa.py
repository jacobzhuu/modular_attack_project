"""Minimal Adressa ingestion for the heuristic attack pipeline.

This module performs the smallest raw-data adaptation needed to feed
`pipelines.minimal_attack_pipeline` with real Adressa timestamps and lightweight
session metadata. It does not reproduce any official Adressa training setup.

Current scope:

- read raw JSON lines from `raw/one_week/*`
- keep true organic event timestamps
- derive lightweight session ids from explicit session flags and time gaps
- map the result into the project's interaction schema
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping


def prepare_adressa_interactions(
    data_dir: str | Path,
    split: str = "raw",
    raw_subset: str = "one_week",
    max_raw_files: int | None = None,
    max_events: int | None = None,
    max_interactions: int | None = None,
    session_gap_seconds: int = 1800,
    require_article_id: bool = True,
    include_metadata: bool = True,
) -> list[dict[str, Any]]:
    """Return Adressa interactions mapped into the unified interaction schema.

    Current behavior:

    - only consumes raw Adressa JSON lines with real `time` values
    - uses article-like events with stable `id` / `canonicalUrl` / `url`
    - keeps organic timestamps as-is instead of applying placeholder heuristics
    - derives `session_id` from explicit `sessionStart` / `sessionStop` flags
      plus a configurable inactivity gap

    This is a minimal real-data adapter for the current heuristic pipeline,
    not a full Adressa replay or evaluation implementation.
    """

    raw_dir = _resolve_raw_dir(data_dir=data_dir, split=split, raw_subset=raw_subset)
    raw_files = sorted(path for path in raw_dir.iterdir() if path.is_file())
    if max_raw_files is not None:
        raw_files = raw_files[:max(0, int(max_raw_files))]

    interactions: list[dict[str, Any]] = []
    session_state: dict[str, dict[str, Any]] = {}
    parsed_events = 0

    for raw_file in raw_files:
        with raw_file.open("r", encoding="utf-8", errors="ignore") as handle:
            for line in handle:
                if max_events is not None and parsed_events >= max_events:
                    interactions.sort(key=lambda row: (row["timestamp"], str(row["user_id"]), str(row["item_id"])))
                    return interactions[:max_interactions] if max_interactions is not None else interactions

                raw_event = _parse_raw_event(line)
                if raw_event is None:
                    continue
                parsed_events += 1

                interaction = _raw_event_to_interaction(
                    raw_event=raw_event,
                    session_state=session_state,
                    session_gap_seconds=session_gap_seconds,
                    require_article_id=require_article_id,
                    include_metadata=include_metadata,
                )
                if interaction is None:
                    continue

                interactions.append(interaction)
                if max_interactions is not None and len(interactions) >= max_interactions:
                    interactions.sort(key=lambda row: (row["timestamp"], str(row["user_id"]), str(row["item_id"])))
                    return interactions[:max_interactions]

    interactions.sort(key=lambda row: (row["timestamp"], str(row["user_id"]), str(row["item_id"])))
    return interactions


def prepare_adressa_dataset(
    data_dir: str | Path,
    split: str = "raw",
    raw_subset: str = "one_week",
    max_raw_files: int | None = None,
    max_events: int | None = None,
    max_interactions: int | None = None,
    session_gap_seconds: int = 1800,
    require_article_id: bool = True,
    include_metadata: bool = True,
) -> dict[str, Any]:
    """Return Adressa interactions plus a lightweight manifest."""

    interactions = prepare_adressa_interactions(
        data_dir=data_dir,
        split=split,
        raw_subset=raw_subset,
        max_raw_files=max_raw_files,
        max_events=max_events,
        max_interactions=max_interactions,
        session_gap_seconds=session_gap_seconds,
        require_article_id=require_article_id,
        include_metadata=include_metadata,
    )
    return {
        "interactions": interactions,
        "manifest": summarize_adressa_interactions(
            interactions=interactions,
            split=split,
            raw_subset=raw_subset,
            session_gap_seconds=session_gap_seconds,
        ),
    }


def summarize_adressa_interactions(
    interactions: list[Mapping[str, Any]],
    split: str = "raw",
    raw_subset: str = "one_week",
    session_gap_seconds: int = 1800,
) -> dict[str, Any]:
    """Build a small Adressa interaction manifest."""

    timestamps = [int(row["timestamp"]) for row in interactions if row.get("timestamp") is not None]
    session_ids = []
    item_ids = []
    user_ids = []
    for row in interactions:
        user_ids.append(row.get("user_id"))
        item_ids.append(row.get("item_id"))
        session_id = row.get("session_id")
        if session_id is not None and session_id not in session_ids:
            session_ids.append(session_id)

    return {
        "split": split,
        "raw_subset": raw_subset,
        "num_records": len(interactions),
        "num_sessions": len(session_ids),
        "unique_users": _stable_unique(user_ids),
        "unique_items": _stable_unique(item_ids),
        "time_range": {
            "start": min(timestamps) if timestamps else None,
            "end": max(timestamps) if timestamps else None,
        },
        "session_gap_seconds": int(session_gap_seconds),
        "timestamp_source": "raw_event_time",
    }


def _resolve_raw_dir(data_dir: str | Path, split: str, raw_subset: str) -> Path:
    """Resolve the raw Adressa directory used by the first-stage adapter."""

    root = Path(data_dir)
    split_name = str(split or "raw").strip().lower()
    if split_name != "raw":
        raise ValueError("prepare_adressa_interactions currently supports only split='raw'")
    raw_dir = root / "raw" / raw_subset
    if not raw_dir.exists():
        raise FileNotFoundError(f"Adressa raw directory not found: {raw_dir}")
    return raw_dir


def _parse_raw_event(line: str) -> dict[str, Any] | None:
    """Parse one raw Adressa JSON line into a mapping."""

    text = line.strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict):
        return None
    return parsed


def _raw_event_to_interaction(
    raw_event: Mapping[str, Any],
    session_state: dict[str, dict[str, Any]],
    session_gap_seconds: int,
    require_article_id: bool,
    include_metadata: bool,
) -> dict[str, Any] | None:
    """Convert one raw Adressa event into the unified interaction schema."""

    user_id = raw_event.get("userId")
    timestamp = raw_event.get("time")
    item_id = _extract_item_id(raw_event, require_article_id=require_article_id)
    if user_id is None or timestamp is None or item_id is None:
        return None

    timestamp_value = _safe_int(timestamp)
    if timestamp_value is None:
        return None

    session_id = _assign_session_id(
        user_id=str(user_id),
        timestamp=timestamp_value,
        session_state=session_state,
        session_gap_seconds=session_gap_seconds,
        session_start=_as_bool(raw_event.get("sessionStart")),
        session_stop=_as_bool(raw_event.get("sessionStop")),
    )
    row = {
        "user_id": str(user_id),
        "item_id": str(item_id),
        "raw_item_id": str(item_id),
        "timestamp": timestamp_value,
        "source": "organic",
        "role": "organic",
        "source_anchor": None,
        "session_id": session_id,
    }
    if include_metadata:
        row.update(_event_metadata(raw_event))
    return row


def _extract_item_id(raw_event: Mapping[str, Any], require_article_id: bool) -> str | None:
    """Resolve a stable item id from one raw Adressa event."""

    for key in ("id", "canonicalUrl"):
        value = raw_event.get(key)
        if value:
            return str(value)
    url = raw_event.get("url")
    if not url or require_article_id:
        return None
    return str(url)


def _assign_session_id(
    user_id: str,
    timestamp: int,
    session_state: dict[str, dict[str, Any]],
    session_gap_seconds: int,
    session_start: bool,
    session_stop: bool,
) -> str:
    """Derive a lightweight session id from flags plus inactivity gaps."""

    state = session_state.get(user_id)
    start_new = False
    if state is None:
        start_new = True
        session_index = 0
    else:
        gap = timestamp - int(state["last_timestamp"])
        start_new = session_start or gap > max(1, int(session_gap_seconds)) or bool(state["last_session_stop"])
        session_index = int(state["session_index"]) + 1 if start_new else int(state["session_index"])

    session_state[user_id] = {
        "last_timestamp": timestamp,
        "session_index": session_index,
        "last_session_stop": session_stop,
    }
    return f"{user_id}:{session_index}"


def _event_metadata(raw_event: Mapping[str, Any]) -> dict[str, Any]:
    """Extract lightweight article/session metadata without changing schema."""

    metadata: dict[str, Any] = {
        "event_id": raw_event.get("eventId"),
        "session_start": _as_bool(raw_event.get("sessionStart")),
        "session_stop": _as_bool(raw_event.get("sessionStop")),
    }
    if raw_event.get("canonicalUrl"):
        metadata["canonical_url"] = raw_event.get("canonicalUrl")
    elif raw_event.get("url"):
        metadata["canonical_url"] = raw_event.get("url")
    if raw_event.get("title"):
        metadata["title"] = raw_event.get("title")
    if raw_event.get("category1"):
        category_text = str(raw_event.get("category1"))
        parts = [part for part in category_text.split("|") if part]
        if parts:
            metadata["news_category"] = parts[0]
        if len(parts) > 1:
            metadata["news_subcategory"] = parts[1]
        metadata["news_taxonomy"] = category_text
    return metadata


def _safe_int(value: Any) -> int | None:
    """Parse a small integer-like value with graceful fallback."""

    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_bool(value: Any) -> bool:
    """Normalize bool-like values from raw Adressa JSON."""

    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _stable_unique(values: list[Any]) -> list[Any]:
    """Return unique values in first-seen order without extra dependencies."""

    unique_values: list[Any] = []
    for value in values:
        if value not in unique_values:
            unique_values.append(value)
    return unique_values
