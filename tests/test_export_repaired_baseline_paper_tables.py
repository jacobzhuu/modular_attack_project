"""Tests for exporting repaired baseline paper tables from a saved bundle."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from experiments.export_repaired_baseline_paper_tables import export_repaired_baseline_paper_tables


class ExportRepairedBaselinePaperTablesTest(unittest.TestCase):
    """Verify repaired baseline paper-table export works on an existing bundle."""

    def test_export_repaired_baseline_tables(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        source_bundle = (
            project_root
            / "artifacts"
            / "baseline_comparison_repaired"
            / "repaired_baseline_comparison_bundle.json"
        )
        if not source_bundle.exists():
            self.skipTest("repaired baseline bundle is not available")

        with tempfile.TemporaryDirectory() as tmp_dir:
            output_dir = Path(tmp_dir) / "paper_tables"
            manifest = export_repaired_baseline_paper_tables(
                bundle_path=source_bundle,
                output_dir=output_dir,
            )

            self.assertTrue((output_dir / "table_repaired_baseline_main_budget2.csv").exists())
            self.assertTrue((output_dir / "table_repaired_baseline_main_budget3.csv").exists())
            self.assertTrue((output_dir / "table_repaired_baseline_summary.json").exists())
            summary = json.loads((output_dir / "table_repaired_baseline_summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["default_ours_method_key"], "ours_target_boost_low")
            self.assertEqual(summary["default_ours_paper_label"], "Ours (repaired default)")
            self.assertEqual(summary["main_budget_default_ours_label"], "Ours (repaired default)")
            self.assertEqual(summary["main_budget_point"], 2)
            self.assertEqual(manifest["generated_files"][0], "table_repaired_baseline_main_budget2.csv")


if __name__ == "__main__":
    unittest.main()
