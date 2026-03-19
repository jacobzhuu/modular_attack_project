"""Tests for the Phase-7 optional iterative attack pipeline."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.report_iterative_attack_refresh_smoke import export_iterative_attack_refresh_smoke
from interfaces.pipeline_interface import run_attack_pipeline
from pipelines.iterative_attack_pipeline import run_iterative_attack_pipeline


class IterativeAttackPipelineTest(unittest.TestCase):
    """Verify optional multi-round attack and refresh orchestration."""

    def setUp(self) -> None:
        self.base_interactions = [
            {"user_id": "u1", "item_id": "1", "timestamp": 100, "source": "organic", "role": "organic"},
            {"user_id": "u1", "item_id": "2", "timestamp": 101, "source": "organic", "role": "organic"},
            {"user_id": "u2", "item_id": "2", "timestamp": 102, "source": "organic", "role": "organic"},
            {"user_id": "u2", "item_id": "3", "timestamp": 103, "source": "organic", "role": "organic"},
            {"user_id": "u3", "item_id": "1", "timestamp": 104, "source": "organic", "role": "organic"},
            {"user_id": "u3", "item_id": "3", "timestamp": 105, "source": "organic", "role": "organic"},
        ]
        self.evaluation_cases = [
            {"case_id": 0, "context_items": ["1", "2"], "positive_item": "4"},
            {"case_id": 1, "context_items": ["2", "3"], "positive_item": "4"},
        ]
        self.candidate_universe = ["1", "2", "3", "4"]

    def test_run_iterative_attack_pipeline_returns_round_outputs(self) -> None:
        result = run_iterative_attack_pipeline(
            base_interactions=self.base_interactions,
            target_item="4",
            config={
                "top_k": 2,
                "max_anchors": 2,
                "total_budget": 4,
                "num_rounds": 2,
                "budget_scale_per_round": [1.0, 1.25],
                "victim_refresh_mode": "metadata_only",
            },
            evaluation_cases=self.evaluation_cases,
            candidate_universe=self.candidate_universe,
        )

        self.assertEqual(result["pipeline_name"], "iterative_attack_pipeline")
        self.assertEqual(result["pipeline_mode"], "iterative_production")
        self.assertTrue(result["phase7_optional"])
        self.assertTrue(result["phase7_not_minimum_gate"])
        self.assertEqual(result["num_rounds"], 2)
        self.assertEqual(len(result["round_summaries"]), 2)
        self.assertEqual(len(result["round_results"]), 2)
        self.assertGreater(result["final_base_interaction_count"], len(self.base_interactions))
        self.assertEqual(result["round_summaries"][0]["round_index"], 1)
        self.assertEqual(result["round_summaries"][1]["round_index"], 2)
        self.assertGreater(result["round_summaries"][1]["input_interaction_count"], result["round_summaries"][0]["input_interaction_count"])
        self.assertEqual(result["victim_refresh_mode"], "metadata_only")
        self.assertEqual(len(result["victim_refresh_events"]), 1)

    def test_pipeline_interface_dispatches_iterative_mode(self) -> None:
        result = run_attack_pipeline(
            base_interactions=self.base_interactions,
            target_item="4",
            config={
                "top_k": 2,
                "max_anchors": 2,
                "total_budget": 4,
                "num_rounds": 2,
                "budget_scale_per_round": 1.0,
                "victim_refresh_mode": "none",
            },
            pipeline_mode="iterative",
            evaluation_cases=self.evaluation_cases,
            candidate_universe=self.candidate_universe,
        )
        self.assertEqual(result["pipeline_mode"], "iterative_production")
        self.assertEqual(result["num_rounds"], 2)

    def test_export_iterative_attack_refresh_smoke_writes_expected_files(self) -> None:
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "iterative_attack_refresh"
            manifest = export_iterative_attack_refresh_smoke(output_dir=output_dir)
            expected = {
                "iterative_attack_refresh_smoke_bundle.json",
                "iterative_attack_refresh_smoke_manifest.json",
                "iterative_attack_refresh_smoke_round_summary.csv",
                "iterative_attack_refresh_smoke_refresh_events.csv",
            }
            existing = {path.name for path in output_dir.iterdir() if path.is_file()}
            self.assertTrue(expected.issubset(existing))
            self.assertEqual(manifest["report_name"], "iterative_attack_refresh_smoke")
            self.assertEqual(manifest["pipeline_mode"], "iterative_production")


if __name__ == "__main__":
    unittest.main()
