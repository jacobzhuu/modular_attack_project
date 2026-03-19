"""Tests for the repaired baseline comparison on frozen Adressa settings."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

from experiments.report_baseline_comparison_repaired import export_repaired_baseline_comparison_artifacts
from wrappers.baseline_attack_wrapper import run_adressa_repaired_baseline_comparison_report


class RepairedBaselineComparisonTest(unittest.TestCase):
    """Verify the repaired comparison uses boost-low as the default Ours."""

    def test_repaired_baseline_comparison_report_runs_on_small_sample(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        data_dir = project_root / "data" / "adressa"
        if not data_dir.exists():
            self.skipTest("Adressa data directory is not available")

        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        report = run_adressa_repaired_baseline_comparison_report(
            data_dir=data_dir,
            config=config,
            top_k=10,
            num_targets=3,
            main_budget_point=2,
            supplementary_budget_point=3,
            random_seeds=(0, 1, 2),
            include_upper_bound=True,
            max_raw_files=1,
            max_events=8000,
        )

        self.assertEqual(report["default_ours_method_key"], "ours_target_boost_low")
        self.assertEqual(report["main_budget_point"], 2)
        self.assertEqual(report["supplementary_budget_point"], 3)
        main_report = report["budget_reports"]["2"]
        supplementary_report = report["budget_reports"]["3"]
        main_methods = {row["method_key"] for row in main_report["method_results"]}
        self.assertTrue(
            {
                "clean",
                "ours_target_boost_low",
                "random",
                "popularity_anchor",
                "classic_covis",
                "ours_target_boost_high",
            }.issubset(main_methods)
        )
        self.assertEqual(main_report["budget_point"], 2)
        self.assertEqual(supplementary_report["budget_point"], 3)
        self.assertIn("default_ours_method_label", main_report["comparison_summary"])

    def test_export_repaired_baseline_comparison_artifacts_writes_dual_budget_tables(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        data_dir = project_root / "data" / "adressa"
        if not data_dir.exists():
            self.skipTest("Adressa data directory is not available")

        manifest = export_repaired_baseline_comparison_artifacts(
            project_root=project_root,
            main_budget_point=2,
            supplementary_budget_point=3,
            max_raw_files=1,
            max_events=8000,
        )

        output_dir = project_root / "artifacts" / "baseline_comparison_repaired"
        self.assertTrue((output_dir / "repaired_baseline_comparison_bundle.json").exists())
        self.assertTrue((output_dir / "repaired_baseline_main_table_budget2.csv").exists())
        self.assertTrue((output_dir / "repaired_baseline_main_table_budget3.csv").exists())
        self.assertEqual(manifest["main_budget_point"], 2)
        self.assertEqual(manifest["supplementary_budget_point"], 3)


if __name__ == "__main__":
    unittest.main()
