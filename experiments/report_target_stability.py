"""Report small-scale target stability for the Adressa victim baseline."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wrappers.victim_baseline_wrapper import run_adressa_target_stability_report


def main() -> None:
    """Run a compact top-N target stability report on Adressa."""

    data_dir = PROJECT_ROOT / "data" / "adressa"
    config = json.loads((PROJECT_ROOT / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    report = run_adressa_target_stability_report(
        data_dir=data_dir,
        config=config,
        top_k=10,
        num_targets=5,
        max_raw_files=2,
        max_events=40000,
    )

    print("Dataset: Adressa")
    print("Stability axis: target set")
    print("Target set size:", report["target_set_size"])
    print("Victim universe size:", report["candidate_universe_size"])
    print("Summary:", report["summary"])
    for row in report["target_results"]:
        target_spec = row["target_spec"]
        print(
            "Target row:",
            {
                "target_rank": target_spec["target_rank"],
                "processed_item_id": target_spec["processed_item_id"],
                "raw_item_id": target_spec["raw_item_id"],
                "valid_TargetHR@10": target_spec["clean_validation_target_hr_at_k"],
                "clean_TargetHR@10": row["clean"]["target_hr_at_k"],
                "attacked_TargetHR@10": row["attacked"]["target_hr_at_k"],
                "delta_TargetHR@10": row["delta"]["target_hr_at_k"],
                "clean_TargetNDCG@10": row["clean"]["target_ndcg_at_k"],
                "attacked_TargetNDCG@10": row["attacked"]["target_ndcg_at_k"],
                "delta_TargetNDCG@10": row["delta"]["target_ndcg_at_k"],
                "clean_AverageTargetRank": row["clean"]["average_target_rank"],
                "attacked_AverageTargetRank": row["attacked"]["average_target_rank"],
                "delta_AverageTargetRank": row["delta"]["average_target_rank"],
                "delta_OverallNDCG@10": row["delta"]["overall_ndcg_at_k"],
            },
        )


if __name__ == "__main__":
    main()
