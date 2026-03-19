"""Smoke tests for the minimal graph-input update wrapper."""

import unittest

from wrappers import apply_payload_to_graph_inputs


class GraphUpdateWrapperSmokeTest(unittest.TestCase):
    """Verify that injected interactions can be merged into graph inputs."""

    def test_apply_payload_to_graph_inputs_returns_expected_manifest(self) -> None:
        base_interactions = [
            {"user_id": "u1", "item_id": "i1", "timestamp": 1, "source": "base", "role": "organic"},
            {"user_id": "u2", "item_id": "i2", "timestamp": 2, "source": "base", "role": "organic"},
        ]
        injected_interactions = [
            {"user_id": "s1", "item_id": "i3", "timestamp": 10, "source": "ddsp_payload", "role": "anchor"},
            {"user_id": "s1", "item_id": "target-item", "timestamp": 11, "source": "ddsp_payload", "role": "target"},
        ]

        result = apply_payload_to_graph_inputs(
            base_interactions=base_interactions,
            injected_interactions=injected_interactions,
            config={},
        )

        self.assertIsInstance(result, dict)
        self.assertIn("merged_interactions", result)
        self.assertIn("graph_inputs", result)
        self.assertIn("graph_update_manifest", result)
        self.assertIsInstance(result["merged_interactions"], list)
        self.assertTrue(result["merged_interactions"])
        self.assertIsInstance(result["graph_inputs"], dict)
        self.assertIn("graph_edges", result["graph_inputs"])
        self.assertIn("graph_nodes", result["graph_inputs"])
        self.assertIn("graph_builder_manifest", result["graph_inputs"])

        manifest = result["graph_update_manifest"]
        required_fields = {
            "base_num_records",
            "injected_num_records",
            "merged_num_records",
            "unique_users_added",
            "unique_items_touched",
            "time_range",
        }
        self.assertTrue(required_fields.issubset(manifest.keys()))
        self.assertEqual(manifest["merged_num_records"], len(result["merged_interactions"]))


if __name__ == "__main__":
    unittest.main()
