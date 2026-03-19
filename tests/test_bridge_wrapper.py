"""Smoke tests for the HIA bridge wrapper."""

import unittest

from wrappers import run_bridge_structure_modeling


class BridgeWrapperSmokeTest(unittest.TestCase):
    """Verify that the bridge wrapper is callable on a toy graph."""

    def test_run_bridge_structure_modeling_returns_expected_fields(self) -> None:
        toy_edges = [
            {"src": "u1", "dst": "i1"},
            {"src": "u1", "dst": "i2"},
            {"src": "u2", "dst": "i2"},
            {"src": "u2", "dst": "i3"},
        ]

        result = run_bridge_structure_modeling(graph_structure=toy_edges, config={})

        self.assertIsInstance(result, list)
        self.assertTrue(result)
        required_fields = {
            "node_id",
            "community_id",
            "bridge_score",
            "attraction_score",
            "structural_score",
        }
        for row in result:
            self.assertTrue(required_fields.issubset(row.keys()))


if __name__ == "__main__":
    unittest.main()
