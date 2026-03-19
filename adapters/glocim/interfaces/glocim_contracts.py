"""Light-weight contract validators for the staged GLoCIM adapter."""

from __future__ import annotations

from typing import Any, Mapping

_GRAPH_REQUIRED_FIELDS = (
    "click_history_ids",
    "graph_nodes",
    "graph_edges",
    "mapping_idx",
    "hop_nodes",
    "hop_lookup",
    "graph_manifest",
)
_CHAIN_REQUIRED_FIELDS = (
    "click_history_ids",
    "chain_sequences",
    "chain_manifest",
)
_VICTIM_REQUIRED_FIELDS = (
    "execution_mode",
    "ranked_candidates",
    "candidate_scores",
    "victim_manifest",
)


def validate_graph_bundle(bundle: Mapping[str, Any]) -> None:
    """Raise when a graph bundle misses required fields."""

    _validate_required_fields(bundle, "graph_bundle", _GRAPH_REQUIRED_FIELDS)


def validate_chain_bundle(bundle: Mapping[str, Any]) -> None:
    """Raise when a chain bundle misses required fields."""

    _validate_required_fields(bundle, "chain_bundle", _CHAIN_REQUIRED_FIELDS)


def validate_victim_result(result: Mapping[str, Any]) -> None:
    """Raise when a victim ranking result misses required fields."""

    _validate_required_fields(result, "victim_result", _VICTIM_REQUIRED_FIELDS)


def _validate_required_fields(
    payload: Mapping[str, Any],
    label: str,
    required_fields: tuple[str, ...],
) -> None:
    if not isinstance(payload, Mapping):
        raise ValueError(f"{label} must be a mapping")
    missing = [field for field in required_fields if field not in payload]
    if missing:
        joined = ", ".join(missing)
        raise ValueError(f"{label} is missing required fields: {joined}")
