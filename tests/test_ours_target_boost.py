"""Smoke tests for the frozen Ours target-boost sweep."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

from wrappers.baseline_attack_wrapper import run_adressa_ours_target_boost_sweep_report


class OursTargetBoostSweepTests(unittest.TestCase):
    """Verify that the Ours target-boost sweep is callable and monotonic in target rows."""

    def test_ours_target_boost_sweep_runs(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        report = run_adressa_ours_target_boost_sweep_report(
            data_dir=project_root / "data" / "adressa",
            config=config,
            top_k=10,
            num_targets=3,
            budget_point=3,
            max_raw_files=1,
            max_events=8000,
        )

        self.assertEqual(report["budget_point"], 3)
        self.assertEqual(len(report["method_results"]), 5)
        method_index = {row["method_key"]: row for row in report["method_results"]}
        self.assertIn("ours", method_index)
        self.assertIn("ours_target_boost_low", method_index)
        self.assertIn("ours_target_boost_mid", method_index)
        self.assertIn("ours_target_boost_high", method_index)
        self.assertIn("classic_covis", method_index)

        target_rows = [
            method_index["ours"]["summary"]["num_target_records"],
            method_index["ours_target_boost_low"]["summary"]["num_target_records"],
            method_index["ours_target_boost_mid"]["summary"]["num_target_records"],
            method_index["ours_target_boost_high"]["summary"]["num_target_records"],
        ]
        self.assertEqual(target_rows, sorted(target_rows))
        self.assertGreater(target_rows[-1], target_rows[0])
        self.assertIn("ours_target_boost_high_minus_classic_target_ndcg_delta", report["comparison"])


if __name__ == "__main__":
    unittest.main()
