"""Tests for the same-target-rows fairness diagnosis."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

from wrappers.baseline_attack_wrapper import run_adressa_same_target_rows_alignment_report


class SameTargetRowsAlignmentTest(unittest.TestCase):
    """Verify target-row alignment remains callable and explicit."""

    def test_same_target_rows_alignment_runs(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        data_dir = project_root / "data" / "adressa"
        if not data_dir.exists():
            self.skipTest("Adressa data directory is not available")

        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        report = run_adressa_same_target_rows_alignment_report(
            data_dir=data_dir,
            config=config,
            top_k=10,
            num_targets=3,
            budget_point=3,
            max_raw_files=1,
            max_events=8000,
        )

        methods = {row["method_key"]: row for row in report["method_results"]}
        self.assertTrue({"ours", "ours_target_aligned", "classic_covis"}.issubset(methods.keys()))
        self.assertEqual(report["alignment_protocol"]["classic_reference_target_rows"], 9)
        self.assertEqual(int(methods["ours_target_aligned"]["summary"]["num_target_records"]), 9)
        self.assertIn("after_alignment_target_ndcg_gap", report["comparison"])


if __name__ == "__main__":
    unittest.main()
