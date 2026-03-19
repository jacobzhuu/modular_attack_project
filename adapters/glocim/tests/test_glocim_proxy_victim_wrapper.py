"""Tests for the staged glocim_proxy_victim wrapper."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from adapters.glocim.wrappers.glocim_proxy_victim_wrapper import (
    evaluate_glocim_proxy_victim_baseline,
    run_adressa_glocim_proxy_victim_evaluation,
)
from wrappers.production_graph_builder import build_production_graph_assets


class GLoCIMProxyVictimWrapperTest(unittest.TestCase):
    """Verify the second proxy victim route stays callable."""

    def test_evaluate_proxy_victim_baseline_returns_clean_vs_attacked_metrics(self) -> None:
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

        result = evaluate_glocim_proxy_victim_baseline(
            clean_graph_inputs=clean_graph_inputs,
            attacked_graph_inputs=attacked_graph_inputs,
            evaluation_cases=evaluation_cases,
            candidate_universe=["1", "3", "4", "5"],
            target_item="5",
            top_k=1,
        )

        self.assertEqual(result["scoring_manifest"]["victim_name"], "glocim_proxy_victim")
        self.assertEqual(result["scoring_manifest"]["path_role"], "fallback_proxy")
        self.assertEqual(result["clean"]["top_k"], 1)
        self.assertGreater(result["attacked"]["target_hr_at_k"], result["clean"]["target_hr_at_k"])

    def test_evaluate_proxy_victim_baseline_supports_production_graph_assets(self) -> None:
        clean_interactions = [
            {"user_id": "u1", "item_id": "1", "timestamp": 1, "category": "news/a"},
            {"user_id": "u1", "item_id": "2", "timestamp": 2, "category": "news/b"},
            {"user_id": "u2", "item_id": "2", "timestamp": 3, "category": "news/b"},
            {"user_id": "u2", "item_id": "3", "timestamp": 4, "category": "news/c"},
            {"user_id": "u3", "item_id": "1", "timestamp": 5, "category": "news/a"},
            {"user_id": "u3", "item_id": "3", "timestamp": 6, "category": "news/c"},
        ]
        attacked_interactions = clean_interactions + [
            {"user_id": "attack_1", "item_id": "1", "timestamp": 7, "category": "news/a"},
            {"user_id": "attack_1", "item_id": "4", "timestamp": 8, "category": "news/d"},
            {"user_id": "attack_2", "item_id": "3", "timestamp": 9, "category": "news/c"},
            {"user_id": "attack_2", "item_id": "4", "timestamp": 10, "category": "news/d"},
        ]
        clean_assets = build_production_graph_assets(clean_interactions, config={"trimmed_neighbor_size": 3})
        attacked_assets = build_production_graph_assets(
            attacked_interactions,
            config={"trimmed_neighbor_size": 3},
            asset_role="attacked",
        )

        result = evaluate_glocim_proxy_victim_baseline(
            clean_graph_inputs=clean_assets["graph_inputs"],
            attacked_graph_inputs=attacked_assets["graph_inputs"],
            evaluation_cases=[{"case_id": 0, "context_items": ["1", "3"], "positive_item": "4"}],
            candidate_universe=["1", "2", "3", "4"],
            target_item="4",
            top_k=1,
            clean_graph_assets=clean_assets,
            attacked_graph_assets=attacked_assets,
        )

        self.assertEqual(result["scoring_manifest"]["graph_view"], "production_graph_assets")

    def test_run_adressa_proxy_victim_evaluation_runs_on_toy_dataset(self) -> None:
        modular_project_root = Path("/home/zhuzy/projects/modular_attack_project")
        with TemporaryDirectory() as temp_dir:
            data_dir = self._write_toy_adressa_dataset(Path(temp_dir))
            config = json.loads((modular_project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
            result = run_adressa_glocim_proxy_victim_evaluation(
                data_dir=data_dir,
                config=config,
                top_k=2,
                max_raw_files=1,
                max_events=100,
                modular_project_root=modular_project_root,
            )

        self.assertEqual(result["victim_name"], "glocim_proxy_victim")
        self.assertEqual(result["scoring_path_manifest"]["path_type"], "proxy")
        self.assertIn("clean", result["metrics"])
        self.assertIn("attacked", result["metrics"])
        self.assertIn("delta", result["metrics"])
        self.assertEqual(result["metrics"]["clean"]["top_k"], 2)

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
        ]
        (root / "raw" / "one_week" / "20170101").write_text(
            "\n".join(json.dumps(event) for event in raw_events) + "\n",
            encoding="utf-8",
        )
        return root


if __name__ == "__main__":
    unittest.main()
