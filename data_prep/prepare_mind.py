"""Minimal MIND-small ingestion for the heuristic attack pipeline.

This module only performs the smallest data adaptation needed to feed
`pipelines.minimal_attack_pipeline`. It does not guarantee compatibility with
the full official MIND training flow or reproduce the original MIND setup.

Current scope:

- read raw `behaviors.tsv` and `news.tsv`
- map them into the project's interaction schema
- keep the output dependency-free as `list[dict]`
"""

from datetime import datetime
from pathlib import Path
from typing import Any, Mapping


def prepare_mind_interactions(
    data_dir: str | Path,
    split: str = "train",
    max_behavior_rows: int | None = None,
    max_news_rows: int | None = None,
    max_interactions: int | None = None,
    include_history: bool = True,
    include_positive_impressions: bool = True,
    history_time_mode: str = "fixed_backward_step",
    history_step_seconds: int = 60,
    positive_impression_step_seconds: int = 1,
) -> list[dict[str, Any]]:
    """Return MIND interactions mapped into the unified interaction schema.

    Organic MIND rows are normalized as:

    - `source = "organic"`
    - `role = "organic"`
    - `source_anchor = None`

    History clicks are assigned approximate timestamps according to
    `history_time_mode`. The current implementation supports:

    - `all_at_behavior_time`
    - `fixed_backward_step`

    Positive impression clicks are assigned timestamps at or just after the
    behavior time. This is only a small ordering heuristic for the current
    pipeline, not an official MIND replay rule or true time-ordered replay.
    """

    split_dir = _resolve_split_dir(data_dir, split)
    news_index = load_mind_news_index(split_dir=split_dir, max_news_rows=max_news_rows)
    behavior_path = split_dir / "behaviors.tsv"
    interactions: list[dict[str, Any]] = []

    with behavior_path.open("r", encoding="utf-8", errors="ignore") as handle:
        for row_index, line in enumerate(handle):
            if max_behavior_rows is not None and row_index >= max_behavior_rows:
                break
            behavior = _parse_behavior_line(line)
            if behavior is None:
                continue
            for row in _behavior_to_interactions(
                behavior=behavior,
                news_index=news_index,
                include_history=include_history,
                include_positive_impressions=include_positive_impressions,
                history_time_mode=history_time_mode,
                history_step_seconds=history_step_seconds,
                positive_impression_step_seconds=positive_impression_step_seconds,
            ):
                interactions.append(row)
                if max_interactions is not None and len(interactions) >= max_interactions:
                    interactions.sort(key=lambda item: (item["timestamp"], str(item["user_id"]), str(item["item_id"])))
                    return interactions[:max_interactions]

    interactions.sort(key=lambda row: (row["timestamp"], str(row["user_id"]), str(row["item_id"])))
    return interactions


def load_mind_news_index(
    split_dir: str | Path,
    max_news_rows: int | None = None,
) -> dict[str, dict[str, Any]]:
    """Load a light-weight MIND news index keyed by `news_id`."""

    news_path = Path(split_dir) / "news.tsv"
    news_index: dict[str, dict[str, Any]] = {}
    with news_path.open("r", encoding="utf-8", errors="ignore") as handle:
        for row_index, line in enumerate(handle):
            if max_news_rows is not None and row_index >= max_news_rows:
                break
            parsed = _parse_news_line(line)
            if parsed is not None:
                news_index[parsed["item_id"]] = parsed
    return news_index


def _resolve_split_dir(data_dir: str | Path, split: str) -> Path:
    """Resolve a MIND split directory and validate the required raw files."""

    root = Path(data_dir)
    split_dir = root / split
    if not split_dir.exists():
        raise FileNotFoundError(f"MIND split directory not found: {split_dir}")
    required = [split_dir / "behaviors.tsv", split_dir / "news.tsv"]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise FileNotFoundError(f"MIND raw files not found: {', '.join(missing)}")
    return split_dir


