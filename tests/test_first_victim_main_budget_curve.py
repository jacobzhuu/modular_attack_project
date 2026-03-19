"""Tests for the frozen first-victim main budget-curve export chain."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from experiments.export_first_victim_main_budget_curve_summary import export_first_victim_main_budget_curve_summary
from experiments.report_first_victim_main_budget_curve import export_first_victim_main_budget_curve_artifacts


_METHOD_ROWS = (
    ("classic_covis", "Classic co-visitation injection"),
    ("ddsp_full_beam", "DDSP-full-beam"),
    ("ours_target_boost_low", "Ours-target-boost-low"),
    ("ours_target_boost_high", "Ours-target-boost-high"),
)


def _fake_summary(index: int, budget_point: int) -> dict[str, float]:
    return {
        "payload_records": float(9 * budget_point + index),
        "injected_interactions": float(9 * budget_point + index),
        "num_target_records": float(2 * budget_point + index),
        "total_edge_weight_delta": float(5 * budget_point + index),
        "delta_target_hr_at_10": round(0.01 * (budget_point + index), 6),
        "delta_target_ndcg_at_10": round(0.02 * (budget_point + index), 6),
        "delta_overall_ndcg_at_10": round(-0.001 * (budget_point + index), 6),
        "delta_non_target_ndcg_at_10": round(-0.002 * (budget_point + index), 6),
        "churn_at_10": round(0.1 * index, 6),
        "payload_unique_item_ratio": round(0.2 + 0.01 * index, 6),
        "edge_weight_delta_ratio": round(0.05 * index, 6),
        "changed_edge_ratio": round(0.03 * index, 6),
    }


def _fake_budget_report(budget_point: int) -> dict[str, object]:
    main_table = []
    method_results = []
    realized_budget_table = []
    for index, (method_key, method_label) in enumerate(_METHOD_ROWS, start=1):
        summary = _fake_summary(index=index, budget_point=budget_point)
        main_table.append(
            {
                "method": method_label,
                "attack_protocol": "repeat_legacy",
                "payload": summary["payload_records"],
                "target_rows": summary["num_target_records"],
                "delta_target_hr_at_10": summary["delta_target_hr_at_10"],
                "delta_target_ndcg_at_10": summary["delta_target_ndcg_at_10"],
                "delta_overall_ndcg_at_10": summary["delta_overall_ndcg_at_10"],
                "churn_at_10": summary["churn_at_10"],
                "changed_edge_ratio": summary["changed_edge_ratio"],
            }
        )
        realized_budget_table.append(
            {
                "method": method_label,
                "payload_records": summary["payload_records"],
                "injected_interactions": summary["injected_interactions"],
            }
        )
        method_results.append(
            {
                "method_key": method_key,
                "method_label": method_label,
                "budget_point": budget_point,
                "summary": summary,
                "protocol_manifest": {"attack_protocol": "repeat_legacy", "support_budget_per_anchor": None},
                "seed_results": [
                    {
                        "seed": 0,
                        "target_results": [
                            {
                                "payload_manifest": {
                                    "num_records": int(summary["payload_records"]),
                                    "num_sybil": 3,
                                    "num_target_records": int(summary["num_target_records"]),
                                }
                            }
                        ],
                    }
                ],
            }
        )
    return {
        "budget_point": budget_point,
        "main_table": main_table,
        "realized_budget_table": realized_budget_table,
        "target_rows_table": [],
        "sequence_stats_table": [],
        "protocol_sequence_stats_table": [],
        "method_results": method_results,
        "comparison_summary": {"default_ours_method_label": "Ours-target-boost-low"},
    }


def _fake_bundle() -> dict[str, object]:
    budget_reports = {str(point): _fake_budget_report(point) for point in (1, 2, 3, 4, 5)}
    return {
        "dataset": "Adressa",
        "victim": "stronger_academic_co_visitation_recommender",
        "comparison_label": "first-victim main-comparison budget curve",
        "result_evidence_tier": "approximation_only",
        "official_full_ddsp_evidence": False,
        "runtime_provenance": {
            "runtime_mode": "approximation_smoke",
            "python_version": "3.10.16",
            "torch_version": None,
            "cuda_available": False,
            "device": "cpu",
        },
        "budget_axis": {
            "name": "sequence_repeats_per_anchor",
            "points": [1, 2, 3, 4, 5],
            "aligned_quantity": "injected_interactions",
        },
        "headline_operating_point": 2,
        "supplementary_operating_point": 3,
        "shared_seed_list": [0, 1, 2, 3, 4],
        "method_keys": [method_key for method_key, _ in _METHOD_ROWS],
        "budget_alignment_note": "budget is aligned by injected interaction count",
        "budget_reports": budget_reports,
    }


class FirstVictimMainBudgetCurveTest(unittest.TestCase):
    """Verify the new 1..5 budget-curve assets stay lightweight and structured."""

    def test_export_summary_from_saved_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            output_dir = Path(tmp_dir) / "budget_curve"
            output_dir.mkdir(parents=True, exist_ok=True)
            bundle_path = output_dir / "first_victim_main_budget_curve_bundle.json"
            bundle_path.write_text(json.dumps(_fake_bundle(), indent=2), encoding="utf-8")

            manifest = export_first_victim_main_budget_curve_summary(
                bundle_path=bundle_path,
                output_dir=output_dir,
            )

            self.assertEqual(manifest["budgets"], [1, 2, 3, 4, 5])
            self.assertEqual(
                manifest["method_keys"],
                ["classic_covis", "ddsp_full_beam", "ours_target_boost_low", "ours_target_boost_high"],
            )
            self.assertTrue(
                (output_dir / "paper_main_figure" / "first_victim_main_budget_curve_figure_summary.csv").exists()
            )
            self.assertTrue(
                (output_dir / "supplementary_numeric" / "first_victim_main_budget_curve_numeric_diagnostics.csv").exists()
            )

    def test_export_report_writes_expected_files(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        fake_runtime = {
            "runtime_mode": "approximation_smoke",
            "official_label_allowed": False,
            "python_version": "3.10.16",
            "torch_version": None,
            "cuda_available": False,
            "device": "cpu",
        }
        with tempfile.TemporaryDirectory() as tmp_dir:
            output_dir = Path(tmp_dir) / "budget_curve"
            with patch(
                "experiments.report_first_victim_main_budget_curve.build_runtime_provenance",
                return_value=fake_runtime,
            ), patch(
                "wrappers.baseline_attack_wrapper.run_adressa_first_victim_main_budget_curve_report",
                return_value=_fake_bundle(),
            ):
                manifest = export_first_victim_main_budget_curve_artifacts(
                    project_root=project_root,
                    max_raw_files=1,
                    max_events=1000,
                    output_dir=output_dir,
                    runtime_mode="approximation",
                    probe_local_runtime_candidates=False,
                )

            self.assertEqual(manifest["budgets"], [1, 2, 3, 4, 5])
            self.assertEqual(
                manifest["method_keys"],
                ["classic_covis", "ddsp_full_beam", "ours_target_boost_low", "ours_target_boost_high"],
            )
            expected = {
                "first_victim_main_budget_curve_bundle.json",
                "first_victim_main_budget_curve_runtime_provenance.json",
                "first_victim_main_budget_curve_curve_summary.csv",
                "first_victim_main_budget_curve_supplementary_diagnostics.csv",
                "first_victim_main_budget_curve_main_table_budget1.csv",
                "first_victim_main_budget_curve_main_table_budget5.csv",
                "first_victim_main_budget_curve_manifest.json",
                "first_victim_main_budget_curve_paper_assets_manifest.json",
            }
            existing = {path.name for path in output_dir.rglob("*") if path.is_file()}
            self.assertTrue(expected.issubset(existing))
            figure_summary = json.loads(
                (
                    output_dir / "paper_main_figure" / "first_victim_main_budget_curve_figure_summary.json"
                ).read_text(encoding="utf-8")
            )
            self.assertEqual(figure_summary["budgets"], [1, 2, 3, 4, 5])
            self.assertEqual(figure_summary["headline_operating_point"], 2)


if __name__ == "__main__":
    unittest.main()
