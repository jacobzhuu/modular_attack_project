"""Minimal demo for feeding Adressa raw data into the heuristic pipeline."""

from collections import Counter
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from data_prep.prepare_adressa import prepare_adressa_dataset
from pipelines.minimal_attack_pipeline import run_minimal_attack_pipeline
from wrappers import build_graph_inputs


def main() -> None:
    """Run a small real Adressa sample through the heuristic minimal pipeline."""

    data_dir = PROJECT_ROOT / "data" / "adressa"
    config = json.loads((PROJECT_ROOT / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    dataset = prepare_adressa_dataset(
        data_dir=data_dir,
        max_raw_files=2,
        max_events=40000,
        max_interactions=None,
        session_gap_seconds=int(config.get("session_gap_seconds", 1800)),
    )
    interactions = dataset["interactions"]
    target_item = _pick_target_item(interactions)

    organic_graph = build_graph_inputs(interactions=interactions, config=config)
    wider_bucket_graph = build_graph_inputs(
        interactions=interactions,
        config={**config, "bucket_size": 3600, "time_bucket_size": 3600},
    )
    result = run_minimal_attack_pipeline(
        base_interactions=interactions,
        target_item=target_item,
        config=config,
    )

    print("Mode: heuristic")
    print("Dataset: adressa/raw/one_week")
    print("Interactions:", len(interactions))
    print("Adressa manifest:", _compact_manifest(dataset["manifest"]))
    print("Target item:", target_item)
    print("Bridge candidates:", len(result["bridge_candidates"]))
    print("Timing allocations:", len(result["timing_allocations"]))
    print("Alignment scores:", len(result["alignment_scores"]))
    print("Payload records:", len(result["payload_records"]))
    print("Organic time range:", _time_range(interactions))
    print("Injected time range:", _time_range(result["injected_interactions"]))
    print("Merged time range:", result["graph_update_manifest"]["time_range"])
    print("Adressa default graph manifest:", _compact_manifest(organic_graph["graph_builder_manifest"]))
    print("Wider 3600s graph manifest:", _compact_manifest(wider_bucket_graph["graph_builder_manifest"]))
    print("Pipeline graph manifest:", _compact_manifest(result["graph_inputs"]["graph_builder_manifest"]))
    print("Pipeline graph update manifest:", _compact_manifest(result["graph_update_manifest"]))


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


def _compact_manifest(manifest: dict[str, object]) -> dict[str, object]:
    """Reduce large manifest lists into short count-oriented summaries."""

    compact = dict(manifest)
    for key in ("unique_users", "unique_items", "unique_users_added", "unique_items_touched"):
        value = compact.get(key)
        if isinstance(value, list):
            compact[f"{key}_count"] = len(value)
            compact[f"{key}_sample"] = value[:5]
            del compact[key]
    return compact


if __name__ == "__main__":
    main()
