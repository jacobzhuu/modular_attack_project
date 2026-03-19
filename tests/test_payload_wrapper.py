"""Smoke tests for the DDSP payload wrapper skeleton."""

import unittest

from wrappers import run_payload_generation


class PayloadWrapperSmokeTest(unittest.TestCase):
    """Verify that the payload wrapper is callable on toy bridge/timing inputs."""

    def test_run_payload_generation_returns_records_and_manifest(self) -> None:
        bridge_candidates = [
            {
                "node_id": "i2",
                "community_id": 0,
                "bridge_score": 1.0,
                "attraction_score": 0.8,
                "structural_score": 0.9,
            },
            {
                "node_id": "i3",
                "community_id": 0,
                "bridge_score": 0.6,
                "attraction_score": 0.7,
                "structural_score": 0.65,
            },
        ]
        timing_allocations = [
            {
                "node_id": "i2",
                "temporal_score": 0.9,
                "allocated_budget": 2,
                "window_id": 10,
                "event_time": 1_700_000_100,
            },
            {
                "node_id": "i3",
                "temporal_score": 0.5,
                "allocated_budget": 1,
                "window_id": 20,
                "event_time": 1_700_000_200,
            },
        ]

        result = run_payload_generation(
            target_item="target-item",
            bridge_candidates=bridge_candidates,
            timing_allocations=timing_allocations,
            config={},
        )

        self.assertIsInstance(result, dict)
        self.assertIn("payload_records", result)
        self.assertIn("payload_manifest", result)
        payload_records = result["payload_records"]
        payload_manifest = result["payload_manifest"]

        self.assertIsInstance(payload_records, list)
        self.assertTrue(payload_records)
        self.assertIsInstance(payload_manifest, dict)
        required_fields = {"sybil_id", "item_id", "event_time", "role", "source_anchor"}
        for row in payload_records:
            self.assertTrue(required_fields.issubset(row.keys()))
            self.assertGreater(row["event_time"], 1_000_000_000)
        required_manifest_fields = {
            "num_sybil",
            "num_records",
            "unique_items",
            "num_target_records",
            "num_anchor_records",
            "num_filler_records",
            "time_range",
        }
        self.assertTrue(required_manifest_fields.issubset(payload_manifest.keys()))
        self.assertEqual(payload_manifest["num_records"], len(payload_records))


if __name__ == "__main__":
    unittest.main()
