"""Tests for scorer-backed alignment wrapper."""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from experiments.report_alignment_mode_comparison import export_alignment_mode_comparison_report
from wrappers import build_graph_inputs
from wrappers.scorer_backed_alignment_wrapper import compute_scorer_backed_alignment_scores


class ScorerBackedAlignmentWrapperTest(unittest.TestCase):
    """Verify scorer-backed alignment uses real graph-signal estimates."""

    def setUp(self) -> None:
        interactions = [
            {"user_id": "u1", "item_id": "target-item", "timestamp": 1},
            {"user_id": "u1", "item_id": "i2", "timestamp": 2},
            {"user_id": "u2", "item_id": "target-item", "timestamp": 3},
            {"user_id": "u2", "item_id": "i2", "timestamp": 4},
            {"user_id": "u3", "item_id": "target-item", "timestamp": 5},
            {"user_id": "u3", "item_id": "i3", "timestamp": 6},
            {"user_id": "u4", "item_id": "i2", "timestamp": 7},
            {"user_id": "u4", "item_id": "i4", "timestamp": 8},
        ]
        self.graph_inputs = build_graph_inputs(interactions=interactions, config=None)
        self.objective_plan = {
            "target_item": "target-item",
            "anchor_rows": [
                {"anchor_id": "i2", "source_anchor": "i2"},
                {"anchor_id": "i3", "source_anchor": "i3"},
            ],
            "preferred_items": ["i2", "i3"],
            "budget_plan": [
                {"source_anchor": "i2", "allocated_budget": 2, "temporal_score": 0.8},
                {"source_anchor": "i3", "allocated_budget": 1, "temporal_score": 0.3},
            ],
        }
        self.bridge_candidates = [
            {"node_id": "i2", "source_anchor": "i2", "bridge_score": 0.9, "structural_score": 0.8},
            {"node_id": "i3", "source_anchor": "i3", "bridge_score": 0.4, "structural_score": 0.5},
        ]
        self.timing_allocations = [
            {"node_id": "i2", "source_anchor": "i2", "temporal_score": 0.8, "allocated_budget": 2},
            {"node_id": "i3", "source_anchor": "i3", "temporal_score": 0.3, "allocated_budget": 1},
        ]

    def test_scorer_backed_outputs_required_signal_breakdown(self) -> None:
        rows = compute_scorer_backed_alignment_scores(
            graph_inputs=self.graph_inputs,
            objective_plan=self.objective_plan,
            bridge_candidates=self.bridge_candidates,
            timing_allocations=self.timing_allocations,
            config=None,
        )

        self.assertTrue(rows)
        self.assertEqual(rows[0]["score_source"], "scorer_backed_graph_estimator_v1")
        breakdown = rows[0]["score_breakdown"]
        self.assertIn("logit_lift_estimate", breakdown)
        self.assertIn("embedding_proximity_estimate", breakdown)
        self.assertIn("local_graph_influence_estimate", breakdown)
        self.assertIn("context_prior", breakdown)

    def test_scorer_backed_prefers_stronger_target_anchor_pair(self) -> None:
        rows = compute_scorer_backed_alignment_scores(
            graph_inputs=self.graph_inputs,
            objective_plan=self.objective_plan,
            bridge_candidates=self.bridge_candidates,
            timing_allocations=self.timing_allocations,
            config=None,
        )

        self.assertEqual(rows[0]["anchor_item"], "i2")
        self.assertGreater(float(rows[0]["alignment_score"]), float(rows[1]["alignment_score"]))

    def test_scorer_backed_weights_are_normalized(self) -> None:
        rows = compute_scorer_backed_alignment_scores(
            graph_inputs=self.graph_inputs,
            objective_plan=self.objective_plan,
            bridge_candidates=self.bridge_candidates,
            timing_allocations=self.timing_allocations,
            config={
                "scorer_backed_logit_weight": 2.0,
                "scorer_backed_embedding_weight": 1.0,
                "scorer_backed_influence_weight": 1.0,
                "scorer_backed_context_weight": 0.0,
            },
        )

        weights = rows[0]["score_breakdown"]["weights"]
        self.assertAlmostEqual(sum(float(value) for value in weights.values()), 1.0, places=5)

    def test_alignment_mode_comparison_report_exports(self) -> None:
        with TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "alignment_mode_comparison.json"
            manifest = export_alignment_mode_comparison_report(output_path=output_path)
            self.assertTrue(output_path.exists())
            self.assertEqual(manifest["report_name"], "alignment_mode_comparison")
            self.assertEqual(manifest["scorer_backed_score_source"], ["scorer_backed_graph_estimator_v1"])


if __name__ == "__main__":
    unittest.main()
