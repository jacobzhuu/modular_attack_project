"""Tests for the production graph asset builder wrapper."""

from __future__ import annotations

import json
import pickle
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from wrappers.production_graph_builder import (
    build_production_graph_assets,
    export_production_graph_assets,
)


class ProductionGraphBuilderTest(unittest.TestCase):
    """Verify production graph assets are generated and exportable."""

    def test_build_production_graph_assets_outputs_required_fields(self) -> None:
        bundle = build_production_graph_assets(
            interactions=self._toy_interactions(),
            config={"trimmed_neighbor_size": 2, "history_subgraph_neighbor_size": 4},
            asset_role="clean",
        )

        self.assertIn("neighbor_dict", bundle)
        self.assertIn("trimmed_neighbors_dict", bundle)
        self.assertIn("news_outputs_lookup", bundle)
        self.assertIn("history_to_subgraph", bundle)
        self.assertIn("graph_asset_manifest", bundle)
        self.assertIn("item_to_index", bundle)
        self.assertIn("index_to_item", bundle)
        self.assertIn("news_dict", bundle)
        self.assertIn("news_category_dict", bundle)

        item_indices = {int(index) for index in bundle["index_to_item"].keys()}
        self.assertEqual(item_indices, set(bundle["neighbor_dict"].keys()))
        self.assertEqual(item_indices, set(bundle["trimmed_neighbors_dict"].keys()))
        self.assertEqual(item_indices, set(bundle["history_to_subgraph"].keys()))
        self.assertEqual(item_indices, set(bundle["news_outputs_lookup"].keys()))

        for neighbors in bundle["trimmed_neighbors_dict"].values():
            self.assertEqual(len(neighbors), 2)
        for row in bundle["history_to_subgraph"].values():
            self.assertIn("center_id", row)
            self.assertIn("neighbor_ids", row)
            self.assertIn("num_subgraph_edges", row)
            self.assertIn("strongest_time_bucket", row)
            self.assertLessEqual(len(row["neighbor_ids"]), 4)

        manifest = bundle["graph_asset_manifest"]
        self.assertEqual(manifest["asset_role"], "clean")
        self.assertEqual(manifest["asset_source_tier"], "production_graph_assets")
        self.assertTrue(manifest["shared_asset_source_for_proxy_and_direct"])

    def test_export_production_graph_assets_writes_expected_files(self) -> None:
        bundle = build_production_graph_assets(
            interactions=self._toy_interactions(),
            config={"trimmed_neighbor_size": 3},
            asset_role="attacked",
        )
        with TemporaryDirectory() as temp_dir:
            export = export_production_graph_assets(bundle, Path(temp_dir))

            self.assertEqual(export["graph_asset_manifest"]["asset_role"], "attacked")
            paths = {key: Path(value) for key, value in export["asset_paths"].items()}
            for path in paths.values():
                self.assertTrue(path.exists(), msg=f"missing exported asset: {path}")

            with paths["news_neighbor_dict"].open("rb") as handle:
                loaded_neighbor_dict = pickle.load(handle)
            self.assertEqual(loaded_neighbor_dict, bundle["neighbor_dict"])

            loaded_manifest = json.loads(paths["graph_asset_manifest"].read_text(encoding="utf-8"))
            self.assertEqual(loaded_manifest["asset_role"], "attacked")
            self.assertEqual(loaded_manifest["asset_source_tier"], "production_graph_assets")

    @staticmethod
    def _toy_interactions() -> list[dict[str, object]]:
        return [
            {"user_id": "u1", "item_id": "i1", "timestamp": 1, "category": "news/a"},
            {"user_id": "u1", "item_id": "i2", "timestamp": 2, "category": "news/b"},
            {"user_id": "u2", "item_id": "i2", "timestamp": 3, "category": "news/b"},
            {"user_id": "u2", "item_id": "i3", "timestamp": 4, "category": "news/c"},
            {"user_id": "u3", "item_id": "i1", "timestamp": 5, "category": "news/a"},
            {"user_id": "u3", "item_id": "i3", "timestamp": 6, "category": "news/c"},
            {"user_id": "u4", "item_id": "i4", "timestamp": 7, "category": "news/d"},
        ]


if __name__ == "__main__":
    unittest.main()
