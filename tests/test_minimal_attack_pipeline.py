"""Smoke tests for the heuristic-mode minimal attack pipeline."""

import unittest

from interfaces.attack_contracts import AttackBudget
from pipelines.minimal_attack_pipeline import run_minimal_attack_pipeline


class MinimalAttackPipelineSmokeTest(unittest.TestCase):
    """Verify that the heuristic pipeline runs end to end on toy inputs."""

    def test_run_minimal_attack_pipeline_returns_expected_fields(self) -> None:
        base_interactions = [
            {"user_id": "u1", "item_id": "i1", "timestamp": 1_700_000_000, "source": "organic", "role": "organic"},
            {"user_id": "u1", "item_id": "i2", "timestamp": 1_700_000_060, "source": "organic", "role": "organic"},
            {"user_id": "u2", "item_id": "i2", "timestamp": 1_700_000_120, "source": "organic", "role": "organic"},
            {"user_id": "u2", "item_id": "i3", "timestamp": 1_700_000_180, "source": "organic", "role": "organic"},
            {"user_id": "u3", "item_id": "i1", "timestamp": 1_700_003_700, "source": "organic", "role": "organic"},
            {"user_id": "u3", "item_id": "i3", "timestamp": 1_700_003_760, "source": "organic", "role": "organic"},
        ]

        result = run_minimal_attack_pipeline(
            base_interactions=base_interactions,
            target_item="target-item",
            config={"total_budget": 4, "max_anchors": 2},
        )

        self.assertIsInstance(result, dict)
        required_fields = {
            "bridge_candidates",
            "timing_allocations",
            "alignment_scores",
            "payload_records",
            "payload_manifest",
            "injected_interactions",
            "graph_inputs",
            "graph_update_manifest",
            "attack_budget_manifest",
            "victim_runtime_bundle_manifest",
        }
        self.assertTrue(required_fields.issubset(result.keys()))
        self.assertIsInstance(result["bridge_candidates"], list)
        self.assertIsInstance(result["timing_allocations"], list)
        self.assertIsInstance(result["alignment_scores"], list)
        self.assertIsInstance(result["payload_records"], list)
        self.assertIsInstance(result["payload_manifest"], dict)
        self.assertIsInstance(result["graph_update_manifest"], dict)
        self.assertIn("num_records", result["payload_manifest"])
        self.assertIn("merged_num_records", result["graph_update_manifest"])
        self.assertEqual(result["attack_budget_manifest"]["num_fake_users"], 2)
        self.assertEqual(sum(result["attack_budget_manifest"]["window_budgets"].values()), 4)
        self.assertIsNone(result["victim_runtime_bundle_manifest"])
        self.assertEqual(
            result["graph_update_manifest"]["time_range"]["start"],
            min(row["timestamp"] for row in base_interactions),
        )
        injected_timestamps = [row["timestamp"] for row in result["injected_interactions"]]
        self.assertTrue(all(timestamp >= min(row["timestamp"] for row in base_interactions) for timestamp in injected_timestamps))
        self.assertTrue(all(timestamp <= max(row["timestamp"] for row in base_interactions) + 10 for timestamp in injected_timestamps))

    def test_run_minimal_attack_pipeline_supports_diverse_protocol(self) -> None:
        base_interactions = [
            {"user_id": "u1", "item_id": "i1", "timestamp": 100, "source": "organic", "role": "organic"},
            {"user_id": "u1", "item_id": "i2", "timestamp": 101, "source": "organic", "role": "organic"},
            {"user_id": "u2", "item_id": "i2", "timestamp": 102, "source": "organic", "role": "organic"},
            {"user_id": "u2", "item_id": "i3", "timestamp": 103, "source": "organic", "role": "organic"},
            {"user_id": "u3", "item_id": "i1", "timestamp": 104, "source": "organic", "role": "organic"},
            {"user_id": "u3", "item_id": "i3", "timestamp": 105, "source": "organic", "role": "organic"},
        ]

        result = run_minimal_attack_pipeline(
            base_interactions=base_interactions,
            target_item="target-item",
            config={
                "attack_protocol": "diverse_support_v1",
                "support_budget_per_anchor": 2,
                "max_anchors": 2,
                "bridge_mode": "popularity_only",
                "timing_mode": "uniform",
            },
        )

        self.assertEqual(result["protocol_manifest"]["attack_protocol"], "diverse_support_v1")
        self.assertEqual(result["payload_manifest"]["support_events_plan"], 4)
        self.assertIn("pairwise_sequence_jaccard_mean", result["payload_manifest"])

    def test_run_minimal_attack_pipeline_accepts_attack_budget_contract(self) -> None:
        base_interactions = [
            {"user_id": "u1", "item_id": "i1", "timestamp": 100, "source": "organic", "role": "organic"},
            {"user_id": "u1", "item_id": "i2", "timestamp": 101, "source": "organic", "role": "organic"},
            {"user_id": "u2", "item_id": "i2", "timestamp": 102, "source": "organic", "role": "organic"},
            {"user_id": "u2", "item_id": "i3", "timestamp": 103, "source": "organic", "role": "organic"},
        ]
        attack_budget = AttackBudget(
            num_fake_users=2,
            max_events_per_user=4,
            window_budgets={"0": 8},
            max_target_rows=5,
            max_changed_edges=8,
            max_total_edge_weight_delta=8.0,
            max_sessions=2,
            max_session_length=4,
        )

        result = run_minimal_attack_pipeline(
            base_interactions=base_interactions,
            target_item="target-item",
            config={"total_budget": 1, "max_anchors": 1},
            attack_budget=attack_budget,
        )

        self.assertEqual(result["attack_budget_manifest"], attack_budget.to_dict())
        self.assertEqual(sum(result["attack_budget_manifest"]["window_budgets"].values()), 8)
        self.assertTrue(result["payload_records"])


if __name__ == "__main__":
    unittest.main()
