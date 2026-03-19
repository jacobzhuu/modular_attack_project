"""Tests for the frozen Ours-vs-Classic-CoVis budget curve."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

from wrappers.baseline_attack_wrapper import run_adressa_method_budget_curve_report


class OursVsClassicBudgetCurveTest(unittest.TestCase):
    """Verify the dual-method budget curve remains callable and auditable."""

    def test_ours_vs_classic_budget_curve_runs(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        data_dir = project_root / "data" / "adressa"
        if not data_dir.exists():
            self.skipTest("Adressa data directory is not available")

        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        report = run_adressa_method_budget_curve_report(
            data_dir=data_dir,
            method_keys=("ours", "classic_covis"),
            config=config,
            top_k=10,
            num_targets=3,
            budget_points=(0, 1, 2, 3),
            max_raw_files=1,
            max_events=8000,
        )

        self.assertEqual(len(report["budget_results"]), 4)
        self.assertEqual(report["budget_results"][-1]["budget_point"], 3)
        final_methods = {row["method_key"]: row for row in report["budget_results"][-1]["method_rows"]}
        self.assertTrue({"ours", "classic_covis"}.issubset(final_methods.keys()))
        self.assertIn("ours_minus_classic_target_ndcg_delta", report["budget_results"][-1]["comparison"])
        self.assertIn("payload_records", final_methods["ours"]["summary"])
        self.assertIn("payload_records", final_methods["classic_covis"]["summary"])


if __name__ == "__main__":
    unittest.main()
