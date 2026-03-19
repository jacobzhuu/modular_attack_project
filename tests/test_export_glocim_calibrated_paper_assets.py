"""Tests for exporting calibrated GLoCIM second-victim paper assets."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from experiments.export_glocim_calibrated_paper_assets import (
    export_glocim_calibrated_paper_assets,
)


class ExportGLoCIMCalibratedPaperAssetsTest(unittest.TestCase):
    """Verify calibrated paper assets can be exported from saved artifacts."""

    def test_export_from_existing_calibrated_artifacts(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        required_paths = [
            project_root
            / "artifacts"
            / "glocim_calibrated_block"
            / "glocim_calibrated_block_strongest_main_table_budget2.csv",
            project_root
            / "artifacts"
            / "glocim_calibrated_block"
            / "glocim_calibrated_block_top5_main_table_budget2.csv",
            project_root / "artifacts" / "glocim_calibrated_block" / "glocim_calibrated_block_bundle.json",
        ]
        if not all(path.exists() for path in required_paths):
            self.skipTest("calibrated GLoCIM artifacts are not all available")

        with tempfile.TemporaryDirectory() as tmp_dir:
            output_dir = Path(tmp_dir) / "paper_tables"
            manifest = export_glocim_calibrated_paper_assets(output_dir=output_dir)

            self.assertTrue((output_dir / "table_glocim_calibrated_strongest_budget2.csv").exists())
            self.assertTrue((output_dir / "table_glocim_calibrated_top5_budget2.csv").exists())
            self.assertTrue((output_dir / "summary_glocim_calibrated_block_budget2.json").exists())
            self.assertTrue((output_dir / "summary_glocim_calibrated_block_budget2.md").exists())
            self.assertTrue((output_dir / "manifest_glocim_calibrated_block_budget2.json").exists())

            summary = json.loads(
                (output_dir / "summary_glocim_calibrated_block_budget2.json").read_text(encoding="utf-8")
            )
            self.assertEqual(summary["victim_name"], "glocim_proxy_victim")
            self.assertEqual(summary["budget_point"], 2)
            self.assertEqual(summary["calibrated_proxy_protocol"]["max_context_items"], 5)
            self.assertEqual(summary["calibrated_proxy_protocol"]["num_neighbors"], 6)
            self.assertEqual(summary["recommended_default_method"], "Ours (repaired default)")
            self.assertEqual(manifest["generated_files"][0], "table_glocim_calibrated_strongest_budget2.csv")

    def test_claim_boundary_doc_contains_required_boundaries(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        claim_boundary_path = (
            project_root / "docs" / "GLOCIM_SECOND_VICTIM_CLAIM_BOUNDARY.md"
        )
        text = claim_boundary_path.read_text(encoding="utf-8")
        self.assertIn("max_context_items = 5", text)
        self.assertIn("num_neighbors = 6", text)
        self.assertIn("不能写", text)
        self.assertIn("Ours-target-boost-high", text)


if __name__ == "__main__":
    unittest.main()
