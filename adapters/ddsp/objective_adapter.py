"""DDSP dual-promotion objective helpers adapted from the local DDSP repo.

Faithful source mapping:
- `/home/zhuzy/projects/DDSP/model/attack/SASRec_CleaR_BlackBox_Diversity_3.py`
  - `ProxySASRec.calculate_logits`
  - the attack-objective branch inside `ProxySASRec.train(..., mode="attack")`

This adapter keeps the DDSP objective structure while removing the original
training loop and model-state coupling. The current project can therefore build
an auditable DDSP objective plan inside the first-victim protocol without
introducing heavyweight retraining.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

try:
    import torch
    import torch.nn.functional as F
except ModuleNotFoundError:  # pragma: no cover - exercised indirectly in no-torch envs
    torch = None
    F = None


Tensor = Any if torch is None else torch.Tensor


@dataclass(frozen=True)
class DualPromotionBatch:
    """Prepared user/item tensors for one DDSP dual-promotion pass."""

    user_embeddings: Tensor
    recommended_item_embeddings: Tensor
    target_item_embeddings: Tensor
    recommended_item_ids: Tensor
    target_item_ids: Tensor


@dataclass(frozen=True)
class DualPromotionLossBreakdown:
    """DDSP dual-promotion loss terms plus the consumed candidate ids."""

    total: Tensor
    alignment: Tensor
    contrastive: Tensor
    alignment_item_ids: Tensor
    contrastive_item_ids: Tensor


def gather_last_step_embeddings(sequence_embeddings: Tensor, sequence_lengths: Tensor) -> Tensor:
    """Extract the final valid user embedding from a padded `[B, T, D]` tensor."""

    if torch is None:
        raise RuntimeError("torch is required for DDSP tensor objective helpers")
    if sequence_embeddings.dim() != 3:
        raise ValueError("sequence_embeddings must have shape [batch, seq_len, dim]")
    if sequence_lengths.dim() != 1:
        raise ValueError("sequence_lengths must have shape [batch]")
    if sequence_embeddings.size(0) != sequence_lengths.size(0):
        raise ValueError("Batch size mismatch between sequence_embeddings and sequence_lengths")
    if torch.any(sequence_lengths <= 0):
        raise ValueError("sequence_lengths must be positive")

    batch_index = torch.arange(sequence_embeddings.size(0), device=sequence_embeddings.device)
    last_index = sequence_lengths.to(device=sequence_embeddings.device, dtype=torch.long) - 1
    return sequence_embeddings[batch_index, last_index]


def prepare_dual_promotion_batch(
    scores: Tensor,
    user_embeddings: Tensor,
    item_embedding_bank: Tensor,
    target_item_ids: Sequence[int] | Tensor,
    top_k: int,
) -> DualPromotionBatch:
    """Match each user embedding with top-k recommended items and the target embedding."""

    if torch is None:
        raise RuntimeError("torch is required for DDSP tensor objective helpers")
    if scores.dim() != 2:
        raise ValueError("scores must have shape [batch, item_count]")
    if user_embeddings.dim() != 2:
        raise ValueError("user_embeddings must have shape [batch, dim]")
    if item_embedding_bank.dim() != 2:
        raise ValueError("item_embedding_bank must have shape [item_count, dim]")
    if scores.size(0) != user_embeddings.size(0):
        raise ValueError("Batch size mismatch between scores and user_embeddings")
    if scores.size(1) != item_embedding_bank.size(0):
        raise ValueError("scores and item_embedding_bank must use the same item dimension")
    if top_k <= 0:
        raise ValueError("top_k must be positive")

    batch_size = scores.size(0)
    device = scores.device
    target_ids = torch.as_tensor(target_item_ids, device=device, dtype=torch.long).flatten()
    if target_ids.numel() == 1:
        target_ids = target_ids.repeat(batch_size)
    elif target_ids.numel() != batch_size:
        raise ValueError("target_item_ids must be scalar or one id per batch element")

    top_k = min(top_k, scores.size(1))
    top_items = torch.topk(scores, top_k, dim=1).indices
    recommended_item_ids = top_items.reshape(-1)
    repeated_user_embeddings = user_embeddings.repeat_interleave(top_k, dim=0)
    repeated_target_item_ids = target_ids.repeat_interleave(top_k)
    return DualPromotionBatch(
        user_embeddings=repeated_user_embeddings,
        recommended_item_embeddings=item_embedding_bank.index_select(0, recommended_item_ids),
        target_item_embeddings=item_embedding_bank.index_select(0, repeated_target_item_ids),
        recommended_item_ids=recommended_item_ids,
        target_item_ids=repeated_target_item_ids,
    )


def mse_logit_alignment_loss(
    user_embeddings: Tensor,
    recommended_item_embeddings: Tensor,
    target_item_embeddings: Tensor,
) -> Tensor:
    """Force recommended items and target items to produce similar logits."""

    if F is None:
        raise RuntimeError("torch is required for DDSP tensor objective helpers")
    rec_logits = torch.mul(user_embeddings, recommended_item_embeddings).sum(dim=1)
    target_logits = torch.mul(user_embeddings, target_item_embeddings).sum(dim=1)
    return F.mse_loss(rec_logits, target_logits)


def contrastive_pull_loss(
    target_item_embeddings: Tensor,
    recommended_item_embeddings: Tensor,
    item_embedding_bank: Tensor,
    temperature: float,
) -> Tensor:
    """Pull targets toward recommended items while contrasting against all items."""

    if F is None or torch is None:
        raise RuntimeError("torch is required for DDSP tensor objective helpers")
    if temperature <= 0:
        raise ValueError("temperature must be positive")

    target_item_embeddings = F.normalize(target_item_embeddings, dim=1)
    recommended_item_embeddings = F.normalize(recommended_item_embeddings, dim=1)
    item_embedding_bank = F.normalize(item_embedding_bank, dim=1)

    pos_score = torch.exp(
        (target_item_embeddings * recommended_item_embeddings).sum(dim=-1) / temperature
    )
    ttl_score = torch.exp(target_item_embeddings @ item_embedding_bank.transpose(0, 1) / temperature).sum(dim=1)
    return -(torch.log(pos_score / (ttl_score + 1e-6) + 1e-6)).mean()


def dual_promotion_loss(
    scores: Tensor,
    user_embeddings: Tensor,
    item_embedding_bank: Tensor,
    target_item_ids: Sequence[int] | Tensor,
    *,
    alignment_top_k: int = 1,
    contrastive_top_k: int = 20,
    alignment_weight: float = 1.0,
    contrastive_weight: float = 0.01,
    temperature: float = 0.2,
) -> DualPromotionLossBreakdown:
    """Compute the DDSP dual-promotion loss without the original training loop."""

    if torch is None:
        raise RuntimeError("torch is required for DDSP tensor objective helpers")
    if alignment_weight < 0 or contrastive_weight < 0:
        raise ValueError("Loss weights must be non-negative")

    align_batch = prepare_dual_promotion_batch(
        scores=scores,
        user_embeddings=user_embeddings,
        item_embedding_bank=item_embedding_bank,
        target_item_ids=target_item_ids,
        top_k=alignment_top_k,
    )
    contrast_batch = prepare_dual_promotion_batch(
        scores=scores,
        user_embeddings=user_embeddings,
        item_embedding_bank=item_embedding_bank,
        target_item_ids=target_item_ids,
        top_k=contrastive_top_k,
    )

    alignment = mse_logit_alignment_loss(
        user_embeddings=align_batch.user_embeddings,
        recommended_item_embeddings=align_batch.recommended_item_embeddings,
        target_item_embeddings=align_batch.target_item_embeddings,
    )
    contrastive = contrastive_pull_loss(
        target_item_embeddings=contrast_batch.target_item_embeddings,
        recommended_item_embeddings=contrast_batch.recommended_item_embeddings,
        item_embedding_bank=item_embedding_bank,
        temperature=temperature,
    )
    total = alignment_weight * alignment + contrastive_weight * contrastive
    return DualPromotionLossBreakdown(
        total=total,
        alignment=alignment,
        contrastive=contrastive,
        alignment_item_ids=align_batch.recommended_item_ids,
        contrastive_item_ids=contrast_batch.recommended_item_ids,
    )


def build_objective(
    target_item: Any,
    anchors: Sequence[Mapping[str, Any]],
    budget_plan: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any] | None = None,
    optional_context: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a DDSP objective plan consumable by the current wrappers.

    Expected optional context for the full DDSP path:
    - `surrogate_scores`: `[num_sequences, item_count]` tensor
    - `user_embeddings`: `[num_sequences, dim]` tensor
    - `item_embedding_bank`: `[item_count, dim]` tensor
    - `target_internal_ids`: `[num_sequences]` tensor or scalar target id
    - `internal_to_item_id`: internal-id -> external-id mapping
    - `surrogate_manifest`: JSON-serializable surrogate metadata

    Any extra keys are passed through so downstream generation can use the same
    scorer, embeddings, and id mappings.
    """

    resolved_config = dict(config or {})
    context = dict(optional_context or {})
    scores = context.get("surrogate_scores")
    user_embeddings = context.get("user_embeddings")
    item_embedding_bank = context.get("item_embedding_bank")
    target_internal_ids = context.get("target_internal_ids")
    internal_to_item_id = dict(context.get("internal_to_item_id", {}))
    alignment_weight = _safe_float(resolved_config.get("ddsp_eta", resolved_config.get("mse_coefficient", 1.0)), 1.0)
    contrastive_weight = _safe_float(
        resolved_config.get("ddsp_contrastive_weight", resolved_config.get("cl_coefficient", 0.01)),
        0.01,
    )
    temperature = _safe_float(
        resolved_config.get("ddsp_tau", resolved_config.get("cl_temperature", resolved_config.get("temperature", 0.2))),
        0.2,
    )
    contrastive_top_k = _safe_int(resolved_config.get("ddsp_candidate_topk", 20), 20)

    preferred_items = list(context.get("preferred_items", []))
    objective_terms: dict[str, Any] = {}
    ddsp_manifest: dict[str, Any] = {
        "surrogate_model": resolved_config.get("surrogate_model"),
        "alignment_weight": alignment_weight,
        "contrastive_weight": contrastive_weight,
        "temperature": temperature,
        "contrastive_top_k": contrastive_top_k,
    }

    if all(_is_torch_tensor(value) for value in (scores, user_embeddings, item_embedding_bank)) and target_internal_ids is not None:
        breakdown = dual_promotion_loss(
            scores=scores,
            user_embeddings=user_embeddings,
            item_embedding_bank=item_embedding_bank,
            target_item_ids=target_internal_ids,
            alignment_top_k=1,
            contrastive_top_k=contrastive_top_k,
            alignment_weight=alignment_weight,
            contrastive_weight=contrastive_weight,
            temperature=temperature,
        )
        alignment_items = _resolve_item_ids(breakdown.alignment_item_ids, internal_to_item_id)
        contrastive_items = _resolve_item_ids(breakdown.contrastive_item_ids, internal_to_item_id)
        preferred_items = _merge_unique_items(
            preferred_items,
            contrastive_items,
            alignment_items,
            [row.get("anchor_id") for row in anchors if row.get("anchor_id") is not None],
        )
        objective_terms = {
            "target_promotion": {
                "weight": alignment_weight,
                "loss_name": "mse_logit_alignment_loss",
                "status": "faithful_without_training_loop",
                "alignment_loss": _round_float(breakdown.alignment.item()),
                "alignment_top_items": alignment_items[:contrastive_top_k],
            },
            "contrastive_regularization": {
                "weight": contrastive_weight,
                "temperature": temperature,
                "loss_name": "infonce_pull_loss",
                "status": "faithful_without_training_loop",
                "contrastive_loss": _round_float(breakdown.contrastive.item()),
                "contrastive_top_items": contrastive_items[:contrastive_top_k],
            },
            "preferred_preservation": {
                "weight": 1.0,
                "status": "current_framework_proxy",
                "preferred_items": list(preferred_items[: max(contrastive_top_k, 1)]),
            },
            "diversity_term": {
                "weight": _safe_float(
                    resolved_config.get("ddsp_diversity_weight", resolved_config.get("lambda_diversity", 0.1)),
                    0.1,
                ),
                "formula_hint": "(1 - lambda_diversity) * relevance + lambda_diversity * diversity",
                "status": "faithful_generation_rerank_formula",
            },
        }
        ddsp_manifest.update(
            {
                "objective_total": _round_float(breakdown.total.item()),
                "alignment_loss": _round_float(breakdown.alignment.item()),
                "contrastive_loss": _round_float(breakdown.contrastive.item()),
            }
        )
    else:
        preferred_items = _merge_unique_items(
            preferred_items,
            [row.get("anchor_id") for row in anchors if row.get("anchor_id") is not None],
        )
        objective_terms = {
            "target_promotion": {
                "weight": alignment_weight,
                "status": "fallback_proxy",
                "note": "surrogate tensors were unavailable; DDSP objective fell back to anchor-aware planning",
            },
            "contrastive_regularization": {
                "weight": contrastive_weight,
                "temperature": temperature,
                "status": "fallback_proxy",
            },
            "preferred_preservation": {
                "weight": 1.0,
                "status": "fallback_proxy",
                "preferred_items": list(preferred_items),
            },
            "diversity_term": {
                "weight": _safe_float(
                    resolved_config.get("ddsp_diversity_weight", resolved_config.get("lambda_diversity", 0.1)),
                    0.1,
                ),
                "formula_hint": "(1 - lambda_diversity) * relevance + lambda_diversity * diversity",
                "status": "faithful_generation_rerank_formula",
            },
        }

    budget_limit = sum(max(0, _safe_int(row.get("allocated_budget"), 0)) for row in budget_plan)
    return {
        "target_item": target_item,
        "anchors": [dict(row) for row in anchors],
        "budget_limit": int(budget_limit),
        "preferred_items": list(preferred_items),
        "objective_terms": objective_terms,
        "anchor_rows": [dict(row) for row in anchors],
        "budget_plan": [dict(row) for row in budget_plan],
        "optional_context": {
            key: value
            for key, value in context.items()
            if key not in {"surrogate_scores", "user_embeddings", "item_embedding_bank", "target_internal_ids"}
        },
        "ddsp_objective_manifest": ddsp_manifest,
        "scorer": context.get("scorer"),
        "item_space": context.get("item_space"),
        "initial_internal_item_ids": list(context.get("initial_internal_item_ids", [])),
        "item_embedding_bank": item_embedding_bank,
        "internal_to_item_id": internal_to_item_id,
        "item_id_to_internal": dict(context.get("item_id_to_internal", {})),
        "target_internal_id": context.get("target_internal_id"),
        "padding_idx": _safe_int(context.get("padding_idx"), 0),
        "surrogate_manifest": dict(context.get("surrogate_manifest", {})),
        "target_sampling_policy": context.get("target_sampling_policy"),
    }


