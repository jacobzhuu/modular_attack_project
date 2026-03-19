"""Tests for direct-runtime-first GLoCIM victim path."""

from __future__ import annotations

import pickle
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from adapters.glocim.wrappers.glocim_chain_wrapper import build_glocim_chain_bundle
from adapters.glocim.wrappers.glocim_graph_wrapper import build_glocim_graph_bundle
from adapters.glocim.wrappers.glocim_victim_wrapper import rank_candidates_with_glocim_victim
from experiments.report_glocim_direct_runtime_smoke import build_arg_parser
from victims.glocim_direct_victim_gateway import (
    evaluate_glocim_direct_runtime_on_graphs,
    run_adressa_glocim_direct_runtime_smoke,
)
from wrappers.production_graph_builder import build_production_graph_assets


class GLoCIMDirectRuntimeTest(unittest.TestCase):
    """Verify direct mode scoring and fallback behavior."""

    def test_rank_candidates_uses_direct_runtime_when_ready(self) -> None:
        neighbor_dict = {1: [3, 4], 2: [4, 3], 3: [1], 4: [2]}
        trimmed_neighbors = {1: [3, 4, 0], 2: [4, 3, 0], 3: [1, 0, 0], 4: [2, 0, 0]}

        graph_bundle = build_glocim_graph_bundle(
            click_history_ids=[1, 2],
            neighbor_dict=neighbor_dict,
            k_hops=1,
            num_neighbors=2,
        )
        chain_bundle = build_glocim_chain_bundle(
            click_history_ids=[1, 2],
            trimmed_neighbors_dict=trimmed_neighbors,
            long_chain_len=3,
        )

        with TemporaryDirectory() as temp_dir:
            checkpoint_path = Path(temp_dir) / "GLORY_MINDsmall_default_auc0.90.pth"
            with checkpoint_path.open("wb") as handle:
                pickle.dump(
                    {
                        "item_embeddings": {
                            1: [1.0, 0.0],
                            2: [1.0, 0.0],
                            3: [0.0, 1.0],
                            4: [1.0, 0.0],
                        },
                        "item_bias": {4: 0.1, 3: 0.0},
                    },
                    handle,
                )
            runtime_manifest = {
                "ready_for_direct_victim_inference": True,
                "config_name": "small",
                "config": {"dataset": {"dataset_name": "MINDsmall"}},
                "selected_checkpoint": {"path": str(checkpoint_path), "dataset_hint": "MINDsmall"},
                "compatibility_report": {"compatible": True, "issues": []},
            }
            result = rank_candidates_with_glocim_victim(
                click_history_ids=[1, 2],
                candidate_ids=[3, 4],
                neighbor_dict=neighbor_dict,
                trimmed_neighbors_dict=trimmed_neighbors,
                graph_bundle=graph_bundle,
                chain_bundle=chain_bundle,
                runtime_manifest=runtime_manifest,
                scoring_mode="auto",
            )

        self.assertEqual(result["execution_mode"], "direct_glory_validation")
        self.assertEqual(result["ranked_candidates"][0], 4)
        self.assertEqual(result["victim_manifest"]["status"], "scored")

    def test_rank_candidates_blocks_when_direct_required_and_unavailable(self) -> None:
        result = rank_candidates_with_glocim_victim(
            click_history_ids=[1],
            candidate_ids=[2, 3],
            neighbor_dict={1: [2, 3]},
            trimmed_neighbors_dict={1: [2, 3, 0]},
            runtime_manifest={"ready_for_direct_victim_inference": False, "compatibility_report": {"issues": ["x"]}},
            scoring_mode="direct_glory_validation",
            config={"allow_proxy_fallback": False},
        )

        self.assertEqual(result["execution_mode"], "direct_glory_unavailable")
        self.assertEqual(result["victim_manifest"]["status"], "blocked")

    def test_evaluate_direct_runtime_on_graphs_produces_candidate_scores(self) -> None:
        clean_assets = build_production_graph_assets(
            interactions=[
                {"user_id": "u1", "item_id": "1", "timestamp": 1, "category": "a"},
                {"user_id": "u1", "item_id": "2", "timestamp": 2, "category": "b"},
                {"user_id": "u2", "item_id": "2", "timestamp": 3, "category": "b"},
                {"user_id": "u2", "item_id": "3", "timestamp": 4, "category": "c"},
            ]
        )
        attacked_assets = build_production_graph_assets(
            interactions=[
                {"user_id": "u1", "item_id": "1", "timestamp": 1, "category": "a"},
                {"user_id": "u1", "item_id": "2", "timestamp": 2, "category": "b"},
                {"user_id": "u2", "item_id": "2", "timestamp": 3, "category": "b"},
                {"user_id": "u2", "item_id": "3", "timestamp": 4, "category": "c"},
                {"user_id": "attack_1", "item_id": "1", "timestamp": 5, "category": "a"},
                {"user_id": "attack_1", "item_id": "4", "timestamp": 6, "category": "d"},
            ],
            asset_role="attacked",
        )

        with TemporaryDirectory() as temp_dir:
            checkpoint_path = Path(temp_dir) / "GLORY_MINDsmall_default_auc0.91.pth"
            with checkpoint_path.open("wb") as handle:
                pickle.dump(
                    {
                        "item_embeddings": {
                            1: [1.0, 0.0],
                            2: [1.0, 0.0],
                            3: [0.0, 1.0],
                            4: [1.0, 0.0],
                        }
                    },
                    handle,
                )
            runtime_manifest = {
                "ready_for_direct_victim_inference": True,
                "config_name": "small",
                "config": {"dataset": {"dataset_name": "MINDsmall"}},
                "selected_checkpoint": {"path": str(checkpoint_path), "dataset_hint": "MINDsmall"},
                "compatibility_report": {"compatible": True, "issues": []},
            }

            result = evaluate_glocim_direct_runtime_on_graphs(
                clean_graph_inputs=clean_assets["graph_inputs"],
                attacked_graph_inputs=attacked_assets["graph_inputs"],
                evaluation_cases=[{"case_id": 0, "context_items": ["1", "2"], "positive_item": "4"}],
                candidate_universe=["1", "2", "3", "4"],
                target_item="4",
                runtime_manifest=runtime_manifest,
                top_k=1,
                clean_graph_assets=clean_assets,
                attacked_graph_assets=attacked_assets,
            )

        self.assertTrue(result["direct_runtime_used"])
        self.assertEqual(result["metrics"]["scoring_manifest"]["path_type"], "direct")

    def test_direct_gateway_falls_back_only_when_runtime_unavailable(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            data_dir = self._write_toy_adressa_dataset(root / "data")
            runtime_manifest = {
                "ready_for_direct_victim_inference": False,
                "compatibility_report": {"issues": ["runtime_not_ready_for_direct_inference"]},
                "config": {"dataset": {"dataset_name": "MINDsmall"}},
                "config_name": "small",
            }
            report = run_adressa_glocim_direct_runtime_smoke(
                data_dir=data_dir,
                config={},
                top_k=2,
                num_targets=1,
                max_raw_files=1,
                max_events=200,
                max_context_items=2,
                runtime_manifest=runtime_manifest,
            )

        self.assertEqual(report["direct_runtime_summary"]["direct_runtime_used_count"], 0)
        self.assertEqual(report["direct_runtime_summary"]["proxy_fallback_count"], 1)

    def test_direct_gateway_uses_direct_runtime_when_ready(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            data_dir = self._write_toy_adressa_dataset(root / "data")
            checkpoint_path = root / "GLORY_MINDsmall_default_auc0.95.pth"
            with checkpoint_path.open("wb") as handle:
                pickle.dump(
                    {
                        "item_embeddings": {
                            1: [1.0, 0.0],
                            2: [1.0, 0.0],
                            3: [0.0, 1.0],
                            4: [1.0, 0.0],
                        },
                    },
                    handle,
                )
            runtime_manifest = {
                "ready_for_direct_victim_inference": True,
                "compatibility_report": {"issues": [], "compatible": True},
                "config": {"dataset": {"dataset_name": "MINDsmall"}},
                "config_name": "small",
                "selected_checkpoint": {"path": str(checkpoint_path), "dataset_hint": "MINDsmall"},
            }
            report = run_adressa_glocim_direct_runtime_smoke(
                data_dir=data_dir,
                config={},
                top_k=2,
                num_targets=1,
                max_raw_files=1,
                max_events=200,
                max_context_items=2,
                runtime_manifest=runtime_manifest,
            )

        self.assertEqual(report["direct_runtime_summary"]["direct_runtime_used_count"], 1)
        self.assertEqual(report["direct_runtime_summary"]["proxy_fallback_count"], 0)

    def test_direct_runtime_smoke_parser_defaults(self) -> None:
        parser = build_arg_parser()
        args = parser.parse_args([])
        self.assertEqual(args.top_k, 10)
        self.assertEqual(args.num_targets, 1)
        self.assertIn("artifacts/glocim_direct_runtime/glocim_direct_runtime_smoke.json", args.output)

    @staticmethod
    def _write_toy_adressa_dataset(root: Path) -> Path:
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
        ]
        (root / "raw" / "one_week" / "20170101").write_text(
            "\n".join(json.dumps(event) for event in raw_events) + "\n",
            encoding="utf-8",
        )
        return root


if __name__ == "__main__":
    unittest.main()
