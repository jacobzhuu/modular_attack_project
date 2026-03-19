"""Smoke tests for the stage-1 GLoCIM victim gateway."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.demo_glocim_on_adressa import build_arg_parser
from victims.glocim_victim_gateway import (
    evaluate_glocim_gateway_on_graphs,
    run_adressa_glocim_stage1_evaluation,
)


class GLoCIMGatewayTest(unittest.TestCase):
    """Verify the stage-1 GLoCIM gateway stays light and callable."""

    def test_evaluate_glocim_gateway_on_graphs_runs(self) -> None:
        clean_graph_inputs = {
            "graph_edges": [
                {"src": "1", "dst": "3", "weight": 2.0, "time_bucket": 0},
                {"src": "1", "dst": "4", "weight": 1.0, "time_bucket": 0},
                {"src": "3", "dst": "4", "weight": 1.0, "time_bucket": 0},
            ],
            "graph_nodes": [
                {"node_id": "1", "node_type": "item"},
                {"node_id": "3", "node_type": "item"},
                {"node_id": "4", "node_type": "item"},
                {"node_id": "5", "node_type": "item"},
            ],
        }
        attacked_graph_inputs = {
            "graph_edges": clean_graph_inputs["graph_edges"]
            + [
                {"src": "1", "dst": "5", "weight": 3.0, "time_bucket": 0},
                {"src": "3", "dst": "5", "weight": 3.0, "time_bucket": 0},
            ],
            "graph_nodes": list(clean_graph_inputs["graph_nodes"]),
        }
        evaluation_cases = [
            {"case_id": 0, "context_items": ["1", "3"], "positive_item": "5"},
            {"case_id": 1, "context_items": ["1", "4"], "positive_item": "5"},
        ]

        result = evaluate_glocim_gateway_on_graphs(
            clean_graph_inputs=clean_graph_inputs,
            attacked_graph_inputs=attacked_graph_inputs,
            evaluation_cases=evaluation_cases,
            candidate_universe=["1", "3", "4", "5"],
            target_item="5",
            top_k=1,
        )

        self.assertEqual(result["victim_name"], "glocim_proxy_victim")
        self.assertEqual(result["path_type"], "proxy")
        self.assertGreater(
            result["metrics"]["attacked"]["target_hr_at_k"],
            result["metrics"]["clean"]["target_hr_at_k"],
        )

    def test_run_adressa_glocim_stage1_evaluation_filters_unresolved_items(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        with TemporaryDirectory() as temp_dir:
            data_dir = self._write_toy_adressa_dataset(Path(temp_dir))
            result = run_adressa_glocim_stage1_evaluation(
                data_dir=data_dir,
                config=config,
                top_k=2,
                num_targets=1,
                max_raw_files=1,
                max_events=200,
                max_context_items=2,
                include_runtime_manifest=False,
            )

        self.assertEqual(result["victim_name"], "glocim_proxy_victim")
        self.assertEqual(result["path_type"], "proxy")
        self.assertEqual(result["default_attack_method"], "Ours-target-boost-low")
        self.assertEqual(result["attack_config_manifest"]["sequence_repeats_per_anchor"], 2)
        self.assertGreaterEqual(result["alignment_report"]["unmatched_items"], 1)
        self.assertLess(result["candidate_universe_size"], result["alignment_report"]["total_raw_items"])
        self.assertEqual(result["safety_manifest"]["max_dropped_injected_records"], 0)
        self.assertEqual(result["summary"]["num_targets"], 1)
        self.assertIn("mean_delta_target_hr_at_k", result["summary"])
        self.assertIn("mean_delta_target_ndcg_at_k", result["summary"])
        self.assertIn("mean_delta_overall_ndcg_at_k", result["summary"])
        self.assertIn("victim_runtime_bundle", result)
        self.assertIsNone(result["victim_runtime_bundle"])

    def test_run_adressa_glocim_stage1_evaluation_supports_production_graph_assets(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        with TemporaryDirectory() as temp_dir:
            data_dir = self._write_toy_adressa_dataset(Path(temp_dir))
            result = run_adressa_glocim_stage1_evaluation(
                data_dir=data_dir,
                config=config,
                top_k=2,
                num_targets=1,
                max_raw_files=1,
                max_events=200,
                max_context_items=2,
                include_runtime_manifest=False,
                graph_asset_source="production_graph_assets",
            )

        self.assertEqual(result["graph_asset_source_manifest"]["graph_asset_source"], "production_graph_assets")
        self.assertTrue(result["graph_asset_source_manifest"]["shared_asset_source_for_proxy_and_direct"])
        self.assertIsNotNone(result["clean_graph_asset_manifest"])
        self.assertEqual(result["clean_graph_asset_manifest"]["asset_source_tier"], "production_graph_assets")
        self.assertTrue(result["target_results"])
        first_target = result["target_results"][0]
        self.assertIsNotNone(first_target["attacked_graph_asset_manifest"])
        self.assertEqual(first_target["attacked_graph_asset_manifest"]["asset_source_tier"], "production_graph_assets")
        self.assertIsNotNone(first_target["incremental_graph_asset_manifest"])
        self.assertGreaterEqual(first_target["incremental_graph_asset_manifest"]["changed_edge_keys"], 0)

    def test_run_adressa_glocim_stage1_evaluation_resolves_graph_asset_source_from_config(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        config["graph_asset_source"] = "production_graph_assets"
        with TemporaryDirectory() as temp_dir:
            data_dir = self._write_toy_adressa_dataset(Path(temp_dir))
            result = run_adressa_glocim_stage1_evaluation(
                data_dir=data_dir,
                config=config,
                top_k=2,
                num_targets=1,
                max_raw_files=1,
                max_events=200,
                max_context_items=2,
                include_runtime_manifest=False,
                graph_asset_source="auto",
            )

        self.assertEqual(result["graph_asset_source_manifest"]["graph_asset_source"], "production_graph_assets")

    def test_demo_parser_defaults_match_stage1_expectations(self) -> None:
        parser = build_arg_parser()
        args = parser.parse_args([])
        self.assertEqual(args.top_k, 10)
        self.assertEqual(args.num_targets, 1)
        self.assertIn("artifacts/glocim_stage1/demo_glocim_on_adressa.json", args.output)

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
            {"eventId": 8, "time": 1483228302, "userId": "u4", "sessionStart": True, "sessionStop": True, "id": "raw-z", "canonicalUrl": "http://adressa.no/z", "url": "http://adressa.no/z", "title": "Title Z", "category1": "news|z"},
        ]
        (root / "raw" / "one_week" / "20170101").write_text(
            "\n".join(json.dumps(event) for event in raw_events) + "\n",
            encoding="utf-8",
        )
        return root


if __name__ == "__main__":
    unittest.main()
