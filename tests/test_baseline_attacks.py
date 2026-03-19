"""Tests for frozen baseline attacks and comparison reporting on Adressa."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

from experiments.report_baseline_comparison import export_baseline_comparison_artifacts
from wrappers.baseline_attack_wrapper import run_adressa_baseline_comparison_report


class BaselineAttackComparisonTest(unittest.TestCase):
    """Verify baseline attacks remain callable and comparable to Ours."""

    def test_baseline_comparison_report_runs_on_real_adressa_sample(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        data_dir = project_root / "data" / "adressa"
        if not data_dir.exists():
            self.skipTest("Adressa data directory is not available")

        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        report = run_adressa_baseline_comparison_report(
            data_dir=data_dir,
            config=config,
            top_k=10,
            num_targets=3,
            budget_point=3,
            random_seeds=(0, 1, 2),
            max_raw_files=1,
            max_events=8000,
        )

        method_index = {row["method_key"]: row for row in report["method_results"]}
        self.assertEqual(report["budget_point"], 3)
        self.assertEqual(report["target_set_size"], 3)
        self.assertTrue({"clean", "ours", "random", "popularity_anchor", "classic_covis", "hia"}.issubset(method_index.keys()))
        for row in report["main_table"]:
            self.assertIn("payload", row)
            self.assertIn("target_rows", row)
            self.assertIn("edge_w_delta", row)
            self.assertIn("delta_target_ndcg_at_10", row)
            self.assertIn("churn_at_10", row)
            self.assertEqual(row["max_dropped_injected_records"], 0)

        random_row = method_index["random"]
        self.assertEqual(random_row["seed_count"], 3)
        self.assertIn("delta_target_ndcg_at_10_std", random_row["summary"])
        self.assertIn("payload_records_std", random_row["summary"])
        self.assertIn("best_method_by_target_ndcg", report["comparison_summary"])

    def test_export_baseline_comparison_artifacts_writes_tables(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        data_dir = project_root / "data" / "adressa"
        if not data_dir.exists():
            self.skipTest("Adressa data directory is not available")

        manifest = export_baseline_comparison_artifacts(
            project_root=project_root,
            budget_point=3,
            max_raw_files=1,
            max_events=8000,
        )

        output_dir = project_root / "artifacts" / "baseline_comparison"
        self.assertTrue((output_dir / "baseline_comparison_budget3.json").exists())
        self.assertTrue((output_dir / "baseline_main_table_budget3.csv").exists())
        self.assertTrue((output_dir / "baseline_realized_budget_budget3.csv").exists())
        self.assertTrue((output_dir / "baseline_strongest_target_budget3.csv").exists())
        self.assertEqual(manifest["budget_point"], 3)


if __name__ == "__main__":
    unittest.main()
