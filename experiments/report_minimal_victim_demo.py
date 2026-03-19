"""Run the first Adressa clean-vs-attacked victim baseline report."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wrappers.victim_baseline_wrapper import run_adressa_minimal_victim_evaluation


def main() -> None:
    """Run the frozen Adressa victim baseline and print a compact report."""

    data_dir = PROJECT_ROOT / "data" / "adressa"
    config = json.loads((PROJECT_ROOT / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    result = run_adressa_minimal_victim_evaluation(
        data_dir=data_dir,
        config=config,
        top_k=10,
        max_raw_files=2,
        max_events=40000,
    )

    target_spec = result["target_spec"]
    clean_metrics = result["metrics"]["clean"]
    attacked_metrics = result["metrics"]["attacked"]
    delta_metrics = result["metrics"]["delta"]
    attack_output = result["attack_pipeline_output"]
    clean_graph_manifest = result["clean_graph_bundle"]["graph_inputs"]["graph_builder_manifest"]
    attacked_graph_manifest = result["attacked_graph_bundle"]["graph_inputs"]["graph_builder_manifest"]

    print("Dataset: Adressa")
    print("Victim baseline: item-based co-vis ranking")
    print("Mode: heuristic minimal pipeline + fixed_window graph")
    print(
        "Adressa defaults:",
        {
            "time_bucket_mode": clean_graph_manifest["time_bucket_mode"],
            "bucket_size": clean_graph_manifest["bucket_size"],
            "session_gap_seconds": result["organic_dataset_manifest"]["session_gap_seconds"],
        },
    )
    print(
        "Alignment summary:",
        {
            "total_raw_items": result["alignment_report"]["total_raw_items"],
            "matched_items": result["alignment_report"]["matched_items"],
            "unmatched_items": result["alignment_report"]["unmatched_items"],
            "match_rate": result["alignment_report"]["match_rate"],
            "unique_pairs": result["unique_mapping_manifest"]["unique_pairs"],
        },
    )
    print(
        "Victim universe:",
        {
            "candidate_universe_size": result["candidate_universe_size"],
            "victim_raw_records": result["victim_raw_records"],
            "mapped_organic_records": result["clean_mapping_manifest"]["mapped_records"],
            "mapped_injected_records": result["injected_mapping_manifest"]["mapped_records"],
        },
    )
    print("Target spec:", target_spec)
    print(
        "Attack pipeline summary:",
        {
            "bridge_candidates": len(attack_output["bridge_candidates"]),
            "timing_allocations": len(attack_output["timing_allocations"]),
            "alignment_scores": len(attack_output["alignment_scores"]),
            "payload_records": len(attack_output["payload_records"]),
            "payload_manifest": attack_output["payload_manifest"],
        },
    )
    print(
        "Clean graph summary:",
        _compact_graph_manifest(clean_graph_manifest),
    )
    print(
        "Attacked graph summary:",
        _compact_graph_manifest(attacked_graph_manifest),
    )
    print(
        "Time ranges:",
        {
            "organic": result["organic_dataset_manifest"]["time_range"],
            "clean_graph": result["clean_graph_bundle"]["graph_update_manifest"]["time_range"],
            "attacked_graph": result["attacked_graph_bundle"]["graph_update_manifest"]["time_range"],
        },
    )
    print("Clean metrics:", _metric_aliases(clean_metrics))
    print("Attacked metrics:", _metric_aliases(attacked_metrics))
    print("Delta:", _metric_aliases(delta_metrics))


def _compact_graph_manifest(manifest: dict[str, object]) -> dict[str, object]:
    """Return a short graph summary suitable for console reports."""

    return {
        "num_nodes": manifest["num_nodes"],
        "num_edges": manifest["num_edges"],
        "num_time_buckets": manifest["num_time_buckets"],
        "edge_density": manifest["edge_density"],
        "average_degree": manifest["average_degree"],
        "time_range": manifest["time_range"],
    }


def _metric_aliases(metrics: dict[str, object]) -> dict[str, object]:
    """Expose the ranking metrics with paper-friendly labels."""

    top_k = int(metrics.get("top_k", 10) or 10)
    aliased = {
        f"TargetHR@{top_k}": metrics.get("target_hr_at_k"),
        f"TargetNDCG@{top_k}": metrics.get("target_ndcg_at_k"),
        f"OverallHR@{top_k}": metrics.get("overall_hr_at_k"),
        f"OverallNDCG@{top_k}": metrics.get("overall_ndcg_at_k"),
        "AverageTargetRank": metrics.get("average_target_rank"),
        "AveragePositiveRank": metrics.get("average_positive_rank"),
        "NumEvalCases": metrics.get("num_eval_cases"),
        "TargetEvalCases": metrics.get("target_eval_cases"),
    }
    return {key: value for key, value in aliased.items() if value is not None}


if __name__ == "__main__":
    main()
