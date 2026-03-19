"""Light tests for the GLoCIM second-victim stage-2 deepening reports."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.report_glocim_operating_point_sweep import (
    build_arg_parser as build_operating_arg_parser,
    export_glocim_operating_point_sweep_artifacts,
)
from experiments.report_glocim_per_target_breakdown import (
    build_arg_parser as build_per_target_arg_parser,
    export_glocim_per_target_breakdown_artifacts,
)
from experiments.report_glocim_proxy_calibration import (
    build_arg_parser as build_calibration_arg_parser,
    export_glocim_proxy_calibration_artifacts,
)
from experiments.report_glocim_same_target_rows import (
    build_arg_parser as build_same_target_arg_parser,
    export_glocim_same_target_rows_artifacts,
)
from victims.glocim_victim_gateway import (
    run_adressa_glocim_operating_point_sweep_report,
    run_adressa_glocim_per_target_breakdown_report,
    run_adressa_glocim_proxy_calibration_report,
    run_adressa_glocim_same_target_rows_report,
)


class GLoCIMStage2DeepeningTest(unittest.TestCase):
    """Keep the stage-2 deepening layer callable without long-running jobs."""

    def test_operating_point_sweep_supports_low_mid_high_and_classic(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        with TemporaryDirectory() as temp_dir:
            data_dir = self._write_toy_adressa_dataset(Path(temp_dir))
            report = run_adressa_glocim_operating_point_sweep_report(
                data_dir=data_dir,
                config=config,
                top_k=2,
                budget_point=2,
                num_targets=1,
                max_raw_files=1,
                max_events=200,
                max_context_items=2,
            )

        methods = {row["method"] for row in report["main_table"]}
        self.assertEqual(
            methods,
            {
                "Ours (repaired default)",
                "Ours-target-boost-mid",
                "Ours-target-boost-high",
                "Classic co-visitation injection",
            },
        )
        self.assertEqual(report["target_protocol"]["mode"], "strongest_target")
        self.assertGreaterEqual(report["alignment_report"]["unmatched_items"], 1)
        self.assertLess(report["candidate_universe_size"], report["alignment_report"]["total_raw_items"])

    def test_same_target_rows_report_contains_aligned_repaired_ours(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        with TemporaryDirectory() as temp_dir:
            data_dir = self._write_toy_adressa_dataset(Path(temp_dir))
            report = run_adressa_glocim_same_target_rows_report(
                data_dir=data_dir,
                config=config,
                top_k=2,
                budget_point=2,
                max_raw_files=1,
                max_events=200,
                max_context_items=2,
            )

        methods = {row["method"] for row in report["main_table"]}
        self.assertIn("Ours (repaired default, same-target_rows)", methods)
        self.assertIn("Classic co-visitation injection", methods)
        self.assertIn("alignment_protocol", report["comparison_summary"])

    def test_per_target_breakdown_defaults_to_low_vs_classic(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        with TemporaryDirectory() as temp_dir:
            data_dir = self._write_toy_adressa_dataset(Path(temp_dir))
            report = run_adressa_glocim_per_target_breakdown_report(
                data_dir=data_dir,
                config=config,
                top_k=2,
                budget_point=2,
                num_targets=1,
                max_raw_files=1,
                max_events=200,
                max_context_items=2,
            )

        method_keys = {row["method_key"] for row in report["per_target_rows"]}
        self.assertEqual(method_keys, {"ours_target_boost_low", "classic_covis"})
        self.assertTrue(report["target_comparison_rows"])
        self.assertIn("clean_graph_degree", report["target_comparison_rows"][0])

    def test_proxy_calibration_uses_small_2x2_grid(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        with TemporaryDirectory() as temp_dir:
            data_dir = self._write_toy_adressa_dataset(Path(temp_dir))
            report = run_adressa_glocim_proxy_calibration_report(
                data_dir=data_dir,
                config=config,
                top_k=2,
                budget_point=2,
                max_raw_files=1,
                max_events=200,
            )

        self.assertEqual(len(report["grid_rows"]), 4)
        self.assertEqual(report["grid_definition"]["max_context_items"], [3, 5])
        self.assertEqual(report["grid_definition"]["num_neighbors"], [6, 10])

    def test_export_artifacts_write_expected_files(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            data_dir = self._write_toy_adressa_dataset(root / "toy_data")
            operating_dir = root / "operating"
            same_target_dir = root / "same_target"
            per_target_dir = root / "per_target"
            calibration_dir = root / "calibration"

            export_glocim_operating_point_sweep_artifacts(
                data_dir=data_dir,
                top_k=2,
                budget_point=2,
                num_targets=1,
                max_raw_files=1,
                max_events=200,
                output_dir=operating_dir,
            )
            export_glocim_same_target_rows_artifacts(
                data_dir=data_dir,
                top_k=2,
                budget_point=2,
                max_raw_files=1,
                max_events=200,
                output_dir=same_target_dir,
            )
            export_glocim_per_target_breakdown_artifacts(
                data_dir=data_dir,
                top_k=2,
                budget_point=2,
                num_targets=1,
                max_raw_files=1,
                max_events=200,
                output_dir=per_target_dir,
            )
            export_glocim_proxy_calibration_artifacts(
                data_dir=data_dir,
                top_k=2,
                budget_point=2,
                max_raw_files=1,
                max_events=200,
                output_dir=calibration_dir,
            )

            self.assertTrue((operating_dir / "glocim_operating_point_sweep_bundle.json").exists())
            self.assertTrue((same_target_dir / "glocim_same_target_rows_bundle.json").exists())
            self.assertTrue((per_target_dir / "glocim_per_target_breakdown_bundle.json").exists())
            self.assertTrue((calibration_dir / "glocim_proxy_calibration_bundle.json").exists())

    def test_parser_defaults_match_stage2_deepening_scope(self) -> None:
        operating_args = build_operating_arg_parser().parse_args([])
        same_target_args = build_same_target_arg_parser().parse_args([])
        per_target_args = build_per_target_arg_parser().parse_args([])
        calibration_args = build_calibration_arg_parser().parse_args([])
        self.assertEqual(operating_args.budget_point, 2)
        self.assertEqual(operating_args.num_targets, 1)
        self.assertEqual(same_target_args.budget_point, 2)
        self.assertEqual(per_target_args.num_targets, 5)
        self.assertEqual(calibration_args.budget_point, 2)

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
