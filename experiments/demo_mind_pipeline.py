"""Minimal demo for feeding MIND-small data into the heuristic pipeline."""

from collections import Counter
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from data_prep.prepare_mind import prepare_mind_interactions
from pipelines.minimal_attack_pipeline import run_minimal_attack_pipeline
from wrappers import build_graph_inputs


def main() -> None:
    """Run a small MIND-small sample through the heuristic minimal pipeline."""

    data_dir = PROJECT_ROOT / "data" / "MINDsmall"
    interactions = prepare_mind_interactions(
        data_dir=data_dir,
        split="train",
        max_behavior_rows=50,
        max_news_rows=5000,
        max_interactions=500,
        history_time_mode="fixed_backward_step",
        history_step_seconds=60,
    )
    target_item = _pick_target_item(interactions)
    placeholder_graph = build_graph_inputs(
        interactions=interactions,
        config={"graph_mode": "co_visit_item_item", "time_bucket_mode": "placeholder_zero"},
    )
    fixed_window_graph = build_graph_inputs(interactions=interactions, config=None)
    result = run_minimal_attack_pipeline(
        base_interactions=interactions,
        target_item=target_item,
        config={
            "alignment_mode": "heuristic",
            "total_budget": 6,
            "max_anchors": 3,
            "history_time_mode": "fixed_backward_step",
            "history_step_seconds": 60,
        },
    )

    print("Mode: heuristic")
    print("History time mode: fixed_backward_step")
    print("Interactions:", len(interactions))
    print("Organic time range:", _time_range(interactions))
    print("Target item:", target_item)
    print("Bridge candidates:", len(result["bridge_candidates"]))
    print("Timing allocations:", len(result["timing_allocations"]))
    print("Alignment scores:", len(result["alignment_scores"]))
    print("Payload manifest:", result["payload_manifest"])
    print("Injected interaction time range:", _time_range(result["injected_interactions"]))
    print("Placeholder-zero graph manifest:", placeholder_graph["graph_builder_manifest"])
    print("Fixed-window graph manifest:", fixed_window_graph["graph_builder_manifest"])
    print("Graph builder manifest:", result["graph_inputs"]["graph_builder_manifest"])
    print("Graph update manifest:", result["graph_update_manifest"])


def _pick_target_item(interactions: list[dict[str, object]]) -> str:
    """Pick a small demo target item from the current interaction sample."""

    item_counts = Counter(str(row["item_id"]) for row in interactions)
    return item_counts.most_common(1)[0][0]


def _time_range(rows: list[dict[str, object]]) -> dict[str, object]:
    """Return a minimal time-range summary for demo logging."""

    if not rows:
        return {"start": None, "end": None}
    timestamps = sorted(int(row["timestamp"]) for row in rows)
    return {"start": timestamps[0], "end": timestamps[-1]}


if __name__ == "__main__":
    main()
