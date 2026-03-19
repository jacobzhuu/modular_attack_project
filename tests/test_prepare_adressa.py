"""Smoke tests for the minimal Adressa preparation layer."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from data_prep.prepare_adressa import prepare_adressa_dataset, prepare_adressa_interactions
from wrappers import build_graph_inputs


class PrepareAdressaSmokeTest(unittest.TestCase):
    """Verify that small Adressa-like raw logs map into the interaction schema."""

    def test_prepare_adressa_interactions_returns_expected_fields(self) -> None:
        with TemporaryDirectory() as temp_dir:
            data_dir = self._write_toy_adressa_raw(Path(temp_dir))
            interactions = prepare_adressa_interactions(
                data_dir=data_dir,
                max_raw_files=1,
                max_events=10,
                max_interactions=10,
                session_gap_seconds=1800,
            )

        self.assertIsInstance(interactions, list)
        self.assertTrue(interactions)
        required_fields = {"user_id", "item_id", "raw_item_id", "timestamp", "source", "role", "source_anchor", "session_id"}
        for row in interactions:
            self.assertTrue(required_fields.issubset(row.keys()))
            self.assertIsInstance(row["timestamp"], int)
            self.assertGreater(row["timestamp"], 1_000_000_000)

        timestamps = [row["timestamp"] for row in interactions]
        self.assertEqual(timestamps, sorted(timestamps))
        session_ids = {row["session_id"] for row in interactions}
        self.assertGreaterEqual(len(session_ids), 2)

    def test_prepare_adressa_dataset_returns_manifest(self) -> None:
        with TemporaryDirectory() as temp_dir:
            data_dir = self._write_toy_adressa_raw(Path(temp_dir))
            dataset = prepare_adressa_dataset(
                data_dir=data_dir,
                max_raw_files=1,
                max_events=10,
                max_interactions=10,
                session_gap_seconds=1800,
            )

        self.assertIn("interactions", dataset)
        self.assertIn("manifest", dataset)
        self.assertEqual(dataset["manifest"]["num_records"], len(dataset["interactions"]))
        self.assertGreaterEqual(dataset["manifest"]["num_sessions"], 2)
        self.assertGreater(dataset["manifest"]["time_range"]["start"], 1_000_000_000)

    def test_real_adressa_interactions_build_graph_inputs(self) -> None:
        data_dir = Path(__file__).resolve().parents[1] / "data" / "adressa"
        if not data_dir.exists():
            self.skipTest("Adressa data directory is not available")

        dataset = prepare_adressa_dataset(
            data_dir=data_dir,
            max_raw_files=1,
            max_events=800,
            max_interactions=300,
            session_gap_seconds=1800,
        )
        interactions = dataset["interactions"]
        self.assertTrue(interactions)

        result = build_graph_inputs(
            interactions=interactions,
            config={"graph_mode": "co_visit_item_item", "time_bucket_mode": "fixed_window", "bucket_size": 1800},
        )
        manifest = result["graph_builder_manifest"]

        self.assertEqual(manifest["graph_mode"], "co_visit_item_item")
        self.assertEqual(manifest["time_bucket_mode"], "fixed_window")
        self.assertGreater(manifest["time_range"]["start"], 1_000_000_000)
        self.assertGreaterEqual(manifest["num_time_buckets"], 1)
        self.assertTrue(result["graph_edges"])
        self.assertTrue(result["graph_nodes"])

    def _write_toy_adressa_raw(self, root: Path) -> Path:
        """Create a minimal Adressa-like raw split for parser smoke tests."""

        raw_dir = root / "raw" / "one_week"
        raw_dir.mkdir(parents=True, exist_ok=True)
        sample_events = [
            {
                "eventId": 1,
                "time": 1483225202,
                "userId": "u1",
                "sessionStart": True,
                "sessionStop": False,
                "id": "article-1",
                "canonicalUrl": "http://adressa.no/a1",
                "url": "http://adressa.no/a1",
                "title": "A1",
                "category1": "nyheter|trondheim",
            },
            {
                "eventId": 2,
                "time": 1483225262,
                "userId": "u1",
                "sessionStart": False,
                "sessionStop": True,
                "id": "article-2",
                "canonicalUrl": "http://adressa.no/a2",
                "url": "http://adressa.no/a2",
                "title": "A2",
                "category1": "nyheter|sport",
            },
            {
                "eventId": 3,
                "time": 1483229002,
                "userId": "u1",
                "sessionStart": False,
                "sessionStop": False,
                "id": "article-3",
                "canonicalUrl": "http://adressa.no/a3",
                "url": "http://adressa.no/a3",
                "title": "A3",
                "category1": "kultur|tv",
            },
        ]
        (raw_dir / "20170101").write_text(
            "\n".join(json.dumps(event) for event in sample_events) + "\n",
            encoding="utf-8",
        )
        return root


if __name__ == "__main__":
    unittest.main()
