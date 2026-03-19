"""Smoke tests for the minimal payload-to-interaction wrapper."""

import unittest

from wrappers import write_payload_to_interactions


class LogWriteWrapperSmokeTest(unittest.TestCase):
    """Verify that payload records can be converted into interaction rows."""

    def test_write_payload_to_interactions_returns_expected_fields(self) -> None:
        payload_records = [
            {"sybil_id": "s1", "item_id": "i1", "event_time": 10, "role": "anchor", "source_anchor": "i1"},
            {"sybil_id": "s1", "item_id": "target-item", "event_time": 11, "role": "target", "source_anchor": "i1"},
            {"sybil_id": "s2", "item_id": "fill-a", "event_time": 12, "role": "filler", "source_anchor": "i2"},
        ]

        result = write_payload_to_interactions(
            payload_records=payload_records,
            base_schema={"defaults": {"split": "train"}},
            config={},
        )

        self.assertIsInstance(result, list)
        self.assertTrue(result)
        self.assertEqual(len(result), len(payload_records))
        required_fields = {"user_id", "item_id", "timestamp", "source", "role"}
        for row in result:
            self.assertTrue(required_fields.issubset(row.keys()))
            self.assertEqual(row["source"], "ddsp_payload")

    def test_write_payload_to_interactions_session_aware_source_and_fields(self) -> None:
        payload_records = [
            {
                "sybil_id": "s1",
                "fake_user_id": "s1",
                "session_id": "s1_session_1",
                "session_index": 1,
                "event_index_in_session": 0,
                "window_id": "0",
                "item_id": "i1",
                "event_time": 10,
                "role": "anchor",
                "source_anchor": "i1",
            },
            {
                "sybil_id": "s1",
                "fake_user_id": "s1",
                "session_id": "s1_session_1",
                "session_index": 1,
                "event_index_in_session": 1,
                "window_id": "0",
                "item_id": "target-item",
                "event_time": 11,
                "role": "target",
                "source_anchor": "i1",
            },
        ]

        result = write_payload_to_interactions(payload_records=payload_records, base_schema=None, config={})

        self.assertEqual(result[0]["source"], "ddsp_payload_session_aware")
        self.assertEqual(result[0]["session_id"], "s1_session_1")
        self.assertEqual(result[0]["window_id"], "0")


if __name__ == "__main__":
    unittest.main()
