"""Tests for the staged GLoCIM loader wrapper."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from adapters.glocim.wrappers.glocim_loader_wrapper import (
    build_glocim_runtime_manifest,
    build_glocim_victim_runtime_bundle,
)


class GLoCIMLoaderWrapperTest(unittest.TestCase):
    """Verify config/checkpoint inspection works without the full runtime."""

    def test_build_runtime_manifest_picks_highest_auc_checkpoint(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "configs" / "model").mkdir(parents=True)
            (root / "configs" / "dataset").mkdir(parents=True)
            (root / "configs" / "path").mkdir(parents=True)
            (root / "checkpoint").mkdir(parents=True)
            (root / "src").mkdir(parents=True)
            (root / "data" / "MINDsmall" / "train").mkdir(parents=True)
            (root / "data" / "MINDsmall" / "val").mkdir(parents=True)
            (root / "data" / "MINDsmall" / "test").mkdir(parents=True)

            (root / "configs" / "default.yaml").write_text("seed: 42\n", encoding="utf-8")
            (root / "configs" / "model" / "default.yaml").write_text(
                "model:\n  num_neighbors: 8\n  k_hops: 2\n  long_chain_len: 6\n",
                encoding="utf-8",
            )
            (root / "configs" / "model" / "GLORY.yaml").write_text(
                "model:\n  model_name: GLORY\n  use_graph: true\n",
                encoding="utf-8",
            )
            (root / "configs" / "small.yaml").write_text(
                "dataset:\n  dataset_name: MINDsmall\n",
                encoding="utf-8",
            )
            (root / "configs" / "dataset" / "MINDsmall.yaml").write_text(
                "dataset:\n  dataset_dir: ${path.data_dir}/MINDsmall\n",
                encoding="utf-8",
            )
            (root / "configs" / "path" / "default.yaml").write_text(
                "path:\n  root_dir: ${oc.env:PROJECT_ROOT}\n  data_dir: ${path.root_dir}/data\n  ckp_dir: ${path.root_dir}/checkpoint\n",
                encoding="utf-8",
            )

            (root / "checkpoint" / "GLORY_MINDsmall_default_auc0.61.pth").write_text("", encoding="utf-8")
            (root / "checkpoint" / "GLORY_MINDsmall_default_auc0.73.pth").write_text("", encoding="utf-8")
            (root / "checkpoint" / "GLORY_MINDsmall_default_auc0.69.pth").write_text("", encoding="utf-8")

            manifest = build_glocim_runtime_manifest(glocim_root=root, config_name="small")

            self.assertEqual(manifest["selected_checkpoint"]["auc"], 0.73)
            self.assertEqual(
                manifest["config"]["dataset"]["dataset_dir"],
                str(root / "data" / "MINDsmall"),
            )
            self.assertFalse(manifest["ready_for_direct_victim_inference"])
            self.assertIn("compatibility_report", manifest)
            self.assertTrue(manifest["compatibility_report"]["checkpoint_dataset_matches_config"])
            self.assertTrue(manifest["path_manifest"]["dataset_dir_exists"])
            self.assertIn("victim_runtime_bundle", manifest)
            self.assertEqual(manifest["victim_runtime_bundle"]["path_type"], "proxy_fallback")

            runtime_bundle = build_glocim_victim_runtime_bundle(glocim_root=root, config_name="small")
            self.assertEqual(runtime_bundle["runtime_name"], "GLORY")
            self.assertFalse(runtime_bundle["ready_for_inference"])


if __name__ == "__main__":
    unittest.main()
