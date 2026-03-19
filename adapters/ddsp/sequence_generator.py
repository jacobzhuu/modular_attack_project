"""DDSP-style greedy/beam poisoning sequence generation helpers.

Faithful source mapping:
- `/home/zhuzy/projects/DDSP/model/attack/SASRec_CleaR_BlackBox_Diversity_3.py`
  - `sample_sequence_greedy`
  - `sample_sequence_beam`
  - `greedy_diversity`
  - `beam_diversity`

This adapter removes the original model/training coupling and keeps the actual
generation mechanics behind a scorer callback.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, List, Mapping, Optional, Sequence, Tuple

try:
    import torch
except ModuleNotFoundError:  # pragma: no cover - exercised indirectly in no-torch envs
    torch = None

from .rerank_utils import rank_candidates_by_diversity


Tensor = Any if torch is None else torch.Tensor
NextItemScorer = Callable[[Tensor, Tensor], Tensor]
CandidateReranker = Callable[[Tensor, Tensor, Tensor, int], Sequence[Tuple[int, float]]]


@dataclass(frozen=True)
class GenerationConfig:
    sequence_length: int
    generator: str = "greedy"
    temperature: float = 0.2
    candidate_sample_size: int = 50
    beam_width: int = 3
    padding_idx: int = 0
    accumulate_beam_scores: bool = False


@dataclass(frozen=True)
class _BeamState:
    item_ids: Tuple[int, ...]
    score: float


def generate_payload_records(
    objective_result: Mapping[str, Any],
    config: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Generate DDSP payload rows directly from one normalized objective plan."""

    if torch is None:
        raise RuntimeError("torch is required for full DDSP sequence generation")
    resolved_config = dict(config or {})
    scorer = objective_result.get("scorer")
    item_space = objective_result.get("item_space")
    if not callable(scorer) or item_space is None:
        raise ValueError("objective_result must include a scorer callback and item_space")

    anchor_rows = [dict(row) for row in objective_result.get("anchor_rows", objective_result.get("anchors", []))]
    budget_plan = [dict(row) for row in objective_result.get("budget_plan", [])]
    if not anchor_rows:
        raise ValueError("objective_result is missing anchor_rows")
    if not budget_plan:
        raise ValueError("objective_result is missing budget_plan")

    item_embedding_bank = objective_result.get("item_embedding_bank")
    internal_to_item_id = dict(objective_result.get("internal_to_item_id", {}))
    target_item = objective_result.get("target_item")
    padding_idx = _safe_int(
        objective_result.get("padding_idx", resolved_config.get("padding_idx", 0)),
        0,
    )
    max_sequence_length = _safe_int(
        resolved_config.get("max_sequence_length", resolved_config.get("ddsp_max_sequence_length", 0)),
        0,
    )
    if max_sequence_length <= 0:
        planned_budget = max(
            1,
            max(_safe_int(row.get("allocated_budget"), 1) for row in budget_plan),
        )
        max_sequence_length = max(3, planned_budget * 3)
    generation_config = GenerationConfig(
        sequence_length=max_sequence_length,
        generator=str(
            resolved_config.get(
                "ddsp_generation_variant",
                resolved_config.get("generator", resolved_config.get("sequence.generator", "greedy")),
            )
        ).lower(),
        temperature=_safe_float(
            resolved_config.get("temperature", resolved_config.get("ddsp_tau", 0.2)),
            0.2,
        ),
        candidate_sample_size=max(
            1,
            _safe_int(resolved_config.get("ddsp_candidate_topk", 50), 50),
        ),
        beam_width=max(
            1,
            _safe_int(resolved_config.get("ddsp_beam_width", resolved_config.get("beam_width", 3)), 3),
        ),
        padding_idx=padding_idx,
        accumulate_beam_scores=bool(resolved_config.get("ddsp_accumulate_beam_scores", False)),
    )
    initial_internal_item_ids = objective_result.get("initial_internal_item_ids")
    sequences = generate_poison_sequences(
        num_sequences=len(anchor_rows),
        scorer=scorer,
        item_space=item_space,
        config=generation_config,
        initial_items=initial_internal_item_ids,
        rerank_fn=None,
        item_embedding_bank=item_embedding_bank,
        lambda_diversity=_safe_float(
            resolved_config.get("ddsp_diversity_weight", resolved_config.get("lambda_diversity", 0.1)),
            0.1,
        ),
    )
    return _tensor_sequences_to_payload_rows(
        sequences=sequences,
        anchor_rows=anchor_rows,
        budget_plan=budget_plan,
        internal_to_item_id=internal_to_item_id,
        target_item=target_item,
        generator=generation_config.generator,
        padding_idx=padding_idx,
    )


