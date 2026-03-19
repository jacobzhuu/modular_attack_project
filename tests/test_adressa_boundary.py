"""Tests for Adressa alignment reports and sensitivity scanning."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from data_prep.adressa_boundary import (
    build_adressa_id_alignment_report,
    run_adressa_sensitivity_scan,
)


class AdressaBoundaryTest(unittest.TestCase):
    """Verify the conservative Adressa boundary helpers."""

    def test_build_adressa_id_alignment_report_marks_unresolved_items(self) -> None:
        with TemporaryDirectory() as temp_dir:
            data_dir = self._write_toy_adressa_alignment_data(Path(temp_dir))
            report = build_adressa_id_alignment_report(
                data_dir=data_dir,
                processed_split="train",
                raw_subset="one_week",
                max_raw_files=1,
                max_events=10,
                unresolved_sample_size=5,
            )

        self.assertEqual(report["total_raw_items"], 3)
        self.assertEqual(report["matched_items"], 1)
        self.assertEqual(report["unmatched_items"], 2)
        self.assertAlmostEqual(report["match_rate"], 1 / 3, places=6)
        self.assertIn("exact_title", report["used_match_fields"])
        reasons = {row["reason"] for row in report["unresolved_examples"]}
        self.assertIn("ambiguous_exact_title", reasons)
        self.assertIn("unmatched", reasons)

    def test_run_adressa_sensitivity_scan_runs_on_real_sample(self) -> None:
        data_dir = Path(__file__).resolve().parents[1] / "data" / "adressa"
        if not data_dir.exists():
            self.skipTest("Adressa data directory is not available")

        config_path = Path(__file__).resolve().parents[1] / "configs" / "adressa_default.json"
        report = run_adressa_sensitivity_scan(
            data_dir=data_dir,
            config_path=config_path,
            max_raw_files=1,
            max_events=2000,
        )

        self.assertIn("results", report)
        self.assertEqual(len(report["results"]), 9)
        self.assertIn("recommended_defaults", report)
        first_row = report["results"][0]
        required_fields = {
            "session_gap_seconds",
            "bucket_size",
            "num_sessions",
            "organic_time_range",
            "merged_time_range",
            "num_nodes",
            "num_edges",
            "num_time_buckets",
            "edge_density",
            "average_degree",
            "bridge_candidates",
            "timing_allocations",
            "alignment_scores",
            "payload_records",
        }
        self.assertTrue(required_fields.issubset(first_row.keys()))
        self.assertEqual(report["recommended_defaults"]["session_gap_seconds"], 1800)
        self.assertEqual(report["recommended_defaults"]["bucket_size"], 1800)

    def _write_toy_adressa_alignment_data(self, root: Path) -> Path:
        """Create a minimal Adressa-like dataset for alignment tests."""

        raw_dir = root / "raw" / "one_week"
        train_dir = root / "train"
        raw_dir.mkdir(parents=True, exist_ok=True)
        train_dir.mkdir(parents=True, exist_ok=True)

        (train_dir / "news.tsv").write_text(
            "\n".join(
                [
                    "1\t\t\tUnique Title\t\t\t\t",
                    "2\t\t\tDuplicate Title\t\t\t\t",
                    "3\t\t\tDuplicate Title\t\t\t\t",
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        raw_events = [
            {
                "eventId": 1,
                "time": 1483225202,
                "userId": "u1",
                "id": "raw-1",
                "title": "Unique Title",
                "canonicalUrl": "http://adressa.no/a/unique-title",
            },
            {
                "eventId": 2,
                "time": 1483225203,
                "userId": "u1",
                "id": "raw-2",
                "title": "Duplicate Title",
                "canonicalUrl": "http://adressa.no/a/duplicate-title",
            },
            {
                "eventId": 3,
                "time": 1483225204,
                "userId": "u2",
                "id": "raw-3",
                "title": "No Match Title",
                "canonicalUrl": "http://adressa.no/a/no-match-title",
            },
        ]
        (raw_dir / "20170101").write_text(
            "\n".join(json.dumps(event) for event in raw_events) + "\n",
            encoding="utf-8",
        )
        return root


if __name__ == "__main__":
    unittest.main()
