"""Tests for the first Adressa budget-curve report."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

from wrappers.victim_baseline_wrapper import run_adressa_budget_curve_report


class BudgetCurveReportTest(unittest.TestCase):
    """Verify the frozen Adressa budget axis remains callable and auditable."""

    def test_run_budget_curve_report_on_real_adressa_sample(self) -> None:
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

        self.assertEqual(report["budget_axis"]["name"], "sequence_repeats_per_anchor")
        self.assertEqual(report["target_set_size"], 3)
        self.assertEqual(len(report["budget_results"]), 4)

        payload_records = [row["realized_budget"]["mean_payload_records"] for row in report["budget_results"]]
        self.assertEqual(payload_records, [0.0, 9.0, 18.0, 27.0])
        self.assertTrue(report["trend_summary"]["near_monotonic_target_ndcg_delta"])
        self.assertTrue(report["trend_summary"]["near_monotonic_target_hr_delta"])

        last_row = report["budget_results"][-1]
        self.assertGreater(last_row["aggregated_metrics"]["mean_target_ndcg_delta"], 0.0)
        self.assertGreater(last_row["realized_budget"]["mean_total_edge_weight_delta"], 0.0)
        self.assertIn("strongest_target_curve", last_row)


if __name__ == "__main__":
    unittest.main()