def _parse_behavior_line(line: str) -> dict[str, Any] | None:
    """Parse one raw MIND behavior line into a small normalized mapping."""

    parts = line.rstrip("\n").split("\t")
    if len(parts) < 5:
        return None
    impression_id, user_id, time_text, history_text, impressions_text = parts[:5]
    history_items = [item for item in history_text.split() if item]
    positive_impressions = [
        item_id
        for item_id, label in _parse_impressions(impressions_text)
        if label == "1"
    ]
    return {
        "impression_id": impression_id,
        "user_id": user_id,
        "timestamp": _parse_mind_timestamp(time_text),
        "history_items": history_items,
        "positive_impressions": positive_impressions,
    }


def _parse_news_line(line: str) -> dict[str, Any] | None:
    """Parse one raw MIND news line into a light-weight metadata record."""

    parts = line.rstrip("\n").split("\t")
    if len(parts) < 4:
        return None
    item_id, category, subcategory, title = parts[:4]
    return {
        "item_id": item_id,
        "category": category,
        "subcategory": subcategory,
        "title": title,
    }


def _parse_mind_timestamp(raw_value: str) -> int:
    """Parse the MIND behavior timestamp into a sortable integer."""

    parsed = datetime.strptime(raw_value.strip(), "%m/%d/%Y %I:%M:%S %p")
    return int(parsed.timestamp())


def _parse_impressions(impressions_text: str) -> list[tuple[str, str]]:
    """Parse the raw impression string into `(item_id, click_label)` pairs."""

    parsed: list[tuple[str, str]] = []
    for token in impressions_text.split():
        if "-" not in token:
            parsed.append((token, "0"))
            continue
        item_id, label = token.rsplit("-", 1)
        parsed.append((item_id, label))
    return parsed


def _behavior_to_interactions(
    behavior: Mapping[str, Any],
    news_index: Mapping[str, Mapping[str, Any]],
    include_history: bool,
    include_positive_impressions: bool,
    history_time_mode: str,
    history_step_seconds: int,
    positive_impression_step_seconds: int,
) -> list[dict[str, Any]]:
    """Convert one parsed behavior row into interaction-format records."""

    interactions: list[dict[str, Any]] = []
    base_timestamp = int(behavior["timestamp"])

    if include_history:
        history_items = list(behavior.get("history_items", []))
        history_timestamps = _history_timestamps(
            base_timestamp=base_timestamp,
            history_length=len(history_items),
            history_time_mode=history_time_mode,
            history_step_seconds=history_step_seconds,
        )
        for item_id, timestamp in zip(history_items, history_timestamps):
            interactions.append(
                _build_interaction_row(
                    user_id=behavior["user_id"],
                    item_id=item_id,
                    timestamp=timestamp,
                    news_index=news_index,
                )
            )

    if include_positive_impressions:
        positive_items = list(behavior.get("positive_impressions", []))
        for offset, item_id in enumerate(positive_items, start=1):
            interactions.append(
                _build_interaction_row(
                    user_id=behavior["user_id"],
                    item_id=item_id,
                    timestamp=base_timestamp + (offset * max(1, int(positive_impression_step_seconds))),
                    news_index=news_index,
                )
            )

    return interactions


def _history_timestamps(
    base_timestamp: int,
    history_length: int,
    history_time_mode: str,
    history_step_seconds: int,
) -> list[int]:
    """Approximate per-history timestamps from one MIND behavior row."""

    if history_length <= 0:
        return []

    mode = str(history_time_mode or "fixed_backward_step").strip().lower()
    if mode == "all_at_behavior_time":
        return [base_timestamp for _ in range(history_length)]

    if mode != "fixed_backward_step":
        raise ValueError(
            "unsupported history_time_mode: "
            f"{history_time_mode}. Expected 'all_at_behavior_time' or 'fixed_backward_step'."
        )

    step = max(1, int(history_step_seconds))
    return [
        base_timestamp - (step * (history_length - offset))
        for offset in range(history_length)
    ]


def _build_interaction_row(
    user_id: Any,
    item_id: Any,
    timestamp: int,
    news_index: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Build one interaction-schema row from a MIND user/item event."""

    news_meta = dict(news_index.get(str(item_id), {}))
    row = {
        "user_id": str(user_id),
        "item_id": str(item_id),
        "timestamp": int(timestamp),
        "source": "organic",
        "role": "organic",
        "source_anchor": None,
    }
    if news_meta:
        row["news_category"] = news_meta.get("category")
        row["news_subcategory"] = news_meta.get("subcategory")
    return row
