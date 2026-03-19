"""Tests for Phase-4 session-aware payload writer."""

from __future__ import annotations

import unittest

from interfaces.attack_contracts import AttackBudget
from wrappers.session_payload_writer import write_session_payload


class SessionPayloadWriterTest(unittest.TestCase):
    """Verify payload rows can be normalized into fake-user sessions."""

    def test_write_session_payload_in_production_mode(self) -> None:
        rows = [
            {"sybil_id": "s1", "item_id": "a1", "event_time": 10, "role": "anchor", "source_anchor": "a1"},
            {"sybil_id": "s1", "item_id": "target", "event_time": 11, "role": "target", "source_anchor": "a1"},
            {"sybil_id": "s1", "item_id": "f1", "event_time": 12, "role": "filler", "source_anchor": "a1"},
            {"sybil_id": "s2", "item_id": "a2", "event_time": 20, "role": "anchor", "source_anchor": "a2"},
            {"sybil_id": "s2", "item_id": "target", "event_time": 21, "role": "target", "source_anchor": "a2"},
        ]
        attack_budget = AttackBudget(
            num_fake_users=2,
            max_events_per_user=3,
            window_budgets={"0": 5},
            max_target_rows=2,
            max_changed_edges=5,
            max_total_edge_weight_delta=5.0,
            max_sessions=4,
            max_session_length=2,
        )

        result = write_session_payload(
            payload_rows=rows,
            config={"attack_execution_mode": "production", "bucket_size": 10},
            attack_budget=attack_budget,
        )

        self.assertEqual(result["session_manifest"]["session_aware_generation"], True)
        self.assertEqual(result["session_manifest"]["num_fake_users"], 2)
        self.assertGreaterEqual(result["session_manifest"]["num_sessions"], 3)
        for row in result["payload_records"]:
            self.assertIn("fake_user_id", row)
            self.assertIn("session_id", row)
            self.assertIn("event_index_in_session", row)
            self.assertIn("window_id", row)

    def test_write_session_payload_keeps_legacy_mode_without_session_fields(self) -> None:
        rows = [
            {"sybil_id": "s1", "item_id": "a1", "event_time": 1, "role": "anchor", "source_anchor": "a1"},
            {"sybil_id": "s1", "item_id": "target", "event_time": 2, "role": "target", "source_anchor": "a1"},
        ]

        result = write_session_payload(payload_rows=rows, config={}, attack_budget=None)

        self.assertEqual(result["session_manifest"]["session_aware_generation"], False)
        self.assertEqual(result["session_manifest"]["num_fake_users"], 1)
        self.assertEqual(result["session_manifest"]["num_sessions"], 1)
        self.assertTrue(all(row.get("session_id") is None for row in result["payload_records"]))


if __name__ == "__main__":
    unittest.main()
