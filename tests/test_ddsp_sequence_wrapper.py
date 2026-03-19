"""Smoke tests for the minimal DDSP sequence-generation wrapper."""

import unittest

from wrappers import generate_ddsp_sequences


class DDSPSequenceWrapperSmokeTest(unittest.TestCase):
    """Verify that the DDSP sequence entry point is callable on toy inputs."""

    def test_generate_ddsp_sequences_returns_expected_fields(self) -> None:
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

        result = generate_ddsp_sequences(
            target_item="target-item",
            anchors=anchors,
            budget_plan=budget_plan,
            config={},
        )

        self.assertIsInstance(result, list)
        self.assertTrue(result)
        required_fields = {"sybil_id", "item_id", "event_time", "role", "source_anchor"}
        for row in result:
            self.assertTrue(required_fields.issubset(row.keys()))

    def test_generate_diverse_support_sequences_respects_support_budget(self) -> None:
        anchors = [
            {
                "anchor_id": "i2",
                "source_anchor": "i2",
                "planning_score": 0.9,
            },
            {
                "anchor_id": "i3",
                "source_anchor": "i3",
                "planning_score": 0.8,
            },
        ]
        budget_plan = [
            {"source_anchor": "i2", "allocated_budget": 1, "support_budget_per_anchor": 2, "event_time": 10, "window_id": 10},
            {"source_anchor": "i3", "allocated_budget": 1, "support_budget_per_anchor": 2, "event_time": 20, "window_id": 20},
        ]
        objective_plan = {
            "target_item": "target-item",
            "anchor_rows": anchors,
            "budget_plan": budget_plan,
            "preferred_items": ["aux-a", "aux-b", "aux-c", "aux-d"],
            "objective_terms": {
                "target_promotion": {"weight": 1.0},
                "preferred_preservation": {"weight": 0.5},
                "diversity_term": {"weight": 0.3},
            },
            "optional_context": {
                "anchor_neighbor_map": {"i2": ["aux-a", "aux-b"], "i3": ["aux-c", "aux-d"]},
                "target_context_items": ["ctx-a", "ctx-b"],
                "bridge_ranked_items": ["bridge-a", "bridge-b"],
            },
        }

        result = generate_ddsp_sequences(
            target_item="target-item",
            anchors=anchors,
            budget_plan=budget_plan,
            config={
                "attack_protocol": "diverse_support_v1",
                "support_budget_per_anchor": 2,
                "diverse_support_candidate_multiplier": 1,
                "skip_internal_rerank": True,
            },
            objective_plan=objective_plan,
        )

        episode_ids = {row["sybil_id"] for row in result}
        self.assertEqual(len(episode_ids), 4)
        self.assertTrue(all(row["attack_protocol"] == "diverse_support_v1" for row in result))
        self.assertTrue(all(row["episode_len"] == 3 for row in result))

    def test_generate_ddsp_sequences_can_attach_session_metadata(self) -> None:
        anchors = [{"anchor_id": "i2", "source_anchor": "i2"}]
        budget_plan = [{"source_anchor": "i2", "allocated_budget": 2, "event_time": 10, "window_id": 10}]

        result = generate_ddsp_sequences(
            target_item="target-item",
            anchors=anchors,
            budget_plan=budget_plan,
            config={"session_aware_generation": True, "max_session_length": 2, "skip_internal_rerank": True},
        )

        self.assertTrue(result)
        self.assertTrue(all("session_id" in row for row in result))
        self.assertTrue(all("event_index_in_session" in row for row in result))


if __name__ == "__main__":
    unittest.main()