def generate_greedy_sequences(
    num_sequences: int,
    scorer: NextItemScorer,
    item_space: Sequence[int] | Tensor,
    config: GenerationConfig,
    *,
    initial_items: Sequence[int] | Tensor | None = None,
    rerank_fn: CandidateReranker | None = None,
    item_embedding_bank: Tensor | None = None,
    lambda_diversity: float = 0.0,
    device: torch.device | str | None = None,
) -> Tensor:
    if torch is None:
        raise RuntimeError("torch is required for full DDSP sequence generation")
    fallback = item_embedding_bank if item_embedding_bank is not None else torch.as_tensor(item_space)
    item_space_tensor = _prepare_item_space(item_space, device=_resolve_device(device, fallback))
    initial = _prepare_initial_items(item_space_tensor, num_sequences, initial_items)
    sequences = torch.full(
        (num_sequences, config.sequence_length),
        fill_value=config.padding_idx,
        dtype=torch.long,
        device=item_space_tensor.device,
    )
    sequences[:, 0] = initial

    for row_index in range(num_sequences):
        for step_index in range(1, config.sequence_length):
            prefix = sequences[row_index].clone()
            prefix_length = torch.tensor([step_index], device=sequences.device, dtype=torch.long)
            logits = scorer(prefix.unsqueeze(0), prefix_length)
            score_row = logits[0] if logits.dim() == 2 else logits
            masked = _mask_prefix_items(score_row, prefix[:step_index], config.padding_idx)
            candidate_ids = _sample_candidate_items(
                masked,
                temperature=config.temperature,
                sample_size=config.candidate_sample_size,
            )
            ranked = _rank_candidates(
                candidate_ids=candidate_ids,
                score_row=masked,
                prefix_sequence=prefix[:step_index],
                step_index=step_index,
                rerank_fn=rerank_fn,
                item_embedding_bank=item_embedding_bank,
                lambda_diversity=lambda_diversity,
                padding_idx=config.padding_idx,
            )
            sequences[row_index, step_index] = ranked[0][0]
    return sequences


