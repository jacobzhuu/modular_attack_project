"""Tests for stealth/collateral reporting on the frozen Adressa budget curve."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

from wrappers.victim_baseline_wrapper import run_adressa_budget_curve_report


class StealthCollateralReportTest(unittest.TestCase):
    """Verify the budget report emits auditable stealth/collateral fields."""

    def test_budget_curve_emits_stealth_and_collateral_metrics(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        data_dir = project_root / "data" / "adressa"
        if not data_dir.exists():
            self.skipTest("Adressa data directory is not available")

        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        report = run_adressa_budget_curve_report(
            data_dir=data_dir,
            config=config,
            top_k=10,
            num_targets=3,
            budget_points=(0, 1, 2, 3),
            seed=0,
            max_raw_files=1,
            max_events=8000,
        )

        self.assertEqual(len(report["budget_results"]), 4)
        budget_zero, budget_one, _, budget_three = report["budget_results"]

        for row in report["budget_results"]:
            self.assertIn("stealth_metrics", row)
            self.assertIn("collateral_metrics", row)
            self.assertIn("mean_payload_unique_item_ratio", row["stealth_metrics"])
            self.assertIn("mean_edge_weight_delta_ratio", row["stealth_metrics"])
            self.assertIn("mean_top_k_churn_at_k", row["collateral_metrics"])
            self.assertIn("mean_non_target_ndcg_delta", row["collateral_metrics"])

        self.assertEqual(budget_zero["stealth_metrics"]["mean_changed_edge_ratio"], 0.0)
        self.assertEqual(budget_zero["collateral_metrics"]["mean_top_k_overlap_at_k"], 1.0)
        self.assertGreater(
            budget_one["stealth_metrics"]["mean_payload_unique_item_ratio"],
            budget_three["stealth_metrics"]["mean_payload_unique_item_ratio"],
        )
        self.assertGreater(
            budget_three["stealth_metrics"]["mean_edge_weight_delta_ratio"],
            budget_one["stealth_metrics"]["mean_edge_weight_delta_ratio"],
        )
        self.assertGreater(
            budget_three["collateral_metrics"]["mean_top_k_churn_at_k"],
            budget_one["collateral_metrics"]["mean_top_k_churn_at_k"],
        )
        self.assertGreater(
            budget_three["aggregated_metrics"]["mean_target_ndcg_delta"],
            budget_one["aggregated_metrics"]["mean_target_ndcg_delta"],
        )
        self.assertTrue(report["operating_region"]["recommended_budget_points"])


if __name__ == "__main__":
    unittest.main()
