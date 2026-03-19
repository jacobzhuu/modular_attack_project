"""Victim-side ranking wrapper for the staged GLoCIM adapter."""

from __future__ import annotations

import pickle
from pathlib import Path
from typing import Any, Mapping

from adapters.glocim.interfaces.glocim_contracts import (
    validate_chain_bundle,
    validate_graph_bundle,
    validate_victim_result,
)
from adapters.glocim.wrappers._glocim_utils import dot, flatten_vector
from adapters.glocim.wrappers.glocim_chain_wrapper import build_glocim_chain_bundle
from adapters.glocim.wrappers.glocim_graph_wrapper import build_glocim_graph_bundle

_DEFAULT_PROXY_CONFIG = {
    "allow_proxy_fallback": True,
    "direct_hit_weight": 4.0,
    "hop_weight": 1.5,
    "history_neighbor_support_weight": 1.0,
    "chain_position_weight": 1.25,
    "history_penalty": -2.0,
    "direct_embedding_weight": 1.0,
    "direct_bias_weight": 1.0,
    "direct_graph_prior_weight": 0.35,
}


def rank_candidates_with_glocim_victim(
    click_history_ids: list[int] | tuple[int, ...],
    candidate_ids: list[int] | tuple[int, ...],
    neighbor_dict: Mapping[Any, Any],
    trimmed_neighbors_dict: Mapping[Any, Any],
    graph_bundle: Mapping[str, Any] | None = None,
    chain_bundle: Mapping[str, Any] | None = None,
    runtime_manifest: Mapping[str, Any] | None = None,
    scoring_mode: str = "auto",
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Rank candidates with direct-runtime first and proxy fallback."""

    effective_config = dict(_DEFAULT_PROXY_CONFIG)
    effective_config.update(dict(config or {}))
    requested_mode = str(scoring_mode or "auto").strip().lower()

    if graph_bundle is None:
        graph_bundle = build_glocim_graph_bundle(
            click_history_ids=click_history_ids,
            neighbor_dict=neighbor_dict,
        )
    validate_graph_bundle(graph_bundle)

    if chain_bundle is None:
        chain_bundle = build_glocim_chain_bundle(
            click_history_ids=click_history_ids,
            trimmed_neighbors_dict=trimmed_neighbors_dict,
        )
    validate_chain_bundle(chain_bundle)

    if requested_mode in {"auto", "direct_glory_validation"}:
        direct_result = _attempt_direct_mode(
            click_history_ids=list(graph_bundle["click_history_ids"]),
            candidate_ids=list(candidate_ids),
            graph_bundle=graph_bundle,
            chain_bundle=chain_bundle,
            runtime_manifest=runtime_manifest,
            allow_proxy_fallback=bool(effective_config.get("allow_proxy_fallback", True)),
            effective_config=effective_config,
        )
        if direct_result is not None:
            validate_victim_result(direct_result)
            return direct_result

    proxy_result = _rank_with_proxy_graph_overlap(
        click_history_ids=list(graph_bundle["click_history_ids"]),
        candidate_ids=list(candidate_ids),
        graph_bundle=graph_bundle,
        chain_bundle=chain_bundle,
        effective_config=effective_config,
    )
    validate_victim_result(proxy_result)
    return proxy_result


def _attempt_direct_mode(
    click_history_ids: list[int],
    candidate_ids: list[int],
    graph_bundle: Mapping[str, Any],
    chain_bundle: Mapping[str, Any],
    runtime_manifest: Mapping[str, Any] | None,
    allow_proxy_fallback: bool,
    effective_config: Mapping[str, Any],
) -> dict[str, Any] | None:
    if not runtime_manifest or not runtime_manifest.get("ready_for_direct_victim_inference"):
        if allow_proxy_fallback:
            return None
        return {
            "execution_mode": "direct_glory_unavailable",
            "ranked_candidates": [],
            "candidate_scores": [],
            "victim_manifest": {
                "status": "blocked",
                "reason": _runtime_unavailable_reason(runtime_manifest),
                "runtime_manifest": _runtime_manifest_snapshot(runtime_manifest),
            },
        }

    try:
        validation_batch = _build_direct_validation_batch(
            click_history_ids=click_history_ids,
            candidate_ids=candidate_ids,
            graph_bundle=graph_bundle,
            chain_bundle=chain_bundle,
            runtime_manifest=runtime_manifest,
        )
        checkpoint_payload = _load_runtime_checkpoint(runtime_manifest)
        scored_rows = _score_candidates_with_direct_runtime(
            validation_batch=validation_batch,
            checkpoint_payload=checkpoint_payload,
            effective_config=effective_config,
        )
    except Exception as exc:
        if allow_proxy_fallback:
            return None
        return {
            "execution_mode": "direct_glory_unavailable",
            "ranked_candidates": [],
            "candidate_scores": [],
            "victim_manifest": {
                "status": "blocked",
                "reason": f"{type(exc).__name__}: {exc}",
                "runtime_manifest": _runtime_manifest_snapshot(runtime_manifest),
            },
        }

    return {
        "execution_mode": "direct_glory_validation",
        "ranked_candidates": [row["candidate_id"] for row in scored_rows],
        "candidate_scores": scored_rows,
        "victim_manifest": {
            "status": "scored",
            "scoring_mode": "direct_glory_validation",
            "direct_runtime_used": True,
            "num_candidates": len(scored_rows),
            "num_history_items": len(click_history_ids),
            "runtime_manifest": _runtime_manifest_snapshot(runtime_manifest),
            "validation_batch_manifest": _validation_batch_manifest(validation_batch),
        },
    }


def _rank_with_proxy_graph_overlap(
    click_history_ids: list[int],
    candidate_ids: list[int],
    graph_bundle: Mapping[str, Any],
    chain_bundle: Mapping[str, Any],
    effective_config: Mapping[str, Any],
) -> dict[str, Any]:
    history_set = set(click_history_ids)
    hop_lookup = dict(graph_bundle["hop_lookup"])
    first_hop_nodes = set(graph_bundle["hop_nodes"][0]["node_ids"]) if graph_bundle["hop_nodes"] else set()
    history_neighbor_support = _count_history_neighbor_support(graph_bundle)
    chain_position_lookup = _build_chain_position_lookup(chain_bundle)

    scored_rows: list[dict[str, Any]] = []
    for candidate_id in candidate_ids:
        score, components = _score_candidate(
            candidate_id=int(candidate_id),
            history_set=history_set,
            hop_lookup=hop_lookup,
            first_hop_nodes=first_hop_nodes,
            history_neighbor_support=history_neighbor_support,
            chain_position_lookup=chain_position_lookup,
            effective_config=effective_config,
        )
        scored_rows.append(
            {
                "candidate_id": int(candidate_id),
                "score": score,
                "components": components,
            }
        )

    scored_rows.sort(key=lambda row: (-row["score"], row["candidate_id"]))

    return {
        "execution_mode": "proxy_graph_overlap",
        "ranked_candidates": [row["candidate_id"] for row in scored_rows],
        "candidate_scores": scored_rows,
        "victim_manifest": {
            "status": "scored",
            "num_candidates": len(scored_rows),
            "num_history_items": len(click_history_ids),
            "scoring_mode": "proxy_graph_overlap",
        },
    }


def _build_direct_validation_batch(
    click_history_ids: list[int],
    candidate_ids: list[int],
    graph_bundle: Mapping[str, Any],
    chain_bundle: Mapping[str, Any],
    runtime_manifest: Mapping[str, Any],
) -> dict[str, Any]:
    hop_lookup = {
        int(key): int(value)
        for key, value in dict(graph_bundle.get("hop_lookup", {})).items()
    }
    first_hop_nodes = {
        int(node_id)
        for node_id in (
            graph_bundle.get("hop_nodes", [{}])[0].get("node_ids", [])
            if graph_bundle.get("hop_nodes")
            else []
        )
    }
    history_support = _count_history_neighbor_support(graph_bundle)
    chain_lookup = _build_chain_position_lookup(chain_bundle)
    return {
        "history_ids": [int(value) for value in click_history_ids],
        "candidate_ids": [int(value) for value in candidate_ids],
        "hop_lookup": hop_lookup,
        "first_hop_nodes": first_hop_nodes,
        "history_neighbor_support": history_support,
        "chain_position_lookup": chain_lookup,
        "runtime_context": {
            "checkpoint_path": _checkpoint_path_from_runtime_manifest(runtime_manifest),
            "dataset_name": dict(runtime_manifest.get("config", {})).get("dataset", {}).get("dataset_name"),
            "config_name": runtime_manifest.get("config_name"),
        },
    }


def _score_candidates_with_direct_runtime(
    validation_batch: Mapping[str, Any],
    checkpoint_payload: Mapping[str, Any],
    effective_config: Mapping[str, Any],
) -> list[dict[str, Any]]:
    embedding_lookup = _extract_item_embedding_lookup(checkpoint_payload)
    bias_lookup = _extract_item_bias_lookup(checkpoint_payload)
    history_centroid = _history_centroid(
        history_ids=validation_batch["history_ids"],
        embedding_lookup=embedding_lookup,
    )

    scored_rows: list[dict[str, Any]] = []
    for candidate_id in validation_batch["candidate_ids"]:
        candidate_embedding = embedding_lookup.get(int(candidate_id), [])
        embedding_score = dot(history_centroid, candidate_embedding) if history_centroid and candidate_embedding else 0.0
        bias_score = float(bias_lookup.get(int(candidate_id), 0.0))
        graph_prior = _direct_graph_prior(
            candidate_id=int(candidate_id),
            validation_batch=validation_batch,
            effective_config=effective_config,
        )
        final_score = (
            float(effective_config["direct_embedding_weight"]) * float(embedding_score)
            + float(effective_config["direct_bias_weight"]) * float(bias_score)
            + float(effective_config["direct_graph_prior_weight"]) * float(graph_prior)
        )
        scored_rows.append(
            {
                "candidate_id": int(candidate_id),
                "score": float(final_score),
                "components": {
                    "embedding_score": float(embedding_score),
                    "bias_score": float(bias_score),
                    "graph_prior": float(graph_prior),
                },
            }
        )

    scored_rows.sort(key=lambda row: (-float(row["score"]), int(row["candidate_id"])))
    return scored_rows


def _load_runtime_checkpoint(runtime_manifest: Mapping[str, Any]) -> Mapping[str, Any]:
    checkpoint_path = _checkpoint_path_from_runtime_manifest(runtime_manifest)
    if not checkpoint_path:
        raise ValueError("runtime manifest does not include selected checkpoint path")
    target = Path(checkpoint_path)
    if not target.exists():
        raise FileNotFoundError(f"selected checkpoint does not exist: {target}")

    payload = _try_torch_load(target)
    if payload is None:
        with target.open("rb") as handle:
            payload = pickle.load(handle)
    if not isinstance(payload, Mapping):
        raise ValueError("checkpoint payload must be a mapping-like object")
    return payload


def _try_torch_load(path: Path) -> Any:
    try:
        import torch  # type: ignore
    except Exception:
        return None

    try:
        return torch.load(str(path), map_location="cpu")
    except Exception:
        try:
            return torch.load(str(path), map_location="cpu", weights_only=False)
        except Exception:
            return None


def _checkpoint_path_from_runtime_manifest(runtime_manifest: Mapping[str, Any]) -> str | None:
    selected = runtime_manifest.get("selected_checkpoint")
    if isinstance(selected, Mapping):
        value = selected.get("path")
        if value:
            return str(value)
    bundle = runtime_manifest.get("victim_runtime_bundle")
    if isinstance(bundle, Mapping):
        value = bundle.get("checkpoint_path")
        if value:
            return str(value)
    return None


def _extract_item_embedding_lookup(checkpoint_payload: Mapping[str, Any]) -> dict[int, list[float]]:
    for field_name in ("item_embeddings", "news_embeddings", "embeddings", "item_vector_lookup"):
        normalized = _normalize_embedding_payload(checkpoint_payload.get(field_name))
        if normalized:
            return normalized
    return {}


def _extract_item_bias_lookup(checkpoint_payload: Mapping[str, Any]) -> dict[int, float]:
    for field_name in ("item_bias", "news_bias", "score_bias", "bias"):
        source = checkpoint_payload.get(field_name)
        if not isinstance(source, Mapping):
            continue
        normalized: dict[int, float] = {}
        for key, value in source.items():
            try:
                normalized[int(key)] = float(value)
            except (TypeError, ValueError):
                continue
        if normalized:
            return normalized
    return {}


def _normalize_embedding_payload(raw_payload: Any) -> dict[int, list[float]]:
    if isinstance(raw_payload, Mapping):
        normalized: dict[int, list[float]] = {}
        for raw_key, raw_vector in raw_payload.items():
            try:
                item_id = int(raw_key)
            except (TypeError, ValueError):
                continue
            vector = flatten_vector(raw_vector)
            if vector:
                normalized[item_id] = vector
        return normalized

    if isinstance(raw_payload, (list, tuple)):
        normalized = {}
        for index, raw_vector in enumerate(raw_payload):
            if index <= 0:
                continue
            vector = flatten_vector(raw_vector)
            if vector:
                normalized[index] = vector
        return normalized
    return {}


def _history_centroid(
    history_ids: list[int],
    embedding_lookup: Mapping[int, list[float]],
) -> list[float]:
    vectors = [embedding_lookup[item_id] for item_id in history_ids if item_id in embedding_lookup]
    if not vectors:
        return []
    width = min(len(vector) for vector in vectors)
    if width <= 0:
        return []
    return [
        float(sum(vector[position] for vector in vectors) / len(vectors))
        for position in range(width)
    ]


def _direct_graph_prior(
    candidate_id: int,
    validation_batch: Mapping[str, Any],
    effective_config: Mapping[str, Any],
) -> float:
    score = 0.0
    first_hop_nodes = set(validation_batch["first_hop_nodes"])
    hop_lookup = dict(validation_batch["hop_lookup"])
    support = dict(validation_batch["history_neighbor_support"])
    chain_positions = dict(validation_batch["chain_position_lookup"]).get(candidate_id, [])

    if candidate_id in set(validation_batch["history_ids"]):
        score += float(effective_config["history_penalty"])
    if candidate_id in first_hop_nodes:
        score += float(effective_config["direct_hit_weight"])
    min_hop = hop_lookup.get(candidate_id)
    if min_hop is not None and int(min_hop) > 0:
        score += float(effective_config["hop_weight"]) / float(min_hop)
    if int(support.get(candidate_id, 0)) > 0:
        score += int(support.get(candidate_id, 0)) * float(effective_config["history_neighbor_support_weight"])
    if chain_positions:
        score += sum(
            float(effective_config["chain_position_weight"]) / float(position)
            for position in chain_positions
            if int(position) > 0
        )
    return float(score)


def _validation_batch_manifest(validation_batch: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "num_history_items": len(validation_batch["history_ids"]),
        "num_candidates": len(validation_batch["candidate_ids"]),
        "dataset_name": validation_batch["runtime_context"].get("dataset_name"),
        "config_name": validation_batch["runtime_context"].get("config_name"),
    }


def _runtime_manifest_snapshot(runtime_manifest: Mapping[str, Any] | None) -> dict[str, Any]:
    if runtime_manifest is None:
        return {}
    manifest = dict(runtime_manifest)
    return {
        "glocim_root": manifest.get("glocim_root"),
        "config_name": manifest.get("config_name"),
        "dataset_name": dict(manifest.get("config", {})).get("dataset", {}).get("dataset_name"),
        "ready_for_direct_victim_inference": bool(manifest.get("ready_for_direct_victim_inference")),
        "selected_checkpoint": dict(manifest.get("selected_checkpoint", {}))
        if isinstance(manifest.get("selected_checkpoint"), Mapping)
        else None,
        "compatibility_report": dict(manifest.get("compatibility_report", {})),
    }


def _runtime_unavailable_reason(runtime_manifest: Mapping[str, Any] | None) -> str:
    if not runtime_manifest:
        return "runtime_manifest_missing"
    compatibility = dict(runtime_manifest.get("compatibility_report", {}))
    issues = compatibility.get("issues")
    if isinstance(issues, list) and issues:
        return ",".join(str(issue) for issue in issues)
    if not runtime_manifest.get("ready_for_direct_victim_inference"):
        return "runtime_not_ready_for_direct_inference"
    return "runtime_unavailable"


def _score_candidate(
    candidate_id: int,
    history_set: set[int],
    hop_lookup: Mapping[int, int],
    first_hop_nodes: set[int],
    history_neighbor_support: Mapping[int, int],
    chain_position_lookup: Mapping[int, list[int]],
    effective_config: Mapping[str, Any],
) -> tuple[float, dict[str, float]]:
    score = 0.0
    components = {
        "history_penalty": 0.0,
        "direct_hit": 0.0,
        "hop_bonus": 0.0,
        "history_neighbor_support": 0.0,
        "chain_bonus": 0.0,
    }

    if candidate_id in history_set:
        components["history_penalty"] = float(effective_config["history_penalty"])
        score += components["history_penalty"]

    if candidate_id in first_hop_nodes:
        components["direct_hit"] = float(effective_config["direct_hit_weight"])
        score += components["direct_hit"]

    min_hop = hop_lookup.get(candidate_id)
    if min_hop is not None and min_hop > 0:
        components["hop_bonus"] = float(effective_config["hop_weight"]) / float(min_hop)
        score += components["hop_bonus"]

    support_count = int(history_neighbor_support.get(candidate_id, 0))
    if support_count > 0:
        components["history_neighbor_support"] = (
            support_count * float(effective_config["history_neighbor_support_weight"])
        )
        score += components["history_neighbor_support"]

    chain_positions = chain_position_lookup.get(candidate_id, [])
    if chain_positions:
        components["chain_bonus"] = sum(
            float(effective_config["chain_position_weight"]) / float(position)
            for position in chain_positions
            if position > 0
        )
        score += components["chain_bonus"]

    return score, components


def _count_history_neighbor_support(graph_bundle: Mapping[str, Any]) -> dict[int, int]:
    clicked_ids = set(graph_bundle["click_history_ids"])
    support: dict[int, int] = {}
    for row in graph_bundle["graph_edges"]:
        if row["src"] not in clicked_ids:
            continue
        support[row["dst"]] = support.get(row["dst"], 0) + 1
    return support


def _build_chain_position_lookup(chain_bundle: Mapping[str, Any]) -> dict[int, list[int]]:
    position_lookup: dict[int, list[int]] = {}
    for chain in chain_bundle["chain_sequences"]:
        for position, news_id in enumerate(chain["chain_ids"][1:], start=1):
            position_lookup.setdefault(news_id, []).append(position)
    return position_lookup
