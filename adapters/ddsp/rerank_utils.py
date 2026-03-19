"""DDSP diversity-aware reranking helpers adapted from the local DDSP repo."""

from __future__ import annotations

from typing import Any, Iterable, List, Sequence, Tuple

try:
    import torch
except ModuleNotFoundError:  # pragma: no cover - exercised indirectly in no-torch envs
    torch = None


Tensor = Any if torch is None else torch.Tensor


def mean_pairwise_l2_diversity(item_embeddings: Tensor) -> Tensor:
    """Mirror DDSP's `torch.pdist(..., p=2).mean()` diversity score."""

    if torch is None:
        raise RuntimeError("torch is required for DDSP diversity helpers")
    if item_embeddings.dim() != 2:
        raise ValueError("item_embeddings must have shape [count, dim]")
    if item_embeddings.size(0) < 2:
        return item_embeddings.new_tensor(0.0)
    return torch.pdist(item_embeddings, p=2).mean()


def blend_relevance_and_diversity(
    relevance_score: Tensor | float,
    diversity_score: Tensor | float,
    lambda_diversity: float,
) -> Tensor:
    """Combine relevance and diversity with DDSP's linear interpolation."""

    if torch is None:
        raise RuntimeError("torch is required for DDSP diversity helpers")
    if not 0.0 <= lambda_diversity <= 1.0:
        raise ValueError("lambda_diversity must be in [0, 1]")
    relevance_tensor = torch.as_tensor(relevance_score)
    diversity_tensor = torch.as_tensor(
        diversity_score,
        device=relevance_tensor.device,
        dtype=relevance_tensor.dtype,
    )
    return (1.0 - lambda_diversity) * relevance_tensor + lambda_diversity * diversity_tensor


def candidate_diversity_score(
    prefix_item_ids: Sequence[int] | Tensor,
    candidate_item_id: int,
    item_embedding_bank: Tensor,
    *,
    padding_idx: int = 0,
    min_items_for_diversity: int = 3,
) -> Tensor:
    """Compute DDSP's diversity term after appending one candidate."""

    if torch is None:
        raise RuntimeError("torch is required for DDSP diversity helpers")
    prefix = torch.as_tensor(prefix_item_ids, device=item_embedding_bank.device, dtype=torch.long).flatten()
    valid_prefix = prefix[prefix != padding_idx]
    candidate = torch.tensor([candidate_item_id], device=item_embedding_bank.device, dtype=torch.long)
    full_prefix = torch.cat((valid_prefix, candidate), dim=0)
    if full_prefix.numel() < min_items_for_diversity:
        return item_embedding_bank.new_tensor(0.0)
    return mean_pairwise_l2_diversity(item_embedding_bank.index_select(0, full_prefix))


def score_candidate_with_diversity(
    candidate_item_id: int,
    relevance_scores: Tensor,
    prefix_item_ids: Sequence[int] | Tensor,
    item_embedding_bank: Tensor,
    *,
    lambda_diversity: float,
    padding_idx: int = 0,
    min_items_for_diversity: int = 3,
) -> Tuple[float, float, float]:
    """Return `(combined, relevance, diversity)` for one candidate."""

    candidate_index = int(candidate_item_id)
    relevance = torch.sigmoid(relevance_scores[candidate_index]).mean()
    diversity = candidate_diversity_score(
        prefix_item_ids=prefix_item_ids,
        candidate_item_id=candidate_index,
        item_embedding_bank=item_embedding_bank,
        padding_idx=padding_idx,
        min_items_for_diversity=min_items_for_diversity,
    )
    combined = blend_relevance_and_diversity(relevance, diversity, lambda_diversity)
    return float(combined.item()), float(relevance.item()), float(diversity.item())


def rank_candidates_by_diversity(
    candidate_item_ids: Iterable[int] | Tensor,
    relevance_scores: Tensor,
    prefix_item_ids: Sequence[int] | Tensor,
    item_embedding_bank: Tensor,
    *,
    lambda_diversity: float,
    padding_idx: int = 0,
    min_items_for_diversity: int = 3,
) -> List[Tuple[int, float, float, float]]:
    """Sort candidates by DDSP's relevance/diversity blend."""

    ranked: List[Tuple[int, float, float, float]] = []
    for item_id in torch.as_tensor(candidate_item_ids, device=relevance_scores.device, dtype=torch.long).flatten():
        if int(item_id.item()) == padding_idx:
            continue
        combined, relevance, diversity = score_candidate_with_diversity(
            candidate_item_id=int(item_id.item()),
            relevance_scores=relevance_scores,
            prefix_item_ids=prefix_item_ids,
            item_embedding_bank=item_embedding_bank,
            lambda_diversity=lambda_diversity,
            padding_idx=padding_idx,
            min_items_for_diversity=min_items_for_diversity,
        )
        ranked.append((int(item_id.item()), combined, relevance, diversity))
    ranked.sort(key=lambda row: row[1], reverse=True)
    return ranked


def select_best_candidate(
    candidate_item_ids: Iterable[int] | Tensor,
    relevance_scores: Tensor,
    prefix_item_ids: Sequence[int] | Tensor,
    item_embedding_bank: Tensor,
    *,
    lambda_diversity: float,
    padding_idx: int = 0,
    min_items_for_diversity: int = 3,
) -> Tuple[int, float]:
    """Convenience wrapper for DDSP-style greedy selection."""

    ranked = rank_candidates_by_diversity(
        candidate_item_ids=candidate_item_ids,
        relevance_scores=relevance_scores,
        prefix_item_ids=prefix_item_ids,
        item_embedding_bank=item_embedding_bank,
        lambda_diversity=lambda_diversity,
        padding_idx=padding_idx,
        min_items_for_diversity=min_items_for_diversity,
    )
    if not ranked:
        raise ValueError("no valid candidates remain after diversity reranking")
    return ranked[0][0], ranked[0][1]
