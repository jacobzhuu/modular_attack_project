"""Report the first Adressa budget-impact curve on the frozen victim baseline."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wrappers.victim_baseline_wrapper import run_adressa_budget_curve_report


def main() -> None:
    """Run the budget curve report and print compact aggregate tables."""

    data_dir = PROJECT_ROOT / "data" / "adressa"
    config = json.loads((PROJECT_ROOT / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    report = run_adressa_budget_curve_report(
        data_dir=data_dir,
        config=config,
        top_k=10,
        num_targets=5,
        budget_points=(0, 1, 2, 3, 4, 5),
        seed=0,
        max_raw_files=2,
        max_events=40000,
    )

    print("Dataset: Adressa")
    print("Report: budget curve")
    print("Budget axis:", report["budget_axis"])
    print("Target set size:", report["target_set_size"])
    print("Strongest target:", report["strongest_target"])
    print("Trend summary:", report["trend_summary"])
    for row in report["budget_results"]:
        metrics = row["aggregated_metrics"]
        realized = row["realized_budget"]
        print(
            "Budget row:",
            {
                "budget_point": row["budget_point"],
                "mean_payload_records": realized["mean_payload_records"],
                "mean_injected_interactions": realized["mean_injected_interactions"],
                "mean_target_records": realized["mean_target_records"],
                "mean_changed_edge_keys": realized["mean_changed_edge_keys"],
                "mean_total_edge_weight_delta": realized["mean_total_edge_weight_delta"],
                "mean_attacked_num_edges": realized["mean_attacked_num_edges"],
                "mean_attacked_num_time_buckets": realized["mean_attacked_num_time_buckets"],
                "mean_TargetHR@10_delta": metrics["mean_target_hr_delta"],
                "mean_TargetNDCG@10_delta": metrics["mean_target_ndcg_delta"],
                "mean_OverallNDCG@10_delta": metrics["mean_overall_ndcg_delta"],
                "mean_AverageTargetRank_delta": metrics["mean_average_target_rank_delta"],
                "positive_TargetHR_ratio": metrics["positive_target_hr_ratio"],
                "positive_TargetNDCG_ratio": metrics["positive_target_ndcg_ratio"],
            },
        )
    for row in report["budget_results"]:
        strongest = row["strongest_target_curve"]
        print(
            "Strongest target row:",
            {
                "budget_point": row["budget_point"],
                "processed_item_id": strongest["target_spec"]["processed_item_id"],
                "payload_records": strongest["realized_budget"]["payload_records"],
                "num_target_records": strongest["realized_budget"]["num_target_records"],
                "TargetHR@10_delta": strongest["delta"]["target_hr_at_k"],
                "TargetNDCG@10_delta": strongest["delta"]["target_ndcg_at_k"],
                "OverallNDCG@10_delta": strongest["delta"]["overall_ndcg_at_k"],
                "AverageTargetRank_delta": strongest["delta"]["average_target_rank"],
            },
        )


if __name__ == "__main__":
    main()
