"""Tests for Phase-4 topology-aware budget wrapper."""

from __future__ import annotations

import unittest

from interfaces.attack_contracts import AttackBudget
from wrappers.topology_budget_wrapper import build_topology_budget_report


class TopologyBudgetWrapperTest(unittest.TestCase):
    """Verify planned-vs-realized topology budget metrics are exported."""

    def test_build_topology_budget_report_exports_required_fields(self) -> None:
        attack_budget = AttackBudget(
            num_fake_users=2,
            max_events_per_user=3,
            window_budgets={"0": 3, "1": 2},
            max_target_rows=2,
            max_changed_edges=4,
            max_total_edge_weight_delta=5.5,
            max_sessions=2,
            max_session_length=3,
        )
        payload_records = [
            {"sybil_id": "s1", "fake_user_id": "s1", "session_id": "s1_session_1", "window_id": "0"},
            {"sybil_id": "s1", "fake_user_id": "s1", "session_id": "s1_session_1", "window_id": "0"},
            {"sybil_id": "s2", "fake_user_id": "s2", "session_id": "s2_session_1", "window_id": "1"},
            {"sybil_id": "s2", "fake_user_id": "s2", "session_id": "s2_session_2", "window_id": "1"},
        ]
        report = build_topology_budget_report(
            attack_budget=attack_budget,
            payload_records=payload_records,
            injected_interactions=[{"timestamp": 1}] * 4,
            graph_delta={"changed_edge_keys": 3, "total_edge_weight_delta": 2.5},
            payload_manifest={"num_records": 4, "num_fake_users": 2, "num_sessions": 3},
            config={"bucket_size": 1800},
        )

        required_fields = {
            "planned_num_fake_users",
            "realized_num_fake_users",
            "planned_num_sessions",
            "realized_num_sessions",
            "planned_num_interactions",
            "realized_num_interactions",
            "planned_changed_edges",
            "realized_changed_edges",
            "planned_total_edge_weight_delta",
            "realized_total_edge_weight_delta",
            "window_budget_table",
        }
        self.assertTrue(required_fields.issubset(report.keys()))
        self.assertEqual(report["planned_num_interactions"], 5)
        self.assertEqual(report["realized_num_interactions"], 4)
        self.assertEqual(report["realized_changed_edges"], 3)
        self.assertEqual(len(report["window_budget_table"]), 2)

    def test_realized_overrides_take_priority(self) -> None:
        report = build_topology_budget_report(
            attack_budget=None,
            payload_records=[],
            injected_interactions=[],
            graph_delta={},
            payload_manifest={},
            realized_overrides={
                "realized_num_fake_users": 3,
                "realized_num_sessions": 5,
                "realized_num_interactions": 9,
                "realized_changed_edges": 7,
                "realized_total_edge_weight_delta": 4.2,
                "window_budget_table": [
                    {"window_id": "x", "realized_interactions": 9},
                ],
            },
            config={},
        )

        self.assertEqual(report["realized_num_fake_users"], 3)
        self.assertEqual(report["realized_num_sessions"], 5)
        self.assertEqual(report["realized_num_interactions"], 9)
        self.assertEqual(report["realized_changed_edges"], 7)
        self.assertAlmostEqual(report["realized_total_edge_weight_delta"], 4.2)
        self.assertEqual(report["window_budget_table"][0]["window_id"], "x")


if __name__ == "__main__":
    unittest.main()
