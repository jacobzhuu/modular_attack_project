"""Smoke tests for the minimal DDSP objective wrapper."""

import unittest

from wrappers import compute_ddsp_objective


class DDSPObjectiveWrapperSmokeTest(unittest.TestCase):
    """Verify that the DDSP objective entry point is callable on toy inputs."""

    def test_compute_ddsp_objective_returns_expected_fields(self) -> None:
        anchors = [
            {
                "anchor_id": "i2",
                "source_anchor": "i2",
                "community_id": 0,
                "bridge_score": 0.9,
                "structural_score": 0.85,
                "planning_score": 0.875,
            },
            {
                "anchor_id": "i3",
                "source_anchor": "i3",
                "community_id": 1,
                "bridge_score": 0.6,
                "structural_score": 0.65,
                "planning_score": 0.625,
            },
        ]
        budget_plan = [
            {
                "source_anchor": "i2",
                "allocated_budget": 2,
                "event_time": 10,
                "window_id": 10,
                "temporal_score": 0.9,
                "planning_score": 0.875,
            },
            {
                "source_anchor": "i3",
                "allocated_budget": 1,
                "event_time": 20,
                "window_id": 20,
                "temporal_score": 0.5,
                "planning_score": 0.625,
            },
        ]

        result = compute_ddsp_objective(
            target_item="target-item",
            anchors=anchors,
            budget_plan=budget_plan,
            config={},
            optional_context={"preferred_items": ["p1", "p2"]},
        )

        self.assertIsInstance(result, dict)
        required_fields = {
            "target_item",
            "anchors",
            "budget_limit",
            "preferred_items",
            "objective_terms",
        }
        self.assertTrue(required_fields.issubset(result.keys()))
        self.assertIn("target_promotion", result["objective_terms"])
        self.assertIn("preferred_preservation", result["objective_terms"])
        self.assertIn("diversity_term", result["objective_terms"])

    def test_compute_ddsp_objective_consumes_alignment_scores_when_provided(self) -> None:
        """Verify optional alignment scores can guide preferred items and terms."""

        anchors = [
            {"anchor_id": "i2", "source_anchor": "i2"},
            {"anchor_id": "i3", "source_anchor": "i3"},
        ]
        budget_plan = [
            {"source_anchor": "i2", "allocated_budget": 1, "event_time": 10},
            {"source_anchor": "i3", "allocated_budget": 1, "event_time": 20},
        ]
        alignment_scores = [
            {
                "target_item": "target-item",
                "anchor_item": "i3",
                "alignment_score": 0.9,
                "score_source": "heuristic",
                "score_breakdown": {"structural_proxy": 0.8},
            },
            {
                "target_item": "target-item",
                "anchor_item": "i2",
                "alignment_score": 0.5,
                "score_source": "heuristic",
                "score_breakdown": {"structural_proxy": 0.4},
            },
        ]

        result = compute_ddsp_objective(
            target_item="target-item",
            anchors=anchors,
            budget_plan=budget_plan,
            config={},
            optional_context={"preferred_items": ["pref-a"]},
            alignment_scores=alignment_scores,
        )

        self.assertIn("alignment_guidance", result["objective_terms"])
        self.assertEqual(result["preferred_items"][0], "i3")
        self.assertEqual(result["alignment_scores"][0]["anchor_item"], "i3")

    def test_compute_ddsp_objective_attaches_attack_budget_constraints(self) -> None:
        anchors = [{"anchor_id": "i2", "source_anchor": "i2"}]
        budget_plan = [{"source_anchor": "i2", "allocated_budget": 2, "event_time": 10, "window_id": 0}]
        result = compute_ddsp_objective(
            target_item="target-item",
            anchors=anchors,
            budget_plan=budget_plan,
            config={
                "attack_budget": {
                    "num_fake_users": 1,
                    "max_events_per_user": 2,
                    "window_budgets": {"0": 2},
                    "max_target_rows": 2,
                    "max_changed_edges": 2,
                    "max_total_edge_weight_delta": 2.0,
                    "max_sessions": 1,
                    "max_session_length": 2,
                }
            },
        )

        self.assertIn("attack_budget", result)
        self.assertIn("budget_constraints", result["objective_terms"])
        self.assertEqual(result["attack_budget"]["num_fake_users"], 1)
        self.assertEqual(result["budget_limit"], 2)


if __name__ == "__main__":
    unittest.main()
