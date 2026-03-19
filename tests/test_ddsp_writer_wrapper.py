"""Smoke tests for the minimal DDSP writer wrapper."""

import unittest

from wrappers import write_ddsp_payload


class DDSPWriterWrapperSmokeTest(unittest.TestCase):
    """Verify that the DDSP writer entry point is callable on toy inputs."""

    def test_write_ddsp_payload_returns_records_and_manifest(self) -> None:
        payload_rows = [
            {"sybil_id": "s1", "item_id": "a1", "event_time": 1, "role": "anchor", "source_anchor": "a1"},
            {"sybil_id": "s1", "item_id": "target-item", "event_time": 2, "role": "target", "source_anchor": "a1"},
            {"sybil_id": "s1", "item_id": "fill-a", "event_time": 3, "role": "filler", "source_anchor": "a1"},
            {"sybil_id": "s2", "item_id": "a2", "event_time": 4, "role": "anchor", "source_anchor": "a2"},
        ]

        result = write_ddsp_payload(payload_rows=payload_rows, config={}, output_dir=None)

        self.assertIsInstance(result, dict)
        self.assertIn("payload_records", result)
        self.assertIn("payload_manifest", result)

        payload_records = result["payload_records"]
        payload_manifest = result["payload_manifest"]
        self.assertEqual(len(payload_records), len(payload_rows))

        required_manifest_fields = {
            "num_sybil",
            "num_records",
            "unique_items",
            "num_target_records",
            "num_anchor_records",
            "num_filler_records",
            "time_range",
            "num_fake_users",
            "num_sessions",
        }
        self.assertTrue(required_manifest_fields.issubset(payload_manifest.keys()))
        self.assertEqual(payload_manifest["num_records"], len(payload_rows))

    def test_write_ddsp_payload_supports_session_aware_manifest(self) -> None:
        payload_rows = [
            {"sybil_id": "s1", "item_id": "a1", "event_time": 1, "role": "anchor", "source_anchor": "a1"},
            {"sybil_id": "s1", "item_id": "t", "event_time": 2, "role": "target", "source_anchor": "a1"},
            {"sybil_id": "s1", "item_id": "f1", "event_time": 3, "role": "filler", "source_anchor": "a1"},
        ]
        result = write_ddsp_payload(
            payload_rows=payload_rows,
            config={"attack_execution_mode": "production", "session_aware_generation": True, "max_session_length": 2},
            output_dir=None,
        )

        self.assertTrue(result["payload_manifest"]["session_aware_generation"])
        self.assertGreaterEqual(int(result["payload_manifest"]["num_sessions"]), 2)


if __name__ == "__main__":
    unittest.main()
