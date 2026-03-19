"""Tests for the Phase-4 production budget alignment report export."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.report_budget_alignment_production import export_budget_alignment_production_report


class BudgetAlignmentProductionReportTest(unittest.TestCase):
    """Verify the production budget-alignment report exports required assets."""

    def test_export_budget_alignment_production_report(self) -> None:
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "budget_alignment"
            manifest = export_budget_alignment_production_report(output_dir=output_dir)

            self.assertEqual(manifest["report_name"], "budget_alignment_production")
            expected = {
                "budget_alignment_production_bundle.json",
                "budget_alignment_production_manifest.json",
                "budget_alignment_production_summary.csv",
                "budget_alignment_production_window_budget_table.csv",
            }
            existing = {path.name for path in output_dir.iterdir() if path.is_file()}
            self.assertTrue(expected.issubset(existing))


if __name__ == "__main__":
    unittest.main()
