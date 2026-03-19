"""Smoke tests for the HIA timing wrapper."""

import unittest

from wrappers import run_bridge_structure_modeling, run_timing_budget_allocation


class TimingWrapperSmokeTest(unittest.TestCase):
    """Verify that the timing wrapper is callable on toy inputs."""

    def test_run_timing_budget_allocation_returns_expected_fields(self) -> None:
        toy_edges = [
            {"src": "u1", "dst": "i1"},
            {"src": "u1", "dst": "i2"},
            {"src": "u2", "dst": "i2"},
            {"src": "u2", "dst": "i3"},
        ]
        toy_events = [
            {"src": "u1", "dst": "i1", "timestamp": 1, "window_id": "w0"},
            {"src": "u1", "dst": "i2", "timestamp": 2, "window_id": "w0"},
            {"src": "u2", "dst": "i2", "timestamp": 3, "window_id": "w1"},
            {"src": "u2", "dst": "i3", "timestamp": 4, "window_id": "w1"},
        ]

        bridge_rows = run_bridge_structure_modeling(graph_structure=toy_edges, config={})
        result = run_timing_budget_allocation(
            event_data=toy_events,
            candidate_nodes=bridge_rows,
            total_budget={"total_budget": 4},
            config={},
        )

        self.assertIsInstance(result, list)
        self.assertTrue(result)
        required_fields = {
            "node_id",
            "temporal_score",
            "allocated_budget",
            "window_id",
        }
        for row in result:
            self.assertTrue(required_fields.issubset(row.keys()))


if __name__ == "__main__":
    unittest.main()
