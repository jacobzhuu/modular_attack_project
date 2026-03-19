"""Tests for exporting paper-ready GLoCIM second-victim tables from saved artifacts."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from experiments.export_glocim_second_victim_paper_tables import (
    export_glocim_second_victim_paper_tables,
)


class ExportGLoCIMSecondVictimPaperTablesTest(unittest.TestCase):
    """Verify the paper-table export works when stage-2 artifacts already exist."""

    def test_export_glocim_second_victim_tables(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        required_paths = [
            project_root / "artifacts" / "glocim_stage2" / "glocim_stage2_fixedpoint_bundle.json",
            project_root / "artifacts" / "glocim_stage2_top5" / "glocim_stage2_fixedpoint_bundle.json",
            project_root / "artifacts" / "glocim_stage2_deepening" / "operating_point_sweep" / "glocim_operating_point_sweep_bundle.json",
            project_root / "artifacts" / "glocim_stage2_deepening" / "same_target_rows" / "glocim_same_target_rows_bundle.json",
            project_root / "artifacts" / "glocim_stage2_deepening" / "per_target_breakdown" / "glocim_per_target_breakdown_bundle.json",
            project_root / "artifacts" / "glocim_stage2_deepening" / "proxy_calibration" / "glocim_proxy_calibration_bundle.json",
        ]
        if not all(path.exists() for path in required_paths):
            self.skipTest("GLoCIM stage-2 artifacts are not all available")

        with tempfile.TemporaryDirectory() as tmp_dir:
            output_dir = Path(tmp_dir) / "paper_tables"
            manifest = export_glocim_second_victim_paper_tables(output_dir=output_dir)

            self.assertTrue((output_dir / "table_glocim_second_victim_strongest_budget2.csv").exists())
            self.assertTrue((output_dir / "table_glocim_second_victim_top5_budget2.csv").exists())
            self.assertTrue((output_dir / "table_glocim_second_victim_summary.json").exists())
            summary = json.loads((output_dir / "table_glocim_second_victim_summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["victim_name"], "glocim_proxy_victim")
            self.assertEqual(summary["budget_point"], 2)
            self.assertEqual(summary["default_ours_method"], "Ours (repaired default)")
            self.assertEqual(manifest["generated_files"][0], "table_glocim_second_victim_strongest_budget2.csv")


if __name__ == "__main__":
    unittest.main()
