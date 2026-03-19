"""Tests for the first-victim diverse-support artifact family."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from experiments.report_first_victim_diverse_support import export_first_victim_diverse_support_artifacts
from wrappers.baseline_attack_wrapper import run_adressa_first_victim_diverse_support_ours_only_report


class FirstVictimDiverseSupportTest(unittest.TestCase):
    """Verify the diverse-support report remains callable and isolated from frozen assets."""

    def test_ours_only_report_runs_on_small_sample(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        data_dir = project_root / "data" / "adressa"
        if not data_dir.exists():
            self.skipTest("Adressa data directory is not available")

        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        report = run_adressa_first_victim_diverse_support_ours_only_report(
            data_dir=data_dir,
            config=config,
            top_k=10,
            num_targets=3,
            main_budget_point=2,
            supplementary_budget_point=3,
            random_seeds=(0, 1),
            max_raw_files=1,
            max_events=8000,
        )

        self.assertEqual(report["default_ours_method_key"], "ours_target_boost_low")
        self.assertEqual(report["candidate_method_key"], "ours_diverse_support_low")
        self.assertIn("replacement_gate", report)
        self.assertIn("ours_only_table", report["budget_reports"]["2"])
        budget2_methods = {row["method_key"] for row in report["budget_reports"]["2"]["method_results"]}
        self.assertEqual(budget2_methods, {"ours_target_boost_low", "ours_diverse_support_low"})

    def test_export_artifacts_writes_new_namespace_only(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        data_dir = project_root / "data" / "adressa"
        if not data_dir.exists():
            self.skipTest("Adressa data directory is not available")

        with tempfile.TemporaryDirectory() as tmp_dir:
            output_dir = Path(tmp_dir) / "first_victim_diverse_support"
            manifest = export_first_victim_diverse_support_artifacts(
                project_root=project_root,
                main_budget_point=2,
                supplementary_budget_point=3,
                max_raw_files=1,
                max_events=8000,
                output_dir=output_dir,
                skip_expanded_comparison=True,
            )

            ours_only_dir = output_dir / "ours_only"
            expected = {
                "first_victim_diverse_support_ours_only_bundle.json",
                "first_victim_diverse_support_ours_only_manifest.json",
                "first_victim_diverse_support_replacement_gate.json",
                "first_victim_diverse_support_ours_only_main_table_budget2.csv",
                "first_victim_diverse_support_ours_only_realized_budget_budget2.csv",
                "first_victim_diverse_support_ours_only_target_rows_budget2.csv",
                "first_victim_diverse_support_ours_only_sequence_stats_budget2.csv",
                "first_victim_diverse_support_ours_only_ours_only_table_budget2.csv",
                "first_victim_diverse_support_summary.csv",
                "first_victim_diverse_support_summary.json",
                "first_victim_diverse_support_summary.md",
                "first_victim_diverse_support_summary_manifest.json",
            }
            self.assertTrue(expected.issubset({path.name for path in ours_only_dir.iterdir()}))
            self.assertFalse(manifest["expanded_comparison_generated"])


if __name__ == "__main__":
    unittest.main()
