"""Tests for exporting the project-level paper summary assets."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from experiments.export_paper_master_summary_assets import (
    export_paper_master_summary_assets,
)


class ExportPaperMasterSummaryAssetsTest(unittest.TestCase):
    """Verify the master summary layer reads existing assets and writes one bundle."""

    def test_export_master_summary_assets(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        required_paths = [
            project_root
            / "artifacts"
            / "first_victim_ddsp_comparison"
            / "first_victim_ddsp_bundle.json",
            project_root / "artifacts" / "production_attack_smoke" / "production_attack_smoke_bundle.json",
            project_root / "artifacts" / "paper_tables" / "table_glocim_calibrated_strongest_budget2.csv",
            project_root / "artifacts" / "paper_tables" / "table_glocim_calibrated_top5_budget2.csv",
            project_root / "artifacts" / "paper_tables" / "summary_glocim_calibrated_block_budget2.json",
        ]
        if not all(path.exists() for path in required_paths):
            self.skipTest("required paper assets are not all available")

        with tempfile.TemporaryDirectory() as tmp_dir:
            output_dir = Path(tmp_dir) / "paper_tables"
            manifest = export_paper_master_summary_assets(output_dir=output_dir)

            self.assertTrue((output_dir / "table_main_victim_official_ddsp_budget2.csv").exists())
            self.assertTrue((output_dir / "table_main_victim_official_ddsp_budget3.csv").exists())
            self.assertTrue((output_dir / "table_ddsp_diagnostics_supplementary.csv").exists())
            self.assertTrue((output_dir / "report_phase6_target_gain.csv").exists())
            self.assertTrue((output_dir / "report_phase6_target_gain.json").exists())
            self.assertTrue((output_dir / "report_phase6_topology_footprint.csv").exists())
            self.assertTrue((output_dir / "report_phase6_topology_footprint.json").exists())
            self.assertTrue((output_dir / "report_phase6_temporal_plausibility.csv").exists())
            self.assertTrue((output_dir / "report_phase6_temporal_plausibility.json").exists())
            self.assertTrue((output_dir / "report_phase6_direct_runtime_provenance.csv").exists())
            self.assertTrue((output_dir / "report_phase6_direct_runtime_provenance.json").exists())
            self.assertTrue((output_dir / "claim_gate_phase6_production_grade.json").exists())
            self.assertTrue((output_dir / "appendix_runtime_provenance_official_ddsp.json").exists())
            self.assertTrue((output_dir / "appendix_runtime_provenance_official_ddsp.md").exists())
            self.assertTrue((output_dir / "summary_ddsp_mechanism_block.json").exists())
            self.assertTrue((output_dir / "summary_ddsp_mechanism_block.md").exists())
            self.assertTrue((output_dir / "table_paper_results_master_summary.csv").exists())
            self.assertTrue((output_dir / "summary_paper_results_master.json").exists())
            self.assertTrue((output_dir / "summary_paper_results_master.md").exists())
            self.assertTrue((output_dir / "manifest_paper_results_master.json").exists())

            summary = json.loads((output_dir / "summary_paper_results_master.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "blocked_pending_official_stronger_victim_rerun")
            self.assertIn("one_sentence_project_status", summary)
            self.assertIn("strongest_defensible_claim", summary)
            self.assertIn("official_ddsp_protocol", summary)
            self.assertIn("ddsp_mechanism_block", summary)
            self.assertIn("phase6_claim_gate", summary)
            self.assertIn("phase6_unified_reports", summary)
            self.assertEqual(summary["main_victim_role"]["main_budget_point"], 2)
            self.assertEqual(summary["second_victim_role"]["budget_point"], 2)
            self.assertFalse(summary["main_victim_role"]["official_ddsp_completed"])
            self.assertEqual(summary["main_victim_role"]["victim_name"], "stronger_academic_co_visitation_recommender")
            self.assertIn("official DDSP claims remain blocked", summary["strongest_defensible_claim"])
            self.assertTrue(summary["phase6_claim_gate"]["passed"])
            self.assertEqual(len(summary["phase6_claim_gate"]["conditions"]), 5)
            condition_ids = {row["condition_id"] for row in summary["phase6_claim_gate"]["conditions"]}
            self.assertEqual(
                condition_ids,
                {
                    "direct_runtime_reproducible",
                    "scorer_backed_alignment_replaced_placeholder",
                    "production_graph_assets_source_of_truth",
                    "realized_budget_4d_coverage",
                    "headline_evidence_without_glocim_proxy_victim",
                },
            )
            condition_map = {
                row["condition_id"]: row
                for row in summary["phase6_claim_gate"]["conditions"]
            }
            self.assertTrue(condition_map["direct_runtime_reproducible"]["passed"])
            self.assertTrue(condition_map["scorer_backed_alignment_replaced_placeholder"]["passed"])
            self.assertTrue(condition_map["production_graph_assets_source_of_truth"]["passed"])
            self.assertTrue(condition_map["realized_budget_4d_coverage"]["passed"])
            self.assertTrue(condition_map["headline_evidence_without_glocim_proxy_victim"]["passed"])
            self.assertTrue(manifest["blocked"])
            self.assertIn("phase6_claim_gate_passed", manifest)
            self.assertIn("phase6_claim_gate_failed_conditions", manifest)
            self.assertTrue(manifest["phase6_claim_gate_passed"])
            self.assertEqual(manifest["phase6_claim_gate_failed_conditions"], [])
            self.assertEqual(manifest["generated_files"][0], "table_main_victim_official_ddsp_budget2.csv")

    def test_status_docs_contain_required_boundaries(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        narrative = (project_root / "docs" / "PAPER_NARRATIVE_STATUS.md").read_text(encoding="utf-8")
        placement = (project_root / "docs" / "PAPER_TABLE_PLACEMENT_PLAN.md").read_text(encoding="utf-8")
        self.assertIn("Phase-6 claim gate", narrative)
        self.assertIn("direct runtime", narrative)
        self.assertIn("topology footprint", narrative)
        self.assertIn("second victim stays supplementary", placement)
        self.assertIn("DDSP Diagnostics Supplementary Table", placement)
        self.assertIn("blocked until the stronger-victim official rerun completes", placement)


if __name__ == "__main__":
    unittest.main()
