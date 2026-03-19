"""Minimal demo for the staged GLoCIM victim-side adapter."""

from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from adapters.glocim import (
    build_glocim_chain_bundle,
    build_glocim_graph_bundle,
    build_glocim_runtime_manifest,
    load_glocim_graph_assets,
    rank_candidates_with_glocim_victim,
)


def main() -> None:
    runtime = build_glocim_runtime_manifest()
    dataset_dir = Path(runtime["config"].get("dataset", {}).get("dataset_dir", "")) / "train"

    if dataset_dir.exists():
        assets = load_glocim_graph_assets(dataset_dir)
        click_history_ids = _sample_click_history(dataset_dir=dataset_dir, news_dict=assets["news_dict"])
    else:
        assets = {
            "news_neighbor_dict": {
                1: [3, 4],
                2: [4, 5],
                3: [6],
                4: [7],
                5: [8],
            },
            "trimmed_news_neighbors_dict": {
                1: [3, 4, 0],
                2: [4, 5, 0],
                3: [6, 0, 0],
                4: [7, 0, 0],
                5: [8, 0, 0],
            },
        }
        click_history_ids = [1, 2]

    graph_bundle = build_glocim_graph_bundle(
        click_history_ids=click_history_ids,
        neighbor_dict=assets["news_neighbor_dict"],
        k_hops=2,
        num_neighbors=3,
    )
    chain_bundle = build_glocim_chain_bundle(
        click_history_ids=click_history_ids,
        trimmed_neighbors_dict=assets["trimmed_news_neighbors_dict"],
        long_chain_len=4,
    )
    candidate_ids = _build_candidate_pool(graph_bundle=graph_bundle, chain_bundle=chain_bundle)
    ranking = rank_candidates_with_glocim_victim(
        click_history_ids=click_history_ids,
        candidate_ids=candidate_ids,
        neighbor_dict=assets["news_neighbor_dict"],
        trimmed_neighbors_dict=assets["trimmed_news_neighbors_dict"],
        graph_bundle=graph_bundle,
        chain_bundle=chain_bundle,
        runtime_manifest=runtime,
    )

    print("Selected checkpoint:", runtime["selected_checkpoint"]["filename"] if runtime["selected_checkpoint"] else "None")
    print("Direct GLORY ready:", runtime["ready_for_direct_victim_inference"])
    print("Click history ids:", click_history_ids)
    print("Top ranked candidates:", ranking["ranked_candidates"][:5])
    print("Top scored rows:")
    for row in ranking["candidate_scores"][:5]:
        print(row)


def _sample_click_history(dataset_dir: Path, news_dict: dict[str, int]) -> list[int]:
    behavior_path = dataset_dir / "behaviors.tsv"
    with behavior_path.open("r", encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 4 or not parts[3]:
                continue
            history = [news_dict[item_id] for item_id in parts[3].split() if item_id in news_dict]
            if len(history) >= 2:
                return history[-5:]
    raise RuntimeError(f"Unable to sample click history from {behavior_path}")


def _build_candidate_pool(
    graph_bundle: dict[str, object],
    chain_bundle: dict[str, object],
) -> list[int]:
    candidates: list[int] = []
    for hop_row in graph_bundle["hop_nodes"]:
        candidates.extend(hop_row["node_ids"])
    for chain_row in chain_bundle["chain_sequences"]:
        candidates.extend(chain_row["chain_ids"][1:])
    unique_candidates = []
    seen = set(graph_bundle["click_history_ids"])
    for candidate_id in candidates:
        if candidate_id in seen:
            continue
        if candidate_id in unique_candidates:
            continue
        unique_candidates.append(candidate_id)
    return unique_candidates[:12]


if __name__ == "__main__":
    main()
