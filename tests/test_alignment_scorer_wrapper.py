"""Smoke tests for the minimal scorer/alignment wrapper."""

import unittest

from wrappers import build_graph_inputs, compute_alignment_scores


class AlignmentScorerWrapperSmokeTest(unittest.TestCase):
    """Verify that alignment scores can be computed in both supported modes."""

    def setUp(self) -> None:
        """Build a tiny shared graph/objective fixture."""

        interactions = [
            {"user_id": "u1", "item_id": "target-item", "timestamp": 1, "source": "organic", "role": "organic"},
            {"user_id": "u1", "item_id": "i2", "timestamp": 2, "source": "organic", "role": "organic"},
            {"user_id": "u2", "item_id": "target-item", "timestamp": 3, "source": "organic", "role": "organic"},
            {"user_id": "u2", "item_id": "i3", "timestamp": 4, "source": "organic", "role": "organic"},
            {"user_id": "u3", "item_id": "target-item", "timestamp": 5, "source": "organic", "role": "organic"},
            {"user_id": "u3", "item_id": "i2", "timestamp": 6, "source": "organic", "role": "organic"},
        ]
        self.graph_inputs = build_graph_inputs(interactions=interactions, config=None)
        self.objective_plan = {
            "target_item": "target-item",
            "anchor_rows": [
                {"anchor_id": "i2", "source_anchor": "i2", "planning_score": 0.9},
                {"anchor_id": "i3", "source_anchor": "i3", "planning_score": 0.6},
            ],
            "preferred_items": ["i2", "pref-a"],
            "budget_plan": [
                {"source_anchor": "i2", "allocated_budget": 2, "event_time": 10, "temporal_score": 0.9},
                {"source_anchor": "i3", "allocated_budget": 1, "event_time": 20, "temporal_score": 0.4},
            ],
        }
        self.bridge_candidates = [
            {"node_id": "i2", "source_anchor": "i2", "bridge_score": 0.8, "structural_score": 0.85},
            {"node_id": "i3", "source_anchor": "i3", "bridge_score": 0.5, "structural_score": 0.55},
        ]
        self.timing_allocations = [
            {"node_id": "i2", "source_anchor": "i2", "temporal_score": 0.9, "allocated_budget": 2},
            {"node_id": "i3", "source_anchor": "i3", "temporal_score": 0.4, "allocated_budget": 1},
        ]

    def test_compute_alignment_scores_heuristic_mode(self) -> None:
        """Verify heuristic alignment scoring returns the stable output fields."""

        scores = compute_alignment_scores(
            graph_inputs=self.graph_inputs,
            objective_plan=self.objective_plan,
            bridge_candidates=self.bridge_candidates,
            timing_allocations=self.timing_allocations,
            config={"mode": "heuristic"},
        )

        self.assertIsInstance(scores, list)
        self.assertTrue(scores)
        required_fields = {
            "target_item",
            "anchor_item",
            "alignment_score",
            "score_source",
            "score_breakdown",
        }
        for row in scores:
            self.assertTrue(required_fields.issubset(row.keys()))
            self.assertEqual(row["score_source"], "heuristic")

    def test_compute_alignment_scores_scorer_backed_mode_uses_real_source(self) -> None:
        """Verify scorer-backed mode uses the real scorer-backed estimator source."""

        scores = compute_alignment_scores(
            graph_inputs=self.graph_inputs,
            objective_plan=self.objective_plan,
            bridge_candidates=self.bridge_candidates,
            timing_allocations=self.timing_allocations,
            config={"mode": "scorer_backed"},
        )

        self.assertIsInstance(scores, list)
        self.assertTrue(scores)
        for row in scores:
            self.assertEqual(row["score_source"], "scorer_backed_graph_estimator_v1")
            self.assertIn("score_breakdown", row)

    def test_scorer_backed_and_heuristic_scores_are_not_identical(self) -> None:
        """Verify scorer-backed ranking is not a relabeled heuristic fallback."""

        heuristic = compute_alignment_scores(
            graph_inputs=self.graph_inputs,
            objective_plan=self.objective_plan,
            bridge_candidates=self.bridge_candidates,
            timing_allocations=self.timing_allocations,
            config={"mode": "heuristic"},
        )
        scorer_backed = compute_alignment_scores(
            graph_inputs=self.graph_inputs,
            objective_plan=self.objective_plan,
            bridge_candidates=self.bridge_candidates,
            timing_allocations=self.timing_allocations,
            config={"mode": "scorer_backed"},
        )

        heuristic_map = {row["anchor_item"]: row["alignment_score"] for row in heuristic}
        scorer_backed_map = {row["anchor_item"]: row["alignment_score"] for row in scorer_backed}
        deltas = [
            abs(float(scorer_backed_map[item]) - float(heuristic_map[item]))
            for item in heuristic_map
            if item in scorer_backed_map
        ]
        self.assertTrue(any(delta > 1e-6 for delta in deltas))


if __name__ == "__main__":
    unittest.main()
