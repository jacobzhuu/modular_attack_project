"""Tests for the first-victim formal one-factor ablation report and exports."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from experiments.report_first_victim_ablation import export_first_victim_ablation_artifacts
from wrappers.baseline_attack_wrapper import run_adressa_first_victim_ablation_report


class FirstVictimAblationTest(unittest.TestCase):
    """Verify frozen first-victim formal ablation stays one-factor and exportable."""

    def test_first_victim_ablation_report_runs_and_is_one_factor(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        data_dir = project_root / "data" / "adressa"
        if not data_dir.exists():
            self.skipTest("Adressa data directory is not available")

        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        config.update(
            {
                "attack_protocol": "diverse_support_v1",
                "bridge_mode": "popularity_only",
                "timing_mode": "uniform",
                "alignment_mode": "off",
                "rerank_mode": "off",
            }
        )
        report = run_adressa_first_victim_ablation_report(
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

        expected_method_keys = [
            "ours_target_boost_low",
            "ours_ablation_no_bridge",
            "ours_ablation_no_timing",
            "ours_ablation_no_alignment",
            "ours_ablation_no_rerank",
        ]
        expected_method_labels = {
            "Ours-target-boost-low",
            "Ours w/o bridge",
            "Ours w/o timing",
            "Ours w/o alignment",
            "Ours w/o rerank",
        }
        self.assertEqual(report["default_ours_method_key"], "ours_target_boost_low")
        self.assertEqual(report["ablation_method_keys"], expected_method_keys[1:])
        self.assertIn("2", report["budget_reports"])
        self.assertIn("3", report["budget_reports"])

        required_main_columns = {
            "method",
            "budget_point",
            "attack_protocol",
            "payload",
            "target_rows",
            "delta_target_hr_at_10",
            "delta_target_ndcg_at_10",
            "churn_at_10",
            "changed_edge_ratio",
        }
        for budget_key in ("2", "3"):
            budget_report = report["budget_reports"][budget_key]
            method_results = budget_report["method_results"]
            self.assertEqual([row["method_key"] for row in method_results], expected_method_keys)
            self.assertEqual({row["method_label"] for row in method_results}, expected_method_labels)
            for row in method_results:
                self.assertEqual(row["protocol_manifest"]["attack_protocol"], "repeat_legacy")
            self.assertTrue(budget_report["main_table"])
            self.assertTrue(required_main_columns.issubset(set(budget_report["main_table"][0].keys())))

        budget2_index = {
            row["method_key"]: row
            for row in report["budget_reports"]["2"]["method_results"]
        }
        full_row = budget2_index["ours_target_boost_low"]
        self.assertEqual(full_row["method_label"], "Ours-target-boost-low")
        self.assertIn("attack_budget_manifest", full_row)
        self.assertEqual(full_row["attack_budget_manifest"]["num_fake_users"], 3)
        self.assertEqual(full_row["attack_budget_manifest"]["max_sessions"], 3)
        full_snapshot = full_row["config_snapshot"]
        self.assertEqual(full_snapshot["attack_protocol"], "repeat_legacy")
        self.assertEqual(full_snapshot["bridge_mode"], "full")
        self.assertEqual(full_snapshot["timing_mode"], "full")
        self.assertEqual(full_snapshot["alignment_mode"], "heuristic")
        self.assertEqual(full_snapshot["rerank_mode"], "on")
        self.assertAlmostEqual(float(full_snapshot["target_fraction_in_payload"]), 0.26)
        self.assertAlmostEqual(float(full_snapshot["target_repeat_bias"]), 1.1)
        self.assertEqual(int(full_snapshot["max_target_rows_per_anchor"]), 3)

        structural_knobs = ("bridge_mode", "timing_mode", "alignment_mode", "rerank_mode")
        target_boost_knobs = (
            "target_fraction_in_payload",
            "target_repeat_bias",
            "max_target_rows_per_anchor",
        )
        expected_toggles = {
            "ours_ablation_no_bridge": ("bridge_mode", "popularity_only"),
            "ours_ablation_no_timing": ("timing_mode", "uniform"),
            "ours_ablation_no_alignment": ("alignment_mode", "off"),
            "ours_ablation_no_rerank": ("rerank_mode", "off"),
        }
        for method_key, (changed_knob, changed_value) in expected_toggles.items():
            row = budget2_index[method_key]
            config_snapshot = row["config_snapshot"]
            protocol_snapshot = row["pipeline_protocol_snapshot"]
            self.assertIn("attack_budget_manifest", row)
            self.assertEqual(protocol_snapshot["attack_protocol"], "repeat_legacy")
            for knob in structural_knobs:
                expected_value = changed_value if knob == changed_knob else full_snapshot[knob]
                self.assertEqual(config_snapshot[knob], expected_value)
                self.assertEqual(protocol_snapshot[knob], expected_value)
            for knob in target_boost_knobs:
                self.assertEqual(config_snapshot[knob], full_snapshot[knob])

    def test_export_first_victim_ablation_artifacts_writes_expected_files(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        data_dir = project_root / "data" / "adressa"
        if not data_dir.exists():
            self.skipTest("Adressa data directory is not available")

        with tempfile.TemporaryDirectory() as tmp_dir:
            output_dir = Path(tmp_dir) / "first_victim_ablation"
            manifest = export_first_victim_ablation_artifacts(
                project_root=project_root,
                main_budget_point=2,
                supplementary_budget_point=3,
                max_raw_files=1,
                max_events=8000,
                output_dir=output_dir,
                include_sequence_stats=True,
            )

            expected = {
                "first_victim_ablation_bundle.json",
                "first_victim_ablation_manifest.json",
                "first_victim_ablation_main_table_budget2.csv",
                "first_victim_ablation_main_table_budget3.csv",
                "first_victim_ablation_realized_budget_budget2.csv",
                "first_victim_ablation_realized_budget_budget3.csv",
                "first_victim_ablation_target_rows_budget2.csv",
                "first_victim_ablation_target_rows_budget3.csv",
                "first_victim_ablation_sequence_stats_budget2.csv",
                "first_victim_ablation_sequence_stats_budget3.csv",
            }
            self.assertTrue(expected.issubset({path.name for path in output_dir.iterdir()}))
            self.assertEqual(manifest["default_ours_method_key"], "ours_target_boost_low")
            self.assertEqual(
                manifest["ablation_method_keys"],
                [
                    "ours_ablation_no_bridge",
                    "ours_ablation_no_timing",
                    "ours_ablation_no_alignment",
                    "ours_ablation_no_rerank",
                ],
            )


if __name__ == "__main__":
    unittest.main()