def compute_ddsp_objective(
    target_item: Any,
    anchors: Sequence[Mapping[str, Any]],
    budget_plan: Sequence[Mapping[str, Any]],
    config: Mapping[str, Any] | None = None,
    optional_context: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Compatibility alias used by the wrapper's helper discovery."""

    return build_objective(
        target_item=target_item,
        anchors=anchors,
        budget_plan=budget_plan,
        config=config,
        optional_context=optional_context,
    )


def _resolve_item_ids(item_ids: Tensor, internal_to_item_id: Mapping[int, Any]) -> list[Any]:
    resolved: list[Any] = []
    for item_id in item_ids.detach().cpu().tolist():
        resolved.append(internal_to_item_id.get(int(item_id), int(item_id)))
    return resolved


def _merge_unique_items(*groups: Sequence[Any]) -> list[Any]:
    merged: list[Any] = []
    for group in groups:
        for value in group:
            if value is None or value in merged:
                continue
            merged.append(value)
    return merged


def _safe_int(value: Any, fallback: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(fallback)


def _safe_float(value: Any, fallback: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(fallback)


def _round_float(value: float) -> float:
    return round(float(value), 6)


def _is_torch_tensor(value: Any) -> bool:
    return torch is not None and isinstance(value, torch.Tensor)
