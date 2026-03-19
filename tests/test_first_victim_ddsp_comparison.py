"""Tests for the first-victim DDSP comparison block."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from experiments.report_first_victim_ddsp_comparison import export_first_victim_ddsp_comparison_artifacts
from wrappers.baseline_attack_wrapper import run_adressa_first_victim_ddsp_comparison_report


class FirstVictimDdspComparisonTest(unittest.TestCase):
    """Verify the frozen first-victim DDSP comparison report stays callable."""

    def test_first_victim_ddsp_report_runs_on_small_sample(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        data_dir = project_root / "data" / "adressa"
        if not data_dir.exists():
            self.skipTest("Adressa data directory is not available")

        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        report = run_adressa_first_victim_ddsp_comparison_report(
            data_dir=data_dir,
            config=config,
            top_k=10,
            num_targets=3,
            main_budget_point=2,
            supplementary_budget_point=3,
            random_seeds=(0, 1),
            include_ddsp_lite=True,
            include_ddsp_greedy=True,
            max_raw_files=1,
            max_events=8000,
        )

        self.assertEqual(report["default_ours_method_key"], "ours_target_boost_low")
        self.assertIn("runtime_provenance", report)
        self.assertFalse(report["official_full_ddsp_evidence"])
        self.assertIn("fairness_checks", report)
        self.assertIn("deviation_notes", report)
        main_report = report["budget_reports"]["2"]
        methods = {row["method_key"] for row in main_report["method_results"]}
        self.assertTrue(
            {
                "clean",
                "classic_covis",
                "ddsp_lite",
                "ddsp_full_beam",
                "ddsp_full_greedy",
                "ours_target_boost_low",
                "ours_target_boost_high",
            }.issubset(methods)
        )
        ddsp_beam = next(row for row in main_report["method_results"] if row["method_key"] == "ddsp_full_beam")
        self.assertEqual(ddsp_beam["seed_count"], 2)
        self.assertTrue(main_report["target_rows_table"])
        self.assertTrue(main_report["sequence_stats_table"])

    def test_export_first_victim_ddsp_artifacts_writes_expected_files(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        data_dir = project_root / "data" / "adressa"
        if not data_dir.exists():
            self.skipTest("Adressa data directory is not available")

        with tempfile.TemporaryDirectory() as tmp_dir:
            output_dir = Path(tmp_dir) / "first_victim_ddsp_comparison"
            manifest = export_first_victim_ddsp_comparison_artifacts(
                project_root=project_root,
                main_budget_point=2,
                supplementary_budget_point=3,
                max_raw_files=1,
                max_events=8000,
                output_dir=output_dir,
                runtime_mode="approximation",
                probe_local_runtime_candidates=False,
            )

            expected = {
                "first_victim_ddsp_bundle.json",
                "first_victim_ddsp_manifest.json",
                "first_victim_ddsp_runtime_provenance.json",
                "first_victim_ddsp_main_table_budget2.csv",
                "first_victim_ddsp_realized_budget_budget2.csv",
                "first_victim_ddsp_target_rows_budget2.csv",
                "first_victim_ddsp_sequence_stats_budget2.csv",
                "first_victim_ddsp_main_table_budget3.csv",
                "first_victim_ddsp_realized_budget_budget3.csv",
                "first_victim_ddsp_target_rows_budget3.csv",
                "first_victim_ddsp_sequence_stats_budget3.csv",
            }
            self.assertTrue(expected.issubset({path.name for path in output_dir.iterdir()}))
            self.assertEqual(manifest["main_budget_point"], 2)
            self.assertEqual(manifest["supplementary_budget_point"], 3)
            self.assertEqual(manifest["runtime_mode"], "approximation_smoke")
            self.assertFalse(manifest["official_full_ddsp_evidence"])
            self.assertFalse(manifest["paper_ready_summary_generated"])


if __name__ == "__main__":
    unittest.main()