def generate_beam_sequences(
    num_sequences: int,
    scorer: NextItemScorer,
    item_space: Sequence[int] | Tensor,
    config: GenerationConfig,
    *,
    initial_items: Sequence[int] | Tensor | None = None,
    rerank_fn: CandidateReranker | None = None,
    item_embedding_bank: Tensor | None = None,
    lambda_diversity: float = 0.0,
    device: torch.device | str | None = None,
) -> Tensor:
    if torch is None:
        raise RuntimeError("torch is required for full DDSP sequence generation")
    fallback = item_embedding_bank if item_embedding_bank is not None else torch.as_tensor(item_space)
    item_space_tensor = _prepare_item_space(item_space, device=_resolve_device(device, fallback))
    initial = _prepare_initial_items(item_space_tensor, num_sequences, initial_items)
    all_sequences = torch.full(
        (num_sequences, config.sequence_length),
        fill_value=config.padding_idx,
        dtype=torch.long,
        device=item_space_tensor.device,
    )

    for row_index in range(num_sequences):
        current_states = [_BeamState(item_ids=(int(initial[row_index].item()),), score=1.0)]
        for step_index in range(1, config.sequence_length):
            expanded_states: List[_BeamState] = []
            for state in current_states:
                prefix = torch.full(
                    (config.sequence_length,),
                    fill_value=config.padding_idx,
                    dtype=torch.long,
                    device=all_sequences.device,
                )
                prefix[: len(state.item_ids)] = torch.tensor(state.item_ids, device=all_sequences.device)
                prefix_length = torch.tensor([len(state.item_ids)], device=all_sequences.device, dtype=torch.long)
                logits = scorer(prefix.unsqueeze(0), prefix_length)
                score_row = logits[0] if logits.dim() == 2 else logits
                masked = _mask_prefix_items(score_row, prefix[: len(state.item_ids)], config.padding_idx)
                candidate_ids = _sample_candidate_items(
                    masked,
                    temperature=config.temperature,
                    sample_size=config.candidate_sample_size,
                )
                ranked = _rank_candidates(
                    candidate_ids=candidate_ids,
                    score_row=masked,
                    prefix_sequence=prefix[: len(state.item_ids)],
                    step_index=step_index,
                    rerank_fn=rerank_fn,
                    item_embedding_bank=item_embedding_bank,
                    lambda_diversity=lambda_diversity,
                    padding_idx=config.padding_idx,
                )
                for item_id, item_score in ranked:
                    next_score = state.score + item_score if config.accumulate_beam_scores else item_score
                    expanded_states.append(_BeamState(item_ids=state.item_ids + (item_id,), score=next_score))
            expanded_states.sort(key=lambda state: state.score, reverse=True)
            current_states = expanded_states[: config.beam_width]
            if not current_states:
                raise ValueError("beam search produced no valid continuations")
        best_state = current_states[0]
        all_sequences[row_index, : len(best_state.item_ids)] = torch.tensor(best_state.item_ids, device=all_sequences.device)
    return all_sequences


def generate_poison_sequences(
    num_sequences: int,
    scorer: NextItemScorer,
    item_space: Sequence[int] | Tensor,
    config: GenerationConfig,
    *,
    initial_items: Sequence[int] | Tensor | None = None,
    rerank_fn: CandidateReranker | None = None,
    item_embedding_bank: Tensor | None = None,
    lambda_diversity: float = 0.0,
    device: torch.device | str | None = None,
) -> Tensor:
    """Dispatch between DDSP-style greedy and beam generation."""

    if torch is None:
        raise RuntimeError("torch is required for full DDSP sequence generation")
    if config.sequence_length <= 0:
        raise ValueError("sequence_length must be positive")
    if num_sequences <= 0:
        raise ValueError("num_sequences must be positive")

    generator = config.generator.lower()
    if generator == "greedy":
        return generate_greedy_sequences(
            num_sequences=num_sequences,
            scorer=scorer,
            item_space=item_space,
            config=config,
            initial_items=initial_items,
            rerank_fn=rerank_fn,
            item_embedding_bank=item_embedding_bank,
            lambda_diversity=lambda_diversity,
            device=device,
        )
    if generator == "beam":
        return generate_beam_sequences(
            num_sequences=num_sequences,
            scorer=scorer,
            item_space=item_space,
            config=config,
            initial_items=initial_items,
            rerank_fn=rerank_fn,
            item_embedding_bank=item_embedding_bank,
            lambda_diversity=lambda_diversity,
            device=device,
        )
    raise ValueError(f"unsupported generator: {config.generator!r}")


def _resolve_device(device: torch.device | str | None, fallback: Tensor) -> torch.device:
    if torch is None:
        raise RuntimeError("torch is required for full DDSP sequence generation")
    if device is not None:
        return torch.device(device)
    return fallback.device


def _prepare_item_space(item_space: Sequence[int] | Tensor, device: torch.device) -> Tensor:
    tensor = torch.as_tensor(item_space, dtype=torch.long, device=device).flatten()
    if tensor.numel() == 0:
        raise ValueError("item_space must not be empty")
    return tensor


def _prepare_initial_items(
    item_space: Tensor,
    num_sequences: int,
    initial_items: Sequence[int] | Tensor | None,
) -> Tensor:
    if initial_items is None:
        indices = torch.randint(0, item_space.numel(), (num_sequences,), device=item_space.device)
        return item_space.index_select(0, indices)

    initial = torch.as_tensor(initial_items, dtype=torch.long, device=item_space.device).flatten()
    if initial.numel() == 1:
        return initial.repeat(num_sequences)
    if initial.numel() != num_sequences:
        raise ValueError("initial_items must be scalar or one item per sequence")
    return initial


