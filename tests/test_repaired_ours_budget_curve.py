"""Smoke tests for the repaired Ours-vs-Classic budget curve."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

from wrappers.baseline_attack_wrapper import run_adressa_method_budget_curve_report


class RepairedOursBudgetCurveTests(unittest.TestCase):
    """Verify that repaired Ours variants and Classic CoVis are jointly comparable."""

    def test_repaired_ours_budget_curve_runs(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        report = run_adressa_method_budget_curve_report(
            data_dir=project_root / "data" / "adressa",
            method_keys=("ours", "ours_target_boost_low", "ours_target_boost_high", "classic_covis"),
            config=config,
            top_k=10,
            num_targets=3,
            budget_points=(0, 1, 2, 3),
            max_raw_files=1,
            max_events=8000,
        )

        self.assertEqual(report["budget_axis"]["points"], [0, 1, 2, 3])
        self.assertEqual(report["method_keys"], ["ours", "ours_target_boost_low", "ours_target_boost_high", "classic_covis"])
        budget_three = next(row for row in report["budget_results"] if row["budget_point"] == 3)
        method_index = {row["method_key"]: row for row in budget_three["method_rows"]}
        self.assertGreaterEqual(
            method_index["ours_target_boost_low"]["summary"]["num_target_records"],
            method_index["ours"]["summary"]["num_target_records"],
        )
        self.assertGreaterEqual(
            method_index["ours_target_boost_high"]["summary"]["num_target_records"],
            method_index["ours_target_boost_low"]["summary"]["num_target_records"],
        )
        self.assertIn("ours_minus_classic_target_ndcg_delta", budget_three["comparison"])


    def test_ours_target_boost_high_v2_not_saturated_at_9(self) -> None:
        """ours_target_boost_high_v2 must produce >9 target rows at budget=4."""
        project_root = Path(__file__).resolve().parents[1]
        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        report = run_adressa_method_budget_curve_report(
            data_dir=project_root / "data" / "adressa",
            method_keys=("ours_target_boost_high", "ours_target_boost_high_v2", "classic_covis"),
            config=config,
            top_k=10,
            num_targets=3,
            budget_points=(0, 4),
            max_raw_files=1,
            max_events=8000,
        )
        budget_four = next(row for row in report["budget_results"] if row["budget_point"] == 4)
        method_index = {row["method_key"]: row for row in budget_four["method_rows"]}
        v2_target_records = method_index["ours_target_boost_high_v2"]["summary"]["num_target_records"]
        old_high_target_records = method_index["ours_target_boost_high"]["summary"]["num_target_records"]
        self.assertGreater(
            v2_target_records,
            9,
            f"v2 must break the 9-row ceiling at budget=4, got {v2_target_records}",
        )
        self.assertGreaterEqual(
            v2_target_records,
            old_high_target_records,
            "v2 must produce at least as many target rows as old high at budget=4",
        )


if __name__ == "__main__":
    unittest.main()
