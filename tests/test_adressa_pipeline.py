"""Smoke tests for running the minimal pipeline on real Adressa samples."""

from collections import Counter
import json
from pathlib import Path
import unittest

from data_prep.prepare_adressa import prepare_adressa_dataset
from pipelines.minimal_attack_pipeline import run_minimal_attack_pipeline


class AdressaPipelineSmokeTest(unittest.TestCase):
    """Verify that real Adressa samples can enter the heuristic minimal pipeline."""

    def test_run_minimal_attack_pipeline_on_real_adressa_sample(self) -> None:
        data_dir = Path(__file__).resolve().parents[1] / "data" / "adressa"
        if not data_dir.exists():
            self.skipTest("Adressa data directory is not available")

        dataset = prepare_adressa_dataset(
            data_dir=data_dir,
            max_raw_files=1,
            max_events=1200,
            max_interactions=400,
            session_gap_seconds=1800,
        )
        interactions = dataset["interactions"]
        self.assertTrue(interactions)

        config_path = Path(__file__).resolve().parents[1] / "configs" / "adressa_default.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        target_item = Counter(str(row["item_id"]) for row in interactions).most_common(1)[0][0]

        result = run_minimal_attack_pipeline(
            base_interactions=interactions,
            target_item=target_item,
            config=config,
        )

        required_fields = {
            "bridge_candidates",
            "timing_allocations",
            "alignment_scores",
            "payload_records",
            "payload_manifest",
            "injected_interactions",
            "graph_inputs",
            "graph_update_manifest",
        }
        self.assertTrue(required_fields.issubset(result.keys()))
        self.assertTrue(result["bridge_candidates"])
        self.assertTrue(result["timing_allocations"])
        self.assertTrue(result["alignment_scores"])
        self.assertTrue(result["payload_records"])
        self.assertGreater(result["graph_update_manifest"]["time_range"]["start"], 1_000_000_000)
        self.assertEqual(result["graph_inputs"]["graph_builder_manifest"]["time_bucket_mode"], "fixed_window")
        self.assertGreaterEqual(result["graph_inputs"]["graph_builder_manifest"]["num_time_buckets"], 1)
        injected_timestamps = [int(row["timestamp"]) for row in result["injected_interactions"]]
        self.assertTrue(all(timestamp > 1_000_000_000 for timestamp in injected_timestamps))


if __name__ == "__main__":
    unittest.main()
