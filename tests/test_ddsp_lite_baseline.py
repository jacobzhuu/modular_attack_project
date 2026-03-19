"""Tests for the DDSP-lite / sequence-only diagnosis baseline."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

from wrappers.baseline_attack_wrapper import run_adressa_ddsp_lite_diagnosis_report


class DdspliteBaselineTest(unittest.TestCase):
    """Verify DDSP-lite remains callable under the frozen Adressa setting."""

    def test_ddsp_lite_diagnosis_runs(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        data_dir = project_root / "data" / "adressa"
        if not data_dir.exists():
            self.skipTest("Adressa data directory is not available")

        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        report = run_adressa_ddsp_lite_diagnosis_report(
            data_dir=data_dir,
            config=config,
            top_k=10,
            num_targets=3,
            budget_point=3,
            max_raw_files=1,
            max_events=8000,
        )

        methods = {row["method_key"]: row for row in report["method_results"]}
        self.assertTrue({"ours", "ddsp_lite", "classic_covis"}.issubset(methods.keys()))
        self.assertEqual(int(methods["ddsp_lite"]["summary"]["max_dropped_injected_records"]), 0)
        self.assertIn("ddsp_lite_minus_ours_target_ndcg_delta", report["comparison"])
        self.assertIn("delta_target_ndcg_at_10", methods["ddsp_lite"]["summary"])


if __name__ == "__main__":
    unittest.main()
