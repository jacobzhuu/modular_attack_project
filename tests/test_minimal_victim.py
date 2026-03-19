"""Tests for the first Adressa minimal victim baseline."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

from wrappers.victim_baseline_wrapper import (
    build_unique_alignment_maps,
    evaluate_minimal_victim_baseline,
    map_interactions_to_processed_universe,
    run_adressa_minimal_victim_evaluation,
)


class MinimalVictimBaselineTest(unittest.TestCase):
    """Verify the current Adressa victim baseline stays auditable and callable."""

    def test_formal_similarity_normalizes_by_item_popularity(self) -> None:
        graph_inputs = {
            "graph_edges": [
                {"src": "ctx", "dst": "popular", "weight": 10, "time_bucket": 0},
                {"src": "ctx", "dst": "niche", "weight": 2, "time_bucket": 0},
            ],
            "graph_nodes": [
                {"node_id": "ctx", "node_type": "item", "weight": 10},
                {"node_id": "popular", "node_type": "item", "weight": 100},
                {"node_id": "niche", "node_type": "item", "weight": 2},
            ],
        }

        metrics = evaluate_minimal_victim_baseline(
            clean_graph_inputs=graph_inputs,
            attacked_graph_inputs=graph_inputs,
            evaluation_cases=[{"case_id": 0, "context_items": ["ctx"], "positive_item": "niche"}],
            candidate_universe=["ctx", "popular", "niche"],
            target_item="niche",
            top_k=1,
        )

        self.assertEqual(metrics["clean"]["target_hr_at_k"], 1.0)
        self.assertEqual(metrics["clean"]["average_target_rank"], 1.0)

    def test_stronger_academic_victim_prefers_multi_context_shortlist_support(self) -> None:
        graph_inputs = {
            "graph_edges": [
                {"src": "c1", "dst": "shared", "weight": 2, "time_bucket": 0},
                {"src": "c2", "dst": "shared", "weight": 2, "time_bucket": 0},
                {"src": "c1", "dst": "single_left", "weight": 5, "time_bucket": 0},
                {"src": "c2", "dst": "single_right", "weight": 5, "time_bucket": 0},
            ],
            "graph_nodes": [
                {"node_id": "c1", "node_type": "item", "weight": 100},
                {"node_id": "c2", "node_type": "item", "weight": 100},
                {"node_id": "shared", "node_type": "item", "weight": 100},
                {"node_id": "single_left", "node_type": "item", "weight": 100},
                {"node_id": "single_right", "node_type": "item", "weight": 100},
            ],
        }

        metrics = evaluate_minimal_victim_baseline(
            clean_graph_inputs=graph_inputs,
            attacked_graph_inputs=graph_inputs,
            evaluation_cases=[{"case_id": 0, "context_items": ["c1", "c2"], "positive_item": "shared"}],
            candidate_universe=["c1", "c2", "shared", "single_left", "single_right"],
            target_item="shared",
            top_k=1,
            victim_config={"victim_item_to_item_top_n": 2},
        )

        self.assertEqual(metrics["clean"]["target_hr_at_k"], 1.0)
        self.assertEqual(metrics["clean"]["average_target_rank"], 1.0)

    def test_unique_alignment_maps_keep_only_one_to_one_pairs(self) -> None:
        report = {
            "alignments": [
                {
                    "status": "matched",
                    "raw_item_id": "raw-a",
                    "processed_news_id": "1",
                    "match_field": "exact_title",
                },
                {
                    "status": "matched",
                    "raw_item_id": "raw-b",
                    "processed_news_id": "1",
                    "match_field": "exact_title",
                },
                {
                    "status": "matched",
                    "raw_item_id": "raw-c",
                    "processed_news_id": "2",
                    "match_field": "normalized_title",
                },
            ]
        }

        unique_maps = build_unique_alignment_maps(report)
        self.assertEqual(unique_maps["raw_to_processed"], {"raw-c": "2"})
        self.assertEqual(unique_maps["processed_to_raw"], {"2": "raw-c"})
        self.assertEqual(unique_maps["mapping_manifest"]["matched_pairs"], 3)
        self.assertEqual(unique_maps["mapping_manifest"]["unique_pairs"], 1)
        self.assertEqual(unique_maps["mapping_manifest"]["excluded_non_unique_pairs"], 2)

        mapped = map_interactions_to_processed_universe(
            interactions=[
                {"user_id": "u1", "item_id": "raw-a", "timestamp": 1},
                {"user_id": "u1", "item_id": "raw-c", "timestamp": 2},
            ],
            raw_to_processed=unique_maps["raw_to_processed"],
        )
        self.assertEqual(mapped["mapping_manifest"]["mapped_records"], 1)
        self.assertEqual(mapped["mapping_manifest"]["dropped_records"], 1)
        self.assertEqual(mapped["mapped_interactions"][0]["item_id"], "2")
        self.assertEqual(mapped["mapping_manifest"]["dropped_examples"][0]["reason"], "unresolved_raw_item_id")

    def test_run_minimal_victim_baseline_on_real_adressa_sample(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        data_dir = project_root / "data" / "adressa"
        if not data_dir.exists():
            self.skipTest("Adressa data directory is not available")

        config = json.loads((project_root / "configs" / "adressa_default.json").read_text(encoding="utf-8"))
        result = run_adressa_minimal_victim_evaluation(
            data_dir=data_dir,
            config=config,
            top_k=10,
            max_raw_files=2,
            max_events=40000,
        )

        required_fields = {
            "alignment_report",
            "unique_mapping_manifest",
            "candidate_universe",
            "victim_manifest",
            "target_spec",
            "metrics",
            "attack_pipeline_output",
            "clean_graph_bundle",
            "attacked_graph_bundle",
        }
        self.assertTrue(required_fields.issubset(result.keys()))
        self.assertGreater(result["candidate_universe_size"], 0)
        self.assertEqual(
            result["unique_mapping_manifest"]["unique_pairs"],
            result["candidate_universe_size"],
        )
        self.assertEqual(result["injected_mapping_manifest"]["dropped_records"], 0)
        self.assertEqual(
            result["clean_graph_bundle"]["graph_inputs"]["graph_builder_manifest"]["time_bucket_mode"],
            "fixed_window",
        )
        self.assertEqual(
            result["attacked_graph_bundle"]["graph_inputs"]["graph_builder_manifest"]["bucket_size"],
            1800,
        )
        self.assertEqual(
            result["victim_manifest"]["victim_model"],
            "stronger_academic_co_visitation_recommender",
        )
        clean_metrics = result["metrics"]["clean"]
        attacked_metrics = result["metrics"]["attacked"]
        self.assertEqual(clean_metrics["top_k"], 10)
        self.assertGreater(attacked_metrics["target_ndcg_at_k"], clean_metrics["target_ndcg_at_k"])
        self.assertLess(attacked_metrics["average_target_rank"], clean_metrics["average_target_rank"])
        self.assertGreater(
            result["attacked_graph_bundle"]["graph_update_manifest"]["merged_num_records"],
            result["clean_graph_bundle"]["graph_update_manifest"]["merged_num_records"],
        )


if __name__ == "__main__":
    unittest.main()
