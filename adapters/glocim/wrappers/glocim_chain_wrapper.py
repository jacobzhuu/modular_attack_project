"""Long-chain neighbor selection wrapper for GLoCIM."""

from __future__ import annotations

from typing import Any, Mapping

from adapters.glocim.wrappers._glocim_utils import dot, flatten_vector, normalize_positive_ids


def build_glocim_chain_bundle(
    click_history_ids: list[int] | tuple[int, ...],
    trimmed_neighbors_dict: Mapping[Any, Any],
    long_chain_len: int = 6,
    selection_mode: str = "first",
    neighbor_score_lookup: Mapping[tuple[int, int], float] | None = None,
    news_outputs_lookup: Mapping[Any, Any] | None = None,
    current_vector_lookup: Mapping[int, list[float]] | None = None,
) -> dict[str, Any]:
    """Construct per-click long chains using a small subset of GLoCIM logic."""

    history_ids = normalize_positive_ids(click_history_ids)
    if not history_ids:
        raise ValueError("click_history_ids must contain at least one positive integer id")

    normalized_trimmed = _normalize_trimmed_neighbors(trimmed_neighbors_dict)
    normalized_outputs = _normalize_news_outputs(news_outputs_lookup or {})
    chain_limit = max(1, int(long_chain_len))
    requested_mode = str(selection_mode or "first").strip().lower()

    chains: list[dict[str, Any]] = []
    for seed_id in history_ids:
        chain_ids = [seed_id]
        selection_trace: list[dict[str, Any]] = []
        current_id = seed_id
        current_vector = _normalize_seed_vector((current_vector_lookup or {}).get(seed_id))

        for step in range(1, chain_limit):
            slots = _collect_slots(current_id, normalized_trimmed, normalized_outputs)
            valid_slots = [slot for slot in slots if slot["neighbor_id"] > 0]
            if not valid_slots:
                break

            selected = _select_slot(
                slots=valid_slots,
                current_id=current_id,
                current_vector=current_vector,
                requested_mode=requested_mode,
                neighbor_score_lookup=neighbor_score_lookup or {},
            )

            chain_ids.append(selected["neighbor_id"])
            selection_trace.append(
                {
                    "step": step,
                    "from_id": current_id,
                    "selected_id": selected["neighbor_id"],
                    "selection_mode": selected["selection_mode"],
                    "score": selected["score"],
                    "slot_index": selected["slot_index"],
                }
            )

            current_id = selected["neighbor_id"]
            current_vector = selected["vector"] or _normalize_seed_vector(
                (current_vector_lookup or {}).get(current_id)
            )

        chains.append(
            {
                "seed_id": seed_id,
                "chain_ids": chain_ids,
                "selection_trace": selection_trace,
            }
        )

    return {
        "click_history_ids": history_ids,
        "chain_sequences": chains,
        "chain_manifest": {
            "num_chains": len(chains),
            "long_chain_len": chain_limit,
            "requested_selection_mode": requested_mode,
            "uses_neighbor_scores": neighbor_score_lookup is not None,
            "uses_news_outputs_lookup": news_outputs_lookup is not None,
        },
    }


def _normalize_trimmed_neighbors(trimmed_neighbors_dict: Mapping[Any, Any]) -> dict[int, list[int]]:
    normalized: dict[int, list[int]] = {}
    for raw_key, raw_values in trimmed_neighbors_dict.items():
        try:
            key = int(raw_key)
        except (TypeError, ValueError):
            continue
        if key <= 0:
            continue
        values = normalize_positive_ids(raw_values[:3] if isinstance(raw_values, list) else raw_values)
        while len(values) < 3:
            values.append(0)
        normalized[key] = values[:3]
    return normalized


def _normalize_news_outputs(news_outputs_lookup: Mapping[Any, Any]) -> dict[int, list[list[float]]]:
    normalized: dict[int, list[list[float]]] = {}
    for raw_key, raw_values in news_outputs_lookup.items():
        try:
            key = int(raw_key)
        except (TypeError, ValueError):
            continue
        if key <= 0:
            continue
        vectors: list[list[float]] = []
        for raw_vector in list(raw_values)[:3]:
            vectors.append(flatten_vector(raw_vector))
        while len(vectors) < 3:
            vectors.append([])
        normalized[key] = vectors[:3]
    return normalized


def _normalize_seed_vector(raw_value: Any) -> list[float]:
    if isinstance(raw_value, list):
        return [float(item) for item in raw_value]
    return []


def _collect_slots(
    current_id: int,
    trimmed_neighbors_dict: Mapping[int, list[int]],
    news_outputs_lookup: Mapping[int, list[list[float]]],
) -> list[dict[str, Any]]:
    neighbors = trimmed_neighbors_dict.get(current_id, [0, 0, 0])
    vectors = news_outputs_lookup.get(current_id, [[], [], []])
    slots: list[dict[str, Any]] = []
    for slot_index, neighbor_id in enumerate(neighbors):
        vector = vectors[slot_index] if slot_index < len(vectors) else []
        slots.append(
            {
                "slot_index": slot_index,
                "neighbor_id": neighbor_id,
                "vector": vector,
            }
        )
    return slots


def _select_slot(
    slots: list[dict[str, Any]],
    current_id: int,
    current_vector: list[float],
    requested_mode: str,
    neighbor_score_lookup: Mapping[tuple[int, int], float],
) -> dict[str, Any]:
    if requested_mode == "score" and neighbor_score_lookup:
        scored = []
        for slot in slots:
            score = float(neighbor_score_lookup.get((current_id, slot["neighbor_id"]), float("-inf")))
            scored.append((score, slot))
        best_score, best_slot = max(scored, key=lambda row: (row[0], -row[1]["slot_index"]))
        if best_score != float("-inf"):
            return {
                **best_slot,
                "selection_mode": "score",
                "score": best_score,
            }

    if requested_mode == "vector" and current_vector:
        scored = []
        for slot in slots:
            score = dot(current_vector, slot["vector"])
            scored.append((score, slot))
        best_score, best_slot = max(scored, key=lambda row: (row[0], -row[1]["slot_index"]))
        if best_score > 0.0 or any(slot["vector"] for slot in slots):
            return {
                **best_slot,
                "selection_mode": "vector",
                "score": best_score,
            }

    first_slot = slots[0]
    return {
        **first_slot,
        "selection_mode": "first",
        "score": 0.0,
    }
