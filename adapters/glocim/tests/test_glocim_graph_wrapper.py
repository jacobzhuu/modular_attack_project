"""Tests for the staged GLoCIM graph wrapper."""

from __future__ import annotations

import json
from pathlib import Path
import pickle
import sys
from tempfile import TemporaryDirectory
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from adapters.glocim.wrappers.glocim_graph_wrapper import (
    build_glocim_graph_bundle,
    build_glocim_graph_bundle_from_assets,
    load_glocim_graph_assets,
)


class GLoCIMGraphWrapperTest(unittest.TestCase):
    """Verify multi-hop graph bundles stay small and auditable."""

    def test_build_graph_bundle_collects_multi_hop_neighbors(self) -> None:
        neighbor_dict = {
            1: [3, 4],
            2: [4, 5],
            3: [6],
            4: [7],
            5: [8],
        }

        bundle = build_glocim_graph_bundle(
            click_history_ids=[1, 2],
            neighbor_dict=neighbor_dict,
            k_hops=2,
            num_neighbors=2,
        )

        self.assertEqual(bundle["mapping_idx"], [0, 1])
        self.assertEqual(bundle["hop_nodes"][0]["node_ids"], [3, 4, 5])
        self.assertEqual(bundle["hop_nodes"][1]["node_ids"], [6, 7, 8])
        self.assertEqual(bundle["graph_manifest"]["num_graph_nodes"], 8)
        self.assertEqual(bundle["graph_manifest"]["num_graph_edges"], 7)

    def test_load_graph_assets_supports_production_aliases(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            payloads = {
                "news_neighbor_dict.bin": {1: [2, 3], 2: [1], 3: [1]},
                "trimmed_news_neighbors_dict.bin": {1: [2, 3, 0], 2: [1, 0, 0], 3: [1, 0, 0]},
                "news_dict.bin": {1: "n1", 2: "n2", 3: "n3"},
                "news_category_dict.bin": {1: "c1", 2: "c2", 3: "c3"},
                "news_outputs_dict.bin": {1: {"weighted_degree": 2.0}},
                "history_to_subgraph.bin": {1: {"center_id": 1, "neighbor_ids": [2, 3], "num_subgraph_edges": 2}},
            }
            for file_name, payload in payloads.items():
                with (root / file_name).open("wb") as handle:
                    pickle.dump(payload, handle)
            (root / "graph_asset_manifest.json").write_text(
                json.dumps({"asset_source_tier": "production_graph_assets"}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

            bundle = load_glocim_graph_assets(root, include_news_outputs_lookup=True)

            self.assertEqual(bundle["neighbor_dict"], payloads["news_neighbor_dict.bin"])
            self.assertEqual(bundle["trimmed_neighbors_dict"], payloads["trimmed_news_neighbors_dict.bin"])
            self.assertIn("news_outputs_lookup", bundle)
            self.assertEqual(bundle["graph_asset_manifest"]["asset_source_tier"], "production_graph_assets")
            self.assertEqual(bundle["graph_asset_manifest"]["history_to_subgraph_size"], 1)

    def test_build_graph_bundle_from_assets_uses_production_source(self) -> None:
        graph_assets = {
            "neighbor_dict": {
                1: [3, 4],
                2: [4, 5],
                3: [6],
                4: [7],
                5: [8],
            }
        }
        bundle = build_glocim_graph_bundle_from_assets(
            click_history_ids=[1, 2],
            graph_assets=graph_assets,
            k_hops=2,
            num_neighbors=2,
        )

        self.assertEqual(bundle["mapping_idx"], [0, 1])
        self.assertEqual(bundle["hop_nodes"][0]["node_ids"], [3, 4, 5])
        self.assertEqual(bundle["graph_manifest"]["edge_source"], "production_graph_assets")


if __name__ == "__main__":
    unittest.main()
