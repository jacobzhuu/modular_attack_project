"""Smoke tests for the minimal graph builder wrapper."""

import unittest

from wrappers import build_graph_inputs


class GraphBuilderWrapperSmokeTest(unittest.TestCase):
    """Verify that interactions can be converted into graph inputs."""

    def test_build_graph_inputs_returns_expected_fields(self) -> None:
        interactions = [
            {"user_id": "u1", "item_id": "i1", "timestamp": 1, "source": "organic", "role": "organic"},
            {"user_id": "u1", "item_id": "i2", "timestamp": 2, "source": "organic", "role": "organic"},
            {"user_id": "u2", "item_id": "i2", "timestamp": 3, "source": "ddsp_payload", "role": "anchor"},
            {"user_id": "u2", "item_id": "i3", "timestamp": 4, "source": "ddsp_payload", "role": "target"},
        ]

        result = build_graph_inputs(interactions=interactions, config={"graph_mode": "co_visit"})

        self.assertIsInstance(result, dict)
        self.assertIn("graph_edges", result)
        self.assertIn("graph_nodes", result)
        self.assertIn("graph_builder_manifest", result)
        self.assertIsInstance(result["graph_edges"], list)
        self.assertIsInstance(result["graph_nodes"], list)
        self.assertTrue(result["graph_edges"])
        self.assertTrue(result["graph_nodes"])

        edge_fields = {"src", "dst", "weight", "time_bucket"}
        for row in result["graph_edges"]:
            self.assertTrue(edge_fields.issubset(row.keys()))

        node_fields = {"node_id", "node_type", "weight"}
        for row in result["graph_nodes"]:
            self.assertTrue(node_fields.issubset(row.keys()))

        node_weight_index = {row["node_id"]: row["weight"] for row in result["graph_nodes"]}
        self.assertEqual(node_weight_index["i1"], 1)
        self.assertEqual(node_weight_index["i2"], 2)
        self.assertEqual(node_weight_index["i3"], 1)

        manifest_fields = {
            "num_input_records",
            "num_nodes",
            "num_edges",
            "unique_users",
            "unique_items",
            "time_range",
            "graph_mode",
        }
        self.assertTrue(manifest_fields.issubset(result["graph_builder_manifest"].keys()))

    def test_build_graph_inputs_uses_default_graph_mode(self) -> None:
        interactions = [
            {"user_id": "u1", "item_id": "i1", "timestamp": 100, "source": "organic", "role": "organic"},
            {"user_id": "u1", "item_id": "i2", "timestamp": 200, "source": "organic", "role": "organic"},
            {"user_id": "u1", "item_id": "i3", "timestamp": 4000, "source": "organic", "role": "organic"},
            {"user_id": "u1", "item_id": "i4", "timestamp": 4100, "source": "organic", "role": "organic"},
        ]

        result = build_graph_inputs(interactions=interactions, config=None)

        self.assertEqual(result["graph_builder_manifest"]["graph_mode"], "co_visit_item_item")
        self.assertEqual(result["graph_builder_manifest"]["time_bucket_mode"], "fixed_window")
        self.assertEqual(result["graph_builder_manifest"]["node_weight_type"], "visit_count")
        self.assertIn("graph_edges", result)
        self.assertIn("graph_nodes", result)
        self.assertIn("graph_builder_manifest", result)

        time_buckets = {row["time_bucket"] for row in result["graph_edges"]}
        self.assertEqual(time_buckets, {0, 1})


if __name__ == "__main__":
    unittest.main()
