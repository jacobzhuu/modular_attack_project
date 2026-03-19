"""Report small-scale seed stability for the Adressa victim baseline."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wrappers.victim_baseline_wrapper import run_adressa_seed_stability_report


def main() -> None:
    """Run a compact seed-stability report on Adressa."""

    data_dir = PROJECT_ROOT / "data" / "adressa"
    config = json.loads((PROJECT_ROOT / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
    report = run_adressa_seed_stability_report(
        data_dir=data_dir,
        config=config,
        top_k=10,
        seeds=(0, 1, 2, 3, 4),
        max_raw_files=2,
        max_events=40000,
    )

    print("Dataset: Adressa")
    print("Stability axis: seeds")
    print("Target spec:", report["target_spec"])
    print("Num seeds:", report["num_seeds"])
    print("Summary:", report["summary"])
    for row in report["seed_results"]:
        print(
            "Seed row:",
            {
                "seed": row["seed"],
                "clean_TargetHR@10": row["clean"]["target_hr_at_k"],
                "attacked_TargetHR@10": row["attacked"]["target_hr_at_k"],
                "delta_TargetHR@10": row["delta"]["target_hr_at_k"],
                "clean_TargetNDCG@10": row["clean"]["target_ndcg_at_k"],
                "attacked_TargetNDCG@10": row["attacked"]["target_ndcg_at_k"],
                "delta_TargetNDCG@10": row["delta"]["target_ndcg_at_k"],
                "delta_OverallNDCG@10": row["delta"]["overall_ndcg_at_k"],
                "delta_AverageTargetRank": row["delta"]["average_target_rank"],
                "seed_manifest": row["seed_manifest"],
            },
        )


if __name__ == "__main__":
    main()
