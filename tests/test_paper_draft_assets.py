"""Smoke tests for frozen paper-export and draft-figure scripts."""

from __future__ import annotations

from pathlib import Path
import unittest

from experiments.export_paper_tables import export_paper_artifacts
from experiments.plot_budget_curve import render_budget_curve_svg
from experiments.plot_tradeoff_curve import render_tradeoff_svg


class PaperDraftAssetsTest(unittest.TestCase):
    """Verify paper tables and draft SVGs can be generated on a small sample."""

    def test_export_and_plot_scripts_run(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        data_dir = project_root / "data" / "adressa"
        if not data_dir.exists():
            self.skipTest("Adressa data directory is not available")

        manifest = export_paper_artifacts(
            project_root=project_root,
            max_raw_files=1,
            max_events=8000,
        )
        budget_svg = render_budget_curve_svg(project_root=project_root)
        tradeoff_svg = render_tradeoff_svg(project_root=project_root)

        self.assertEqual(manifest["budget_axis"]["name"], "sequence_repeats_per_anchor")
        self.assertTrue((project_root / "artifacts" / "paper_tables" / "paper_results_bundle.json").exists())
        self.assertTrue((project_root / "artifacts" / "paper_tables" / "report_phase6_target_gain.csv").exists())
        self.assertTrue((project_root / "artifacts" / "paper_tables" / "report_phase6_topology_footprint.csv").exists())
        self.assertTrue((project_root / "artifacts" / "paper_tables" / "report_phase6_temporal_plausibility.csv").exists())
        self.assertTrue(
            (project_root / "artifacts" / "paper_tables" / "report_phase6_direct_runtime_provenance.json").exists()
        )
        topology_header = (
            project_root / "artifacts" / "paper_tables" / "report_phase6_topology_footprint.csv"
        ).read_text(encoding="utf-8").splitlines()[0]
        for required_field in (
            "changed_edge_keys",
            "changed_edge_ratio",
            "total_edge_weight_delta",
            "session_count_delta",
            "avg_session_length_delta",
            "target_row_ratio",
            "window_entropy_delta",
        ):
            self.assertIn(required_field, topology_header)
        self.assertTrue(budget_svg.exists())
        self.assertTrue(tradeoff_svg.exists())
        self.assertIn("<svg", budget_svg.read_text(encoding="utf-8"))
        self.assertIn("<svg", tradeoff_svg.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
