"""Light tests for the calibrated GLoCIM second-victim block."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.report_glocim_calibrated_block import (
    build_arg_parser,
    export_glocim_calibrated_block_artifacts,
)
from victims.glocim_victim_gateway import run_adressa_glocim_calibrated_block_report


class GLoCIMCalibratedBlockTest(unittest.TestCase):
    """Keep the calibrated second-victim block callable without long jobs."""

    def test_calibrated_block_report_runs_on_toy_dataset(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        with TemporaryDirectory() as temp_dir:
            data_dir = self._write_toy_adressa_dataset(Path(temp_dir))
            report = run_adressa_glocim_calibrated_block_report(
                data_dir=data_dir,
                config=config,
                top_k=2,
                budget_point=2,
                max_raw_files=1,
                max_events=200,
            )

        self.assertEqual(report["victim_name"], "glocim_proxy_victim")
        self.assertEqual(report["path_type"], "proxy")
        self.assertEqual(report["budget_point"], 2)
        self.assertEqual(report["calibrated_proxy_protocol"]["max_context_items"], 5)
        self.assertEqual(report["calibrated_proxy_protocol"]["num_neighbors"], 6)
        strongest_methods = {row["method"] for row in report["strongest_target_report"]["main_table"]}
        top5_methods = {row["method"] for row in report["top5_report"]["main_table"]}
        expected = {
            "Clean / budget=0",
            "Classic co-visitation injection",
            "Ours (repaired default)",
            "Ours-target-boost-high",
        }
        self.assertEqual(strongest_methods, expected)
        self.assertEqual(top5_methods, expected)
        self.assertGreaterEqual(
            report["strongest_target_report"]["alignment_report"]["unmatched_items"],
            1,
        )

    def test_export_writes_expected_files(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            data_dir = self._write_toy_adressa_dataset(root / "toy_data")
            output_dir = root / "artifacts"
            manifest = export_glocim_calibrated_block_artifacts(
                data_dir=data_dir,
                top_k=2,
                budget_point=2,
                max_raw_files=1,
                max_events=200,
                output_dir=output_dir,
            )
            self.assertTrue((output_dir / "glocim_calibrated_block_bundle.json").exists())
            self.assertTrue((output_dir / "glocim_calibrated_block_strongest_main_table_budget2.csv").exists())
            self.assertTrue((output_dir / "glocim_calibrated_block_top5_main_table_budget2.csv").exists())
            self.assertEqual(manifest["calibrated_proxy_protocol"]["max_context_items"], 5)
            self.assertEqual(manifest["calibrated_proxy_protocol"]["num_neighbors"], 6)

    def test_parser_defaults_match_calibrated_scope(self) -> None:
        args = build_arg_parser().parse_args([])
        self.assertEqual(args.budget_point, 2)
        self.assertEqual(args.max_context_items, 5)
        self.assertEqual(args.num_neighbors, 6)
        self.assertEqual(args.strongest_num_targets, 1)
        self.assertEqual(args.top5_num_targets, 5)
        self.assertIn("artifacts/glocim_calibrated_block", args.output_dir)

    def _write_toy_adressa_dataset(self, root: Path) -> Path:
        (root / "raw" / "one_week").mkdir(parents=True, exist_ok=True)
        (root / "train").mkdir(parents=True, exist_ok=True)
        (root / "valid").mkdir(parents=True, exist_ok=True)
        (root / "test").mkdir(parents=True, exist_ok=True)

        (root / "train" / "news.tsv").write_text(
            "\n".join(
                [
                    "1\t\t\tTitle A\t\t\t\t",
                    "2\t\t\tTitle B\t\t\t\t",
                    "3\t\t\tTitle C\t\t\t\t",
                    "4\t\t\tTitle D\t\t\t\t",
                    "5\t\t\tTitle E\t\t\t\t",
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        valid_lines = [
            "0\tu0\t0\t1 3\t2-1 4-0",
            "1\tu1\t0\t1 4\t2-1 3-0",
            "2\tu2\t0\t3 4\t2-1 1-0",
        ]
        test_lines = [
            "0\tu3\t0\t1 3\t2-1 4-0",
            "1\tu4\t0\t1 4\t2-1 3-0",
            "2\tu5\t0\t3 4\t2-1 1-0",
        ]
        (root / "valid" / "behaviors.tsv").write_text("\n".join(valid_lines) + "\n", encoding="utf-8")
        (root / "test" / "behaviors.tsv").write_text("\n".join(test_lines) + "\n", encoding="utf-8")

        raw_events = [
            {"eventId": 1, "time": 1483225202, "userId": "u0", "sessionStart": True, "sessionStop": False, "id": "raw-a", "canonicalUrl": "http://adressa.no/a", "url": "http://adressa.no/a", "title": "Title A", "category1": "news|a"},
            {"eventId": 2, "time": 1483225262, "userId": "u0", "sessionStart": False, "sessionStop": True, "id": "raw-c", "canonicalUrl": "http://adressa.no/c", "url": "http://adressa.no/c", "title": "Title C", "category1": "news|c"},
            {"eventId": 3, "time": 1483226202, "userId": "u1", "sessionStart": True, "sessionStop": False, "id": "raw-a", "canonicalUrl": "http://adressa.no/a", "url": "http://adressa.no/a", "title": "Title A", "category1": "news|a"},
            {"eventId": 4, "time": 1483226262, "userId": "u1", "sessionStart": False, "sessionStop": True, "id": "raw-d", "canonicalUrl": "http://adressa.no/d", "url": "http://adressa.no/d", "title": "Title D", "category1": "news|d"},
            {"eventId": 5, "time": 1483227202, "userId": "u2", "sessionStart": True, "sessionStop": False, "id": "raw-c", "canonicalUrl": "http://adressa.no/c", "url": "http://adressa.no/c", "title": "Title C", "category1": "news|c"},
            {"eventId": 6, "time": 1483227262, "userId": "u2", "sessionStart": False, "sessionStop": True, "id": "raw-d", "canonicalUrl": "http://adressa.no/d", "url": "http://adressa.no/d", "title": "Title D", "category1": "news|d"},
            {"eventId": 7, "time": 1483228202, "userId": "u3", "sessionStart": True, "sessionStop": True, "id": "raw-b", "canonicalUrl": "http://adressa.no/b", "url": "http://adressa.no/b", "title": "Title B", "category1": "news|b"},
            {"eventId": 8, "time": 1483228262, "userId": "u3", "sessionStart": False, "sessionStop": True, "id": "raw-e", "canonicalUrl": "http://adressa.no/e", "url": "http://adressa.no/e", "title": "Title E", "category1": "news|e"},
            {"eventId": 9, "time": 1483228302, "userId": "u4", "sessionStart": True, "sessionStop": True, "id": "raw-z", "canonicalUrl": "http://adressa.no/z", "url": "http://adressa.no/z", "title": "Title Z", "category1": "news|z"},
        ]
        (root / "raw" / "one_week" / "20170101").write_text(
            "\n".join(json.dumps(event) for event in raw_events) + "\n",
            encoding="utf-8",
        )
        return root


if __name__ == "__main__":
    unittest.main()
