"""Tests for the Phase-5 production attack pipeline."""

from __future__ import annotations

import pickle
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.report_production_attack_smoke import export_production_attack_smoke
from interfaces.pipeline_interface import run_attack_pipeline
from pipelines.production_attack_pipeline import run_production_attack_pipeline


class ProductionAttackPipelineTest(unittest.TestCase):
    """Verify production pipeline path and exports are available."""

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

    def test_run_production_attack_pipeline_returns_required_outputs(self) -> None:
        result = run_production_attack_pipeline(
            base_interactions=self.base_interactions,
            target_item="4",
            config={"max_anchors": 2, "total_budget": 4, "top_k": 2},
            runtime_manifest=None,
            evaluation_cases=self.evaluation_cases,
            candidate_universe=self.candidate_universe,
        )

        required_fields = {
            "pipeline_name",
            "pipeline_mode",
            "structure_profile",
            "timing_plan",
            "payload_manifest",
            "incremental_graph_asset_update",
            "victim_inference",
            "topology_budget",
            "attack_result",
            "protocol_manifest",
        }
        self.assertTrue(required_fields.issubset(result.keys()))
        self.assertEqual(result["pipeline_name"], "production_attack_pipeline")
        self.assertEqual(result["pipeline_mode"], "production")
        self.assertEqual(result["protocol_manifest"]["alignment_mode"], "scorer_backed")
        self.assertTrue(result["protocol_manifest"]["session_aware_payload"])
        self.assertIn("window_budget_table", result["topology_budget"])
        self.assertIn("scoring_manifest", result["victim_inference"])

    def test_run_production_attack_pipeline_can_use_direct_runtime(self) -> None:
        with TemporaryDirectory() as temp_dir:
            checkpoint_path = Path(temp_dir) / "GLORY_MINDsmall_default_auc0.95.pth"
            with checkpoint_path.open("wb") as handle:
                pickle.dump(
                    {
                        "item_embeddings": {idx: [1.0, 0.0] for idx in range(1, 33)},
                        "item_bias": {idx: 0.1 for idx in range(1, 33)},
                    },
                    handle,
                )
            runtime_manifest = {
                "ready_for_direct_victim_inference": True,
                "config_name": "small",
                "config": {"dataset": {"dataset_name": "MINDsmall"}},
                "selected_checkpoint": {"path": str(checkpoint_path), "dataset_hint": "MINDsmall"},
                "compatibility_report": {"compatible": True, "issues": []},
            }
            result = run_production_attack_pipeline(
                base_interactions=self.base_interactions,
                target_item="4",
                config={"max_anchors": 2, "total_budget": 4, "top_k": 2},
                runtime_manifest=runtime_manifest,
                evaluation_cases=self.evaluation_cases,
                candidate_universe=self.candidate_universe,
            )

        self.assertTrue(result["victim_inference"]["scoring_manifest"]["direct_runtime_used"])
        self.assertEqual(result["victim_inference"]["scoring_manifest"]["path_type"], "direct")

    def test_pipeline_interface_dispatches_minimal_and_production(self) -> None:
        production_result = run_attack_pipeline(
            base_interactions=self.base_interactions,
            target_item="4",
            config={"max_anchors": 2, "total_budget": 4, "top_k": 2},
            pipeline_mode="production",
            evaluation_cases=self.evaluation_cases,
            candidate_universe=self.candidate_universe,
        )
        minimal_result = run_attack_pipeline(
            base_interactions=self.base_interactions,
            target_item="4",
            config={"max_anchors": 2, "total_budget": 4, "top_k": 2},
            pipeline_mode="minimal",
        )

        self.assertEqual(production_result["pipeline_mode"], "production")
        self.assertIn("victim_inference", production_result)
        self.assertIn("graph_inputs", minimal_result)

    def test_export_production_attack_smoke_writes_expected_files(self) -> None:
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "production_attack"
            manifest = export_production_attack_smoke(output_dir=output_dir)
            expected = {
                "production_attack_smoke_bundle.json",
                "production_attack_smoke_manifest.json",
                "production_attack_smoke_topology_budget.csv",
                "production_attack_smoke_window_budget.csv",
            }
            existing = {path.name for path in output_dir.iterdir() if path.is_file()}
            self.assertTrue(expected.issubset(existing))
            self.assertEqual(manifest["report_name"], "production_attack_smoke")
            self.assertEqual(manifest["pipeline_mode"], "production")


if __name__ == "__main__":
    unittest.main()
