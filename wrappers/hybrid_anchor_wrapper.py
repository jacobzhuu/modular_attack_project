"""Hybrid anchor builder combining Classic co-visit anchors with bridge anchors.

Phase B infrastructure — backward-compatible, not activated by default.

The ``hybrid_classic`` bridge mode fills the first ``hybrid_classic_anchor_count``
anchor slots with items most co-visited with the target in organic sessions (the
same items a Classic injection would choose).  Remaining slots are filled with
bridge-structure candidates.  The merge ensures no item appears twice and the
target item is always excluded.

This wrapper is dependency-free: no pandas, no torch, no numpy.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Mapping, Sequence


def build_hybrid_anchor_candidates(
    base_rows: Sequence[Mapping[str, Any]],
    target_item: Any,
    bridge_candidates: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Merge Classic co-visit anchors with bridge anchors.

    Classic anchors are the items most co-visited with *target_item* in organic
    user sessions.  Bridge anchors are the structurally-ranked candidates already
    computed by the bridge wrapper.

    Parameters
    ----------
    base_rows:
        Raw interaction records in the unified schema
        (``user_id``, ``item_id``, ``timestamp`` required).
    target_item:
        The attacked item; always excluded from the anchor set.
    bridge_candidates:
        Pre-ranked bridge candidates in the standard schema
        (``node_id``, ``structural_score``, etc.).
    config:
        Optional config dict.  Recognised keys:

        - ``hybrid_classic_anchor_count`` (int, default 1): number of Classic
          co-visit slots.
        - ``hybrid_classic_neighbor_pool`` (int, default 50): top-N co-visit
          candidates considered before slicing to the count.
        - ``bucket_size`` / ``time_bucket_size`` (int, default 3600): session
          time-bucket width in seconds.  Sessions are ``(user_id, bucket_id)``
          pairs.

    Returns
    -------
    list[dict]
        Unified candidate list in bridge-candidate schema with an added
        ``anchor_source_family`` field: ``"classic"`` for Classic slots,
        ``"bridge"`` for bridge slots.  Total length ≤
        ``hybrid_classic_anchor_count + len(bridge_candidates)``.
    """
    cfg = dict(config or {})
    classic_count = max(0, int(cfg.get("hybrid_classic_anchor_count", 1)))
    neighbor_pool = max(classic_count, int(cfg.get("hybrid_classic_neighbor_pool", 50)))

    classic_anchors = _classic_covisit_anchors(
        base_rows=base_rows,
        target_item=target_item,
        config=cfg,
        n=classic_count,
        neighbor_pool=neighbor_pool,
    )
    classic_ids = {row["node_id"] for row in classic_anchors}

    bridge_anchors = [
        {**dict(row), "anchor_source_family": "bridge"}
        for row in bridge_candidates
        if row.get("node_id") not in classic_ids
        and row.get("node_id") != target_item
    ]

    return classic_anchors + bridge_anchors


def _classic_covisit_anchors(
    base_rows: Sequence[Mapping[str, Any]],
    target_item: Any,
    config: Mapping[str, Any],
    n: int,
    neighbor_pool: int,
) -> list[dict[str, Any]]:
    """Return top-n items most co-visited with target_item, in bridge-candidate schema."""
    if n <= 0:
        return []

    bucket_size = int(
        config.get("bucket_size", config.get("time_bucket_size", 3600)) or 3600
    )

    sessions: dict[tuple[Any, int], set[Any]] = defaultdict(set)
    for row in base_rows:
        user_id = row.get("user_id")
        item_id = row.get("item_id")
        if user_id is None or item_id is None:
            continue
        try:
            bucket = int(float(row["timestamp"])) // bucket_size
        except (TypeError, ValueError, KeyError):
            bucket = 0
        sessions[(user_id, bucket)].add(item_id)

    covisit: Counter[Any] = Counter()
    for items in sessions.values():
        if target_item not in items:
            continue
        for item in items:
            if item != target_item:
                covisit[item] += 1

    top_candidates = covisit.most_common(neighbor_pool)
    if not top_candidates:
        return []

    max_count = top_candidates[0][1] or 1
    return [
        {
            "node_id": item_id,
            "community_id": None,
            "bridge_score": 0.0,
            "attraction_score": round(float(count) / float(max_count), 6),
            "structural_score": round(float(count) / float(max_count), 6),
            "anchor_source_family": "classic",
        }
        for item_id, count in top_candidates[:n]
    ]
