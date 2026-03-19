"""Tests for incremental production graph-asset update wrapper."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from wrappers.incremental_graph_update_wrapper import (
    build_incremental_graph_asset_update,
    export_incremental_graph_asset_update,
)


class IncrementalGraphUpdateWrapperTest(unittest.TestCase):
    """Verify clean/attacked production assets and incremental manifests."""

    def test_build_incremental_graph_asset_update_tracks_deltas(self) -> None:
        base_rows = self._base_interactions()
        injected_rows = self._injected_interactions()
        attacked_rows = [*base_rows, *injected_rows]

        update = build_incremental_graph_asset_update(
            base_interactions=base_rows,
            injected_interactions=injected_rows,
            attacked_interactions=attacked_rows,
            config={"trimmed_neighbor_size": 2},
        )

        self.assertIn("clean_graph_assets", update)
        self.assertIn("attacked_graph_assets", update)
        self.assertIn("incremental_update_manifest", update)

        manifest = update["incremental_update_manifest"]
        self.assertEqual(manifest["asset_source_tier"], "production_graph_assets")
        self.assertEqual(manifest["base_num_records"], len(base_rows))
        self.assertEqual(manifest["injected_num_records"], len(injected_rows))
        self.assertEqual(manifest["attacked_num_records"], len(attacked_rows))
        self.assertGreaterEqual(int(manifest["changed_edge_keys"]), 2)
        self.assertGreaterEqual(int(manifest["new_edge_keys"]), 1)
        self.assertEqual(int(manifest["removed_edge_keys"]), 0)
        self.assertGreater(float(manifest["total_edge_weight_delta"]), 0.0)
        self.assertGreaterEqual(int(manifest["changed_history_nodes"]), 1)
        self.assertTrue(manifest["proxy_and_direct_share_asset_source"])

        self.assertEqual(update["clean_graph_assets"]["graph_asset_manifest"]["asset_role"], "clean")
        self.assertEqual(update["attacked_graph_assets"]["graph_asset_manifest"]["asset_role"], "attacked")

    def test_export_incremental_graph_asset_update_writes_expected_layout(self) -> None:
        update = build_incremental_graph_asset_update(
            base_interactions=self._base_interactions(),
            injected_interactions=self._injected_interactions(),
            config={"trimmed_neighbor_size": 2},
        )
        with TemporaryDirectory() as temp_dir:
            export = export_incremental_graph_asset_update(update, Path(temp_dir))
            manifest_path = Path(export["incremental_update_manifest_path"])
            self.assertTrue(manifest_path.exists())

            loaded_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(loaded_manifest["asset_source_tier"], "production_graph_assets")
            self.assertIn("clean_graph_asset_manifest", loaded_manifest)
            self.assertIn("attacked_graph_asset_manifest", loaded_manifest)

            clean_manifest_path = Path(export["clean_assets"]["asset_paths"]["graph_asset_manifest"])
            attacked_manifest_path = Path(export["attacked_assets"]["asset_paths"]["graph_asset_manifest"])
            self.assertTrue(clean_manifest_path.exists())
            self.assertTrue(attacked_manifest_path.exists())

    @staticmethod
    def _base_interactions() -> list[dict[str, object]]:
        return [
            {"user_id": "u1", "item_id": "i1", "timestamp": 1, "category": "news/a"},
            {"user_id": "u1", "item_id": "i2", "timestamp": 2, "category": "news/b"},
            {"user_id": "u2", "item_id": "i2", "timestamp": 3, "category": "news/b"},
            {"user_id": "u2", "item_id": "i3", "timestamp": 4, "category": "news/c"},
        ]

    @staticmethod
    def _injected_interactions() -> list[dict[str, object]]:
        return [
            {"user_id": "attack_1", "item_id": "i1", "timestamp": 5, "category": "news/a"},
            {"user_id": "attack_1", "item_id": "i3", "timestamp": 6, "category": "news/c"},
            {"user_id": "attack_2", "item_id": "i1", "timestamp": 7, "category": "news/a"},
            {"user_id": "attack_2", "item_id": "i2", "timestamp": 8, "category": "news/b"},
        ]


if __name__ == "__main__":
    unittest.main()
