"""Tests for GLoCIM runtime manifest compatibility and runtime bundle fields."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from adapters.glocim.wrappers.glocim_loader_wrapper import (
    build_glocim_runtime_manifest,
    build_glocim_victim_runtime_bundle,
)


class GLoCIMRuntimeManifestTest(unittest.TestCase):
    """Verify runtime manifest records compatibility/checkpoint/config provenance."""

    def test_runtime_manifest_records_checkpoint_dataset_compatibility(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self._write_minimal_glocim_layout(root, dataset_name="MINDsmall")
            (root / "checkpoint" / "GLORY_MINDlarge_default_auc0.88.pth").write_text("", encoding="utf-8")

            manifest = build_glocim_runtime_manifest(glocim_root=root, config_name="small")
            compatibility = manifest["compatibility_report"]

            self.assertEqual(compatibility["dataset_name"], "MINDsmall")
            self.assertTrue(compatibility["checkpoint_selected"])
            self.assertFalse(compatibility["checkpoint_dataset_matches_config"])
            self.assertIn("checkpoint_dataset_mismatch", compatibility["issues"])
            self.assertFalse(manifest["ready_for_direct_victim_inference"])

    def test_runtime_bundle_includes_compatibility_and_config_manifest(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            self._write_minimal_glocim_layout(root, dataset_name="MINDsmall")
            (root / "checkpoint" / "GLORY_MINDsmall_default_auc0.88.pth").write_text("", encoding="utf-8")

            bundle = build_glocim_victim_runtime_bundle(glocim_root=root, config_name="small")
            dependency_manifest = bundle["dependency_manifest"]
            self.assertIn("compatibility_report", dependency_manifest)
            self.assertIn("config_manifest", dependency_manifest)
            self.assertEqual(dependency_manifest["config_manifest"]["config_name"], "small")
            self.assertEqual(dependency_manifest["config_manifest"]["dataset_name"], "MINDsmall")
            self.assertEqual(bundle["runtime_name"], "GLORY")

    @staticmethod
    def _write_minimal_glocim_layout(root: Path, dataset_name: str) -> None:
        (root / "configs" / "model").mkdir(parents=True)
        (root / "configs" / "dataset").mkdir(parents=True)
        (root / "configs" / "path").mkdir(parents=True)
        (root / "checkpoint").mkdir(parents=True)
        (root / "src").mkdir(parents=True)
        (root / "data" / dataset_name / "train").mkdir(parents=True)
        (root / "data" / dataset_name / "val").mkdir(parents=True)
        (root / "data" / dataset_name / "test").mkdir(parents=True)

        (root / "configs" / "default.yaml").write_text("seed: 7\n", encoding="utf-8")
        (root / "configs" / "small.yaml").write_text(
            f"dataset:\n  dataset_name: {dataset_name}\n",
            encoding="utf-8",
        )
        (root / "configs" / "model" / "default.yaml").write_text(
            "model:\n  num_neighbors: 8\n  k_hops: 2\n",
            encoding="utf-8",
        )
        (root / "configs" / "model" / "GLORY.yaml").write_text(
            "model:\n  model_name: GLORY\n",
            encoding="utf-8",
        )
        (root / "configs" / "dataset" / f"{dataset_name}.yaml").write_text(
            f"dataset:\n  dataset_dir: ${{path.data_dir}}/{dataset_name}\n",
            encoding="utf-8",
        )
        (root / "configs" / "path" / "default.yaml").write_text(
            "path:\n  root_dir: ${oc.env:PROJECT_ROOT}\n  data_dir: ${path.root_dir}/data\n  ckp_dir: ${path.root_dir}/checkpoint\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    unittest.main()