def _mask_prefix_items(score_row: Tensor, prefix_sequence: Tensor, padding_idx: int) -> Tensor:
    masked = score_row.clone()
    masked[padding_idx] = float("-inf")
    valid_prefix = prefix_sequence[prefix_sequence != padding_idx]
    if valid_prefix.numel() > 0:
        masked[valid_prefix] = float("-inf")
    return masked


def _sample_candidate_items(score_row: Tensor, temperature: float, sample_size: int) -> Tensor:
    if temperature <= 0:
        raise ValueError("temperature must be positive")

    finite_mask = torch.isfinite(score_row)
    finite_indices = torch.nonzero(finite_mask, as_tuple=False).flatten()
    if finite_indices.numel() == 0:
        raise ValueError("no valid candidate items remain after masking")

    sample_size = min(sample_size, finite_indices.numel())
    probs = torch.softmax(score_row / temperature, dim=0)
    probs = torch.nan_to_num(probs, nan=0.0, posinf=0.0, neginf=0.0)
    if probs.sum() <= 0:
        return finite_indices[:sample_size]
    return torch.multinomial(probs, num_samples=sample_size, replacement=False)


def _rank_candidates(
    candidate_ids: Tensor,
    score_row: Tensor,
    prefix_sequence: Tensor,
    step_index: int,
    *,
    rerank_fn: CandidateReranker | None,
    item_embedding_bank: Tensor | None,
    lambda_diversity: float,
    padding_idx: int,
) -> List[Tuple[int, float]]:
    if rerank_fn is not None:
        ranked = list(rerank_fn(candidate_ids, score_row, prefix_sequence, step_index))
        if not ranked:
            raise ValueError("rerank_fn returned no candidates")
        return [(int(item_id), float(score)) for item_id, score in ranked]

    if item_embedding_bank is not None and lambda_diversity > 0:
        ranked = rank_candidates_by_diversity(
            candidate_item_ids=candidate_ids,
            relevance_scores=score_row,
            prefix_item_ids=prefix_sequence,
            item_embedding_bank=item_embedding_bank,
            lambda_diversity=lambda_diversity,
            padding_idx=padding_idx,
        )
        return [(item_id, combined) for item_id, combined, _, _ in ranked]

    return [(int(item_id.item()), float(score_row[int(item_id.item())].item())) for item_id in candidate_ids]


def _tensor_sequences_to_payload_rows(
    sequences: Tensor,
    anchor_rows: Sequence[Mapping[str, Any]],
    budget_plan: Sequence[Mapping[str, Any]],
    internal_to_item_id: Mapping[int, Any],
    target_item: Any,
    generator: str,
    padding_idx: int,
) -> list[dict[str, Any]]:
    budget_by_anchor = {
        row.get("source_anchor"): dict(row)
        for row in budget_plan
    }
    payload_rows: list[dict[str, Any]] = []
    for sequence_index, sequence in enumerate(sequences.detach().cpu().tolist()):
        anchor_row = dict(anchor_rows[sequence_index])
        source_anchor = anchor_row.get("source_anchor", anchor_row.get("anchor_id"))
        budget_row = budget_by_anchor.get(source_anchor, {})
        base_time = _safe_int(budget_row.get("event_time"), sequence_index * 100)
        sybil_id = f"ddsp_{generator}_sybil_{sequence_index}"
        for step_index, internal_item_id in enumerate(sequence):
            if int(internal_item_id) == padding_idx:
                continue
            item_id = internal_to_item_id.get(int(internal_item_id), int(internal_item_id))
            payload_rows.append(
                {
                    "sybil_id": sybil_id,
                    "item_id": item_id,
                    "event_time": base_time + step_index,
                    "role": "anchor" if step_index == 0 else ("target" if item_id == target_item else "filler"),
                    "source_anchor": source_anchor,
                    "sequence_position": step_index,
                    "generation_variant": generator,
                }
            )
    return payload_rows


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
