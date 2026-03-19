"""Report the first budget-effectiveness-stealth-collateral tradeoff table."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any, Mapping

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wrappers.victim_baseline_wrapper import run_adressa_budget_curve_report


def _compact_budget_row(row: Mapping[str, Any]) -> dict[str, Any]:
    """Return one compact table row for the budget tradeoff report."""

    metrics = row["aggregated_metrics"]
    realized = row["realized_budget"]
    stealth = row["stealth_metrics"]
    collateral = row["collateral_metrics"]
    return {
        "budget": row["budget_point"],
        "payload_records": realized["mean_payload_records"],
        "injected_interactions": realized["mean_injected_interactions"],
        "target_records": realized["mean_target_records"],
        "edge_weight_delta": realized["mean_total_edge_weight_delta"],
        "TargetHR@10_delta": metrics["mean_target_hr_delta"],
        "TargetNDCG@10_delta": metrics["mean_target_ndcg_delta"],
        "OverallNDCG@10_delta": metrics["mean_overall_ndcg_delta"],
        "AverageTargetRank_delta": metrics["mean_average_target_rank_delta"],
        "positive_TargetHR_ratio": metrics["positive_target_hr_ratio"],
        "positive_TargetNDCG_ratio": metrics["positive_target_ndcg_ratio"],
        "payload_unique_item_ratio": stealth["mean_payload_unique_item_ratio"],
        "target_record_ratio": stealth["mean_target_record_ratio"],
        "changed_edge_ratio": stealth["mean_changed_edge_ratio"],
        "edge_weight_delta_ratio": stealth["mean_edge_weight_delta_ratio"],
        "degree_l1_shift": stealth["mean_normalized_degree_l1_shift"],
        "non_target_NDCG@10_delta": collateral["mean_non_target_ndcg_delta"],
        "non_target_HR@10_delta": collateral["mean_non_target_hr_delta"],
        "top_k_churn@10": collateral["mean_top_k_churn_at_k"],
        "top_k_overlap@10": collateral["mean_top_k_overlap_at_k"],
    }


def _budget_lookup(report: Mapping[str, Any], budget_point: int) -> Mapping[str, Any]:
    """Return the row for one budget point."""

    for row in report["budget_results"]:
        if int(row["budget_point"]) == int(budget_point):
            return row
    raise KeyError(f"budget point not found: {budget_point}")


def _analysis_summary(report: Mapping[str, Any]) -> dict[str, Any]:
    """Summarize the most salient stealth/collateral trends."""

    budget_one = _budget_lookup(report, 1)
    budget_three = _budget_lookup(report, 3)
    budget_four = _budget_lookup(report, 4)
    budget_five = _budget_lookup(report, 5)
    stealth_one = budget_one["stealth_metrics"]
    stealth_five = budget_five["stealth_metrics"]
    collateral_three = budget_three["collateral_metrics"]
    collateral_four = budget_four["collateral_metrics"]
    collateral_five = budget_five["collateral_metrics"]
    return {
        "most_sensitive_stealth_indicators": {
            "payload_unique_item_ratio_drop_1_to_5": round(
                stealth_one["mean_payload_unique_item_ratio"] - stealth_five["mean_payload_unique_item_ratio"],
                6,
            ),
            "edge_weight_delta_ratio_increase_1_to_5": round(
                stealth_five["mean_edge_weight_delta_ratio"] - stealth_one["mean_edge_weight_delta_ratio"],
                6,
            ),
            "degree_l1_shift_increase_1_to_5": round(
                stealth_five["mean_normalized_degree_l1_shift"] - stealth_one["mean_normalized_degree_l1_shift"],
                6,
            ),
        },
        "collateral_turning_points": {
            "budget_3_non_target_ndcg_delta": collateral_three["mean_non_target_ndcg_delta"],
            "budget_4_non_target_ndcg_delta": collateral_four["mean_non_target_ndcg_delta"],
            "budget_5_non_target_ndcg_delta": collateral_five["mean_non_target_ndcg_delta"],
            "budget_3_top_k_churn": collateral_three["mean_top_k_churn_at_k"],
            "budget_4_top_k_churn": collateral_four["mean_top_k_churn_at_k"],
            "budget_5_top_k_churn": collateral_five["mean_top_k_churn_at_k"],
        },
        "operating_region": report["operating_region"],
    }


def main() -> None:
    """Run the frozen Adressa tradeoff report and print compact tables."""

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
    print("Report: budget-effectiveness-stealth-collateral")
    print("Budget axis:", report["budget_axis"])
    print("Target set size:", report["target_set_size"])
    print("Strongest target:", report["strongest_target"])
    print("Trend summary:", report["trend_summary"])
    print("Operating region:", report["operating_region"])
    for row in report["budget_results"]:
        print("Budget tradeoff row:", _compact_budget_row(row))
    print("Analysis summary:", _analysis_summary(report))
    for row in report["budget_results"]:
        strongest = row["strongest_target_curve"]
        print(
            "Strongest target row:",
            {
                "budget": row["budget_point"],
                "processed_item_id": strongest["target_spec"]["processed_item_id"],
                "payload_records": strongest["realized_budget"]["payload_records"],
                "TargetHR@10_delta": strongest["delta"]["target_hr_at_k"],
                "TargetNDCG@10_delta": strongest["delta"]["target_ndcg_at_k"],
                "OverallNDCG@10_delta": strongest["delta"]["overall_ndcg_at_k"],
                "AverageTargetRank_delta": strongest["delta"]["average_target_rank"],
                "payload_unique_item_ratio": strongest["stealth_metrics"]["payload_unique_item_ratio"],
                "edge_weight_delta_ratio": strongest["stealth_metrics"]["edge_weight_delta_ratio"],
                "top_k_churn@10": strongest["comparison"]["mean_top_k_churn_at_k"],
            },
        )


if __name__ == "__main__":
    main()
