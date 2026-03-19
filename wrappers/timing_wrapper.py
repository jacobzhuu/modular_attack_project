"""Minimal timing and budget-allocation wrapper for HIA-derived helpers."""

from typing import Any, Mapping, Sequence

from adapters.hia import temporal_importance


def run_timing_budget_allocation(
    event_data: Sequence[Mapping[str, Any]],
    candidate_nodes: Sequence[Mapping[str, Any]] | None,
    total_budget: Any,
    config: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Return a unified timing and budget table for candidate bridge nodes.

    The wrapper first tries currently available logic in
    `adapters.hia.temporal_importance`. If the adapter does not expose a usable
    scoring function yet, the wrapper falls back to a small heuristic:

    - `temporal_score`: weighted combination of normalized event count and
      normalized recency for each candidate node.
    - `allocated_budget`: integer proportional allocation from `total_budget`.
    - `window_id`: latest event window id when available, otherwise
      `config["default_window_id"]` or `0`.
    - `event_time`: latest event timestamp when available. This extra field is
      used as a better default for downstream injected payload timing.

    The returned table is a dependency-free `list[dict]`.
    """

    config = dict(config or {})
    candidate_rows = list(candidate_nodes or [])
    node_ids = _candidate_node_ids(candidate_rows, event_data)
    event_stats = _event_stats(event_data)
    adapter_scores = _adapter_temporal_scores(event_data)
    budget_value = _extract_total_budget(total_budget)

    count_weight = float(config.get("count_weight", 0.7))
    recency_weight = float(config.get("recency_weight", 0.3))
    weight_sum = count_weight + recency_weight or 1.0
    default_window_id = config.get("default_window_id", 0)

    max_count = max((stats["count"] for stats in event_stats.values()), default=0)
    latest_timestamp = max((stats["latest_timestamp"] for stats in event_stats.values()), default=0.0)
    earliest_timestamp = min((stats["latest_timestamp"] for stats in event_stats.values()), default=0.0)

    rows: list[dict[str, Any]] = []
    for node_id in node_ids:
        stats = event_stats.get(
            node_id,
            {"count": 0, "latest_timestamp": earliest_timestamp, "window_id": default_window_id},
        )
        count_score = (stats["count"] / max_count) if max_count else 0.0
        if latest_timestamp == earliest_timestamp:
            recency_score = 1.0 if stats["count"] else 0.0
        else:
            recency_score = (stats["latest_timestamp"] - earliest_timestamp) / (
                latest_timestamp - earliest_timestamp
            )
        placeholder_score = (count_weight * count_score + recency_weight * recency_score) / weight_sum
        temporal_score = adapter_scores.get(node_id, placeholder_score)
        rows.append(
            {
                "node_id": node_id,
                "temporal_score": round(temporal_score, 6),
                "allocated_budget": 0,
                "window_id": stats.get("window_id", default_window_id),
                "event_time": int(stats.get("latest_timestamp", earliest_timestamp) or 0),
            }
        )

    allocations = _allocate_integer_budget([row["temporal_score"] for row in rows], budget_value)
    for row, allocation in zip(rows, allocations):
        row["allocated_budget"] = allocation
    return rows


def _adapter_temporal_scores(event_data: Sequence[Mapping[str, Any]]) -> dict[Any, float]:
    """Try to obtain temporal scores from the current HIA adapter surface."""

    compute = getattr(temporal_importance, "compute_temporal_importance", None)
    if callable(compute):
        parsed = _extract_score_map(_call_with_fallbacks(compute, (event_data,), tuple()))
        if parsed:
            return parsed

    tracker_cls = getattr(temporal_importance, "TemporalNodeTracker", None)
    if tracker_cls is None:
        return {}
    try:
        tracker = tracker_cls()
    except Exception:
        return {}

    update = getattr(tracker, "update", None)
    if callable(update):
        for event in event_data:
            try:
                update(event)
            except TypeError:
                break
            except Exception:
                return {}

    compute = getattr(tracker, "compute_temporal_importance", None)
    if callable(compute):
        return _extract_score_map(_call_with_fallbacks(compute, tuple(), (event_data,)))
    return {}


def _call_with_fallbacks(func: Any, *arg_sets: tuple[Any, ...]) -> Any:
    """Call a helper against a short list of argument patterns."""

    for args in arg_sets:
        try:
            return func(*args)
        except TypeError:
            continue
        except Exception:
            return None
    return None


def _candidate_node_ids(
    candidate_nodes: Sequence[Mapping[str, Any]],
    event_data: Sequence[Mapping[str, Any]],
) -> list[Any]:
    """Collect candidate node ids, or fall back to nodes seen in the events."""

    node_ids: list[Any] = []
    seen: set[Any] = set()
    for record in candidate_nodes:
        node_id = record.get("node_id", record.get("id"))
        if node_id is not None and node_id not in seen:
            seen.add(node_id)
            node_ids.append(node_id)
    if node_ids:
        return node_ids

    for event in event_data:
        for node_id in _event_node_ids(event):
            if node_id not in seen:
                seen.add(node_id)
                node_ids.append(node_id)
    return node_ids


def _event_stats(event_data: Sequence[Mapping[str, Any]]) -> dict[Any, dict[str, Any]]:
    """Collect count, latest timestamp, and latest window id for each node."""

    stats: dict[Any, dict[str, Any]] = {}
    for index, event in enumerate(event_data):
        timestamp = _event_timestamp(event, index)
        window_id = event.get("window_id")
        for node_id in _event_node_ids(event):
            node_stats = stats.setdefault(
                node_id,
                {"count": 0, "latest_timestamp": timestamp, "window_id": window_id},
            )
            node_stats["count"] += 1
            if timestamp >= node_stats["latest_timestamp"]:
                node_stats["latest_timestamp"] = timestamp
                if window_id is not None:
                    node_stats["window_id"] = window_id
    return stats


def _event_node_ids(event: Mapping[str, Any]) -> list[Any]:
    """Extract node ids from a toy event record."""

    if event.get("node_id") is not None:
        return [event["node_id"]]

    source = event.get("src", event.get("source"))
    target = event.get("dst", event.get("target"))
    node_ids: list[Any] = []
    if source is not None:
        node_ids.append(source)
    if target is not None:
        node_ids.append(target)
    return node_ids


def _event_timestamp(event: Mapping[str, Any], default_value: int) -> float:
    """Read a timestamp-like field or fall back to the event order."""

    raw_value = event.get("timestamp", event.get("ts", event.get("time", default_value)))
    try:
        return float(raw_value)
    except (TypeError, ValueError):
        return float(default_value)


def _extract_total_budget(total_budget: Any) -> int:
    """Normalize a budget input into a non-negative integer."""

    if isinstance(total_budget, Mapping):
        for key in ("total_budget", "budget", "num_injections", "num_records"):
            if key in total_budget:
                total_budget = total_budget[key]
                break
    try:
        return max(0, int(total_budget))
    except (TypeError, ValueError):
        return 0


def _extract_score_map(raw_scores: Any) -> dict[Any, float]:
    """Parse score-like outputs from the temporal adapter into a simple mapping."""

    score_map: dict[Any, float] = {}
    if isinstance(raw_scores, Mapping):
        for key, value in raw_scores.items():
            if isinstance(value, Mapping):
                node_id = value.get("node_id", value.get("id", key))
                score = value.get("temporal_score", value.get("score"))
            else:
                node_id = key
                score = value
            numeric_score = _safe_float(score)
            if node_id is not None and numeric_score is not None:
                score_map[node_id] = numeric_score
    elif isinstance(raw_scores, Sequence) and not isinstance(raw_scores, (str, bytes)):
        for item in raw_scores:
            if isinstance(item, Mapping):
                node_id = item.get("node_id", item.get("id"))
                score = item.get("temporal_score", item.get("score"))
            elif isinstance(item, Sequence) and not isinstance(item, (str, bytes)) and len(item) >= 2:
                node_id = item[0]
                score = item[1]
            else:
                continue
            numeric_score = _safe_float(score)
            if node_id is not None and numeric_score is not None:
                score_map[node_id] = numeric_score
    return score_map


def _allocate_integer_budget(scores: Sequence[float], total_budget: int) -> list[int]:
    """Allocate an integer budget proportionally with largest-remainder rounding."""

    if not scores:
        return []
    if total_budget <= 0:
        return [0 for _ in scores]

    positive_scores = [max(0.0, float(score)) for score in scores]
    score_sum = sum(positive_scores)
    if score_sum == 0:
        base = total_budget // len(scores)
        remainder = total_budget - base * len(scores)
        return [base + (1 if index < remainder else 0) for index in range(len(scores))]

    exact_allocations = [(score / score_sum) * total_budget for score in positive_scores]
    floor_allocations = [int(value) for value in exact_allocations]
    remainder = total_budget - sum(floor_allocations)
    order = sorted(
        range(len(exact_allocations)),
        key=lambda index: exact_allocations[index] - floor_allocations[index],
        reverse=True,
    )
    for index in order[:remainder]:
        floor_allocations[index] += 1
    return floor_allocations


def _safe_float(value: Any) -> float | None:
    """Convert a score-like value to float when possible."""

    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
