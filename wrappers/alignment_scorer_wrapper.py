"""Minimal scorer/alignment contract for target-anchor compatibility scoring."""

from typing import Any, Mapping, Sequence

from wrappers.scorer_backed_alignment_wrapper import compute_scorer_backed_alignment_scores


def compute_alignment_scores(
    graph_inputs: Mapping[str, Any],
    objective_plan: Mapping[str, Any],
    bridge_candidates: Sequence[Mapping[str, Any]] | None = None,
    timing_allocations: Sequence[Mapping[str, Any]] | None = None,
    config: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Return dependency-free target-anchor alignment scores.

    Supported modes:

    - `heuristic`: combine structural, temporal, preference, and graph proxies
    - `scorer_backed`: run scorer-backed graph-signal estimator

    Future replacement points:

    - replace the first-version scorer-backed estimator with a learned
      victim/surrogate scorer
    - enrich the graph proxy with learned graph features instead of direct edge
      and degree heuristics
    """

    config = dict(config or {})
    _validate_graph_inputs(graph_inputs)
    target_item = _validate_objective_plan(objective_plan)
    mode = _normalize_mode(config)
    if mode == "scorer_backed":
        return compute_scorer_backed_alignment_scores(
            graph_inputs=graph_inputs,
            objective_plan=objective_plan,
            bridge_candidates=bridge_candidates,
            timing_allocations=timing_allocations,
            config=config,
        )

    anchor_rows = _collect_anchor_rows(
        objective_plan=objective_plan,
        bridge_candidates=bridge_candidates,
    )
    anchor_rows = [
        row
        for row in anchor_rows
        if row.get("anchor_id") != target_item
        and row.get("source_anchor", row.get("anchor_id")) != target_item
    ]
    if not anchor_rows:
        raise ValueError("objective_plan or bridge_candidates must provide at least one anchor candidate")

    preferred_items = list(objective_plan.get("preferred_items", []))
    bridge_index = _index_bridge_candidates(bridge_candidates)
    timing_index = _index_timing_rows(timing_allocations, objective_plan.get("budget_plan"))
    graph_stats = _graph_stats(graph_inputs)
    weights = _normalized_weights(config)
    score_source = "heuristic"

    scores: list[dict[str, Any]] = []
    for anchor_row in anchor_rows:
        anchor_item = anchor_row["anchor_id"]
        bridge_row = bridge_index.get(anchor_item)
        timing_row = timing_index.get(anchor_item)

        structural_proxy = _structural_proxy(anchor_row, bridge_row)
        temporal_proxy = _temporal_proxy(anchor_row, timing_row, timing_index)
        preference_proxy = _preference_proxy(anchor_item, anchor_row, preferred_items)
        graph_proxy, graph_details = _graph_proxy(target_item, anchor_item, graph_stats)
        alignment_score = _combine_scores(
            structural_proxy=structural_proxy,
            temporal_proxy=temporal_proxy,
            preference_proxy=preference_proxy,
            graph_proxy=graph_proxy,
            weights=weights,
        )

        scores.append(
            {
                "target_item": target_item,
                "anchor_item": anchor_item,
                "alignment_score": alignment_score,
                "score_source": score_source,
                "score_breakdown": {
                    "mode": mode,
                    "structural_proxy": structural_proxy,
                    "temporal_proxy": temporal_proxy,
                    "preference_proxy": preference_proxy,
                    "graph_proxy": graph_proxy,
                    "weights": dict(weights),
                    "graph_details": graph_details,
                },
            }
        )

    scores.sort(key=lambda row: (-row["alignment_score"], str(row["anchor_item"])))
    return scores


def _validate_graph_inputs(graph_inputs: Mapping[str, Any]) -> None:
    """Validate the minimum graph-input contract consumed by the scorer."""

    required_fields = {"graph_edges", "graph_nodes", "graph_builder_manifest"}
    if not isinstance(graph_inputs, Mapping):
        raise ValueError("graph_inputs must be a mapping")
    missing = sorted(field for field in required_fields if field not in graph_inputs)
    if missing:
        raise ValueError(f"graph_inputs is missing required fields: {', '.join(missing)}")


def _validate_objective_plan(objective_plan: Mapping[str, Any]) -> Any:
    """Validate the minimum objective-plan contract and return the target item."""

    if not isinstance(objective_plan, Mapping):
        raise ValueError("objective_plan must be a mapping")
    if "target_item" not in objective_plan:
        raise ValueError("objective_plan must contain target_item")
    return objective_plan["target_item"]


def _collect_anchor_rows(
    objective_plan: Mapping[str, Any],
    bridge_candidates: Sequence[Mapping[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Collect candidate anchors from objective rows, bridge rows, or preferred items."""

    candidate_rows: list[dict[str, Any]] = []
    seen_anchor_ids: set[Any] = set()
    for row in list(objective_plan.get("anchor_rows", [])) + list(objective_plan.get("anchors", [])):
        normalized = _normalize_anchor_row(row)
        if normalized is None or normalized["anchor_id"] in seen_anchor_ids:
            continue
        candidate_rows.append(normalized)
        seen_anchor_ids.add(normalized["anchor_id"])

    for row in bridge_candidates or []:
        normalized = _normalize_anchor_row(row)
        if normalized is None or normalized["anchor_id"] in seen_anchor_ids:
            continue
        candidate_rows.append(normalized)
        seen_anchor_ids.add(normalized["anchor_id"])

    for item in objective_plan.get("preferred_items", []):
        normalized = _normalize_anchor_row({"anchor_id": item, "source_anchor": item})
        if normalized is None or normalized["anchor_id"] in seen_anchor_ids:
            continue
        candidate_rows.append(normalized)
        seen_anchor_ids.add(normalized["anchor_id"])

    return candidate_rows


def _normalize_anchor_row(row: Mapping[str, Any] | Any) -> dict[str, Any] | None:
    """Normalize one anchor-like object into a stable anchor row."""

    if isinstance(row, Mapping):
        anchor_id = row.get("anchor_id", row.get("node_id", row.get("item_id", row.get("source_anchor"))))
        if anchor_id is None:
            return None
        normalized = dict(row)
        normalized.setdefault("anchor_id", anchor_id)
        normalized.setdefault("source_anchor", anchor_id)
        return normalized
    if row is None:
        return None
    return {"anchor_id": row, "source_anchor": row}


def _index_bridge_candidates(
    bridge_candidates: Sequence[Mapping[str, Any]] | None,
) -> dict[Any, dict[str, Any]]:
    """Index bridge-like rows by their anchor id."""

    indexed: dict[Any, dict[str, Any]] = {}
    for row in bridge_candidates or []:
        normalized = _normalize_anchor_row(row)
        if normalized is None:
            continue
        indexed[normalized["anchor_id"]] = normalized
    return indexed


def _index_timing_rows(
    timing_allocations: Sequence[Mapping[str, Any]] | None,
    budget_plan: Any,
) -> dict[Any, dict[str, Any]]:
    """Index timing-like rows by source anchor or node id."""

    indexed: dict[Any, dict[str, Any]] = {}
    for row in list(timing_allocations or []) + list(budget_plan or []):
        if not isinstance(row, Mapping):
            continue
        keys = (
            row.get("source_anchor"),
            row.get("node_id"),
            row.get("anchor_id"),
            row.get("item_id"),
        )
        for key in keys:
            if key is not None:
                indexed[key] = dict(row)
                break
    return indexed


def _graph_stats(graph_inputs: Mapping[str, Any]) -> dict[str, Any]:
    """Precompute light-weight graph statistics used by the heuristic scorer."""

    pair_weights: dict[tuple[Any, Any], float] = {}
    degree_weights: dict[Any, float] = {}
    max_pair_weight = 0.0
    max_degree_weight = 0.0
    for row in graph_inputs.get("graph_edges", []):
        if not isinstance(row, Mapping):
            continue
        src = row.get("src")
        dst = row.get("dst")
        try:
            weight = float(row.get("weight", 0.0) or 0.0)
        except (TypeError, ValueError):
            weight = 0.0
        if src is None or dst is None:
            continue
        pair_key = _ordered_pair(src, dst)
        pair_weights[pair_key] = pair_weights.get(pair_key, 0.0) + weight
        degree_weights[src] = degree_weights.get(src, 0.0) + weight
        degree_weights[dst] = degree_weights.get(dst, 0.0) + weight
        max_pair_weight = max(max_pair_weight, pair_weights[pair_key])
        max_degree_weight = max(max_degree_weight, degree_weights[src], degree_weights[dst])
    return {
        "pair_weights": pair_weights,
        "degree_weights": degree_weights,
        "max_pair_weight": max_pair_weight,
        "max_degree_weight": max_degree_weight,
        "graph_mode": graph_inputs.get("graph_builder_manifest", {}).get("graph_mode"),
    }


def _structural_proxy(
    anchor_row: Mapping[str, Any],
    bridge_row: Mapping[str, Any] | None,
) -> float:
    """Build a structural proxy from bridge-like score fields."""

    candidates: list[float] = []
    for row in (anchor_row, bridge_row or {}):
        for key in ("planning_score", "structural_score", "bridge_score", "attraction_score"):
            value = _safe_float(row.get(key))
            if value is not None:
                candidates.append(_clamp_01(value))
    if not candidates:
        return 0.0
    return round(sum(candidates) / len(candidates), 6)


def _temporal_proxy(
    anchor_row: Mapping[str, Any],
    timing_row: Mapping[str, Any] | None,
    timing_index: Mapping[Any, Mapping[str, Any]],
) -> float:
    """Build a temporal proxy from timing scores and budget allocations."""

    anchor_key = anchor_row.get("source_anchor", anchor_row.get("anchor_id"))
    row = timing_row or timing_index.get(anchor_key)
    if not row:
        return 0.0

    temporal_score = _safe_float(row.get("temporal_score"))
    planning_score = _safe_float(row.get("planning_score"))
    allocated_budget = max(0.0, _safe_float(row.get("allocated_budget")) or 0.0)
    max_budget = max(
        1.0,
        max(
            max(0.0, _safe_float(candidate.get("allocated_budget")) or 0.0)
            for candidate in timing_index.values()
        )
        if timing_index
        else 1.0,
    )

    components: list[float] = []
    if temporal_score is not None:
        components.append(_clamp_01(temporal_score))
    if planning_score is not None:
        components.append(_clamp_01(planning_score))
    components.append(_clamp_01(allocated_budget / max_budget))
    return round(sum(components) / len(components), 6)


def _preference_proxy(
    anchor_item: Any,
    anchor_row: Mapping[str, Any],
    preferred_items: Sequence[Any],
) -> float:
    """Build a preference proxy from the ranked preferred-item list."""

    preferred_list = list(preferred_items or [])
    if not preferred_list:
        return 0.5

    candidates = [anchor_item, anchor_row.get("source_anchor")]
    for candidate in candidates:
        if candidate not in preferred_list:
            continue
        rank = preferred_list.index(candidate)
        return round(1.0 - (rank / max(1, len(preferred_list))), 6)
    return 0.0


def _graph_proxy(
    target_item: Any,
    anchor_item: Any,
    graph_stats: Mapping[str, Any],
) -> tuple[float, dict[str, Any]]:
    """Build a graph-side proxy from direct edge weight and anchor degree."""

    pair_weights = graph_stats.get("pair_weights", {})
    degree_weights = graph_stats.get("degree_weights", {})
    direct_weight = float(pair_weights.get(_ordered_pair(target_item, anchor_item), 0.0) or 0.0)
    anchor_degree = float(degree_weights.get(anchor_item, 0.0) or 0.0)
    max_pair_weight = max(1.0, float(graph_stats.get("max_pair_weight", 0.0) or 0.0))
    max_degree_weight = max(1.0, float(graph_stats.get("max_degree_weight", 0.0) or 0.0))
    direct_proxy = _clamp_01(direct_weight / max_pair_weight)
    degree_proxy = _clamp_01(anchor_degree / max_degree_weight)
    graph_proxy = round((0.7 * direct_proxy) + (0.3 * degree_proxy), 6)
    return graph_proxy, {
        "direct_pair_weight": direct_weight,
        "anchor_degree_weight": anchor_degree,
        "graph_mode": graph_stats.get("graph_mode"),
    }


def _combine_scores(
    structural_proxy: float,
    temporal_proxy: float,
    preference_proxy: float,
    graph_proxy: float,
    weights: Mapping[str, float],
) -> float:
    """Combine normalized proxies into one alignment score."""

    score = (
        weights["structural"] * structural_proxy
        + weights["temporal"] * temporal_proxy
        + weights["preference"] * preference_proxy
        + weights["graph"] * graph_proxy
    )
    return round(score, 6)


def _normalized_weights(config: Mapping[str, Any]) -> dict[str, float]:
    """Build normalized heuristic weights with safe defaults."""

    raw_weights = {
        "structural": max(0.0, _safe_float(config.get("structural_weight")) or 0.35),
        "temporal": max(0.0, _safe_float(config.get("temporal_weight")) or 0.25),
        "preference": max(0.0, _safe_float(config.get("preference_weight")) or 0.25),
        "graph": max(0.0, _safe_float(config.get("graph_weight")) or 0.15),
    }
    total = sum(raw_weights.values()) or 1.0
    return {key: round(value / total, 6) for key, value in raw_weights.items()}


def _normalize_mode(config: Mapping[str, Any]) -> str:
    """Normalize the scorer mode into the two supported values."""

    raw_mode = str(config.get("mode", config.get("alignment_mode", "heuristic"))).strip().lower()
    if raw_mode not in {"heuristic", "scorer_backed"}:
        raise ValueError("mode must be either 'heuristic' or 'scorer_backed'")
    return raw_mode


def _ordered_pair(left: Any, right: Any) -> tuple[Any, Any]:
    """Return a stable undirected pair ordering."""

    if str(left) <= str(right):
        return left, right
    return right, left


def _safe_float(value: Any) -> float | None:
    """Convert light-weight numeric inputs into float values."""

    try:
        if value is None or isinstance(value, bool):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _clamp_01(value: float) -> float:
    """Clamp a numeric score into the stable [0, 1] range."""

    return max(0.0, min(1.0, float(value)))
