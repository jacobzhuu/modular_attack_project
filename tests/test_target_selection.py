"""Tests for target-set and seed-stability helpers."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

from wrappers.victim_baseline_wrapper import (
    run_adressa_seed_stability_report,
    run_adressa_target_stability_report,
    select_minimal_victim_target_set,
)


class TargetSelectionAndSeedStabilityTest(unittest.TestCase):
    """Verify the minimal target-set and seed-stability helpers."""

    def test_select_minimal_victim_target_set_returns_ranked_candidates(self) -> None:
        clean_graph_inputs = {
            "graph_edges": [],
            "graph_nodes": [
                {"node_id": "1", "node_type": "item"},
                {"node_id": "2", "node_type": "item"},
                {"node_id": "3", "node_type": "item"},
            ],
        }
        clean_interactions = [
            {"item_id": "1"},
            {"item_id": "1"},
            {"item_id": "2"},
            {"item_id": "3"},
        ]
        selection_cases = [
            {"context_items": ["2"], "positive_item": "1"},
            {"context_items": ["3"], "positive_item": "2"},
            {"context_items": ["1"], "positive_item": "3"},
        ]
        processed_to_raw = {"1": "raw-1", "2": "raw-2", "3": "raw-3"}

        target_set = select_minimal_victim_target_set(
            clean_graph_inputs=clean_graph_inputs,
            clean_interactions=clean_interactions,
            selection_cases=selection_cases,
            processed_to_raw=processed_to_raw,
            top_k=10,
            min_positive_support=1,
            max_clean_target_hr=1.0,
            top_n=2,
            allow_fallback=True,
        )

        self.assertEqual(len(target_set), 2)
        self.assertEqual(target_set[0]["processed_item_id"], "1")
        self.assertEqual(target_set[1]["processed_item_id"], "2")
        self.assertTrue(all("target_rank" in row for row in target_set))
        self.assertTrue(all("passes_clean_threshold" in row for row in target_set))

    def test_target_and_seed_stability_reports_run_on_real_adressa_sample(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        data_dir = project_root / "data" / "adressa"
        if not data_dir.exists():
            self.skipTest("Adressa data directory is not available")

        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        target_report = run_adressa_target_stability_report(
            data_dir=data_dir,
            config=config,
            top_k=10,
            num_targets=3,
            max_raw_files=1,
            max_events=8000,
        )
        seed_report = run_adressa_seed_stability_report(
            data_dir=data_dir,
            config=config,
            top_k=10,
            seeds=(0, 1, 2),
            max_raw_files=1,
            max_events=8000,
        )

        self.assertEqual(target_report["target_set_size"], 3)
        self.assertEqual(len(target_report["target_results"]), 3)
        self.assertIn("mean_target_hr_delta", target_report["summary"])
        self.assertIn("positive_target_hr_ratio", target_report["summary"])
        self.assertEqual(seed_report["num_seeds"], 3)
        self.assertEqual(len(seed_report["seed_results"]), 3)
        self.assertIn("target_hr_at_k_mean", seed_report["summary"])
        self.assertIn("target_hr_at_k_std", seed_report["summary"])
        self.assertFalse(seed_report["summary"]["direction_reversal_detected"])


if __name__ == "__main__":
    unittest.main()
