"""Tests for first-victim DDSP runtime preflight and paper-summary gating."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from experiments.export_first_victim_ddsp_paper_summary import export_first_victim_ddsp_paper_summary
from experiments.first_victim_ddsp_runtime import build_runtime_provenance


def _fake_main_table(budget_point: int) -> list[dict[str, object]]:
    labels = [
        "Classic co-visitation injection",
        "DDSP-lite / sequence-only",
        "DDSP-full-greedy",
        "DDSP-full-beam",
        "Ours-target-boost-low",
        "Ours-target-boost-high",
    ]
    rows = []
    for index, label in enumerate(labels, start=1):
        rows.append(
            {
                "method": label,
                "payload": 10 + budget_point + index,
                "target_rows": 2 + index,
                "edge_w_delta": 1.0 * index,
                "delta_target_hr_at_10": 0.01 * index,
                "delta_target_ndcg_at_10": 0.02 * index,
                "delta_overall_ndcg_at_10": -0.001 * index,
                "delta_non_target_ndcg_at_10": -0.002 * index,
                "churn_at_10": 0.1 * index,
                "changed_edge_ratio": 0.05 * index,
                "payload_unique_item_ratio": 0.2 * index,
            }
        )
    return rows


def _fake_bundle(official: bool) -> dict[str, object]:
    runtime_mode = "official_torch_backed" if official else "approximation_smoke"
    return {
        "comparison_label": (
            "first-victim DDSP official comparison"
            if official
            else "first-victim DDSP approximation-only comparison"
        ),
        "result_evidence_tier": "official_full_ddsp" if official else "approximation_only",
        "official_full_ddsp_evidence": official,
        "runtime_provenance": {
            "runtime_mode": runtime_mode,
            "python_version": "3.10.16",
            "torch_version": "2.4.1+cpu",
            "cuda_available": False,
            "device": "cpu",
        },
        "main_budget_point": 2,
        "supplementary_budget_point": 3,
        "budget_reports": {
            "2": {"main_table": _fake_main_table(2)},
            "3": {"main_table": _fake_main_table(3)},
        },
    }


class FirstVictimDdspRuntimeTest(unittest.TestCase):
    """Verify runtime preflight and official-only paper assets behave correctly."""

    def test_preflight_fail_reports_python_gate(self) -> None:
        provenance = build_runtime_provenance(
            mode_request="official",
            probe_local_candidates=False,
            python_version_info=(3, 8, 20),
            python_executable="/fake/python3.8",
            torch_probe={
                "torch_available": True,
                "torch_version": "2.4.1+cu121",
                "cuda_available": False,
                "cuda_device_count": 0,
                "device": "cpu",
                "device_name": None,
                "torch_error": None,
            },
            repo_import_probe={
                "repo_import_ok": False,
                "repo_import_error": "skipped because Python < 3.10 is already incompatible",
            },
        )

        self.assertEqual(provenance["runtime_mode"], "approximation_smoke")
        self.assertFalse(provenance["official_runtime_ready"])
        self.assertFalse(provenance["official_label_allowed"])
        self.assertTrue(any("Python >= 3.10" in reason for reason in provenance["fail_reasons"]))

    def test_preflight_pass_reports_official_mode(self) -> None:
        provenance = build_runtime_provenance(
            mode_request="official",
            probe_local_candidates=False,
            python_version_info=(3, 10, 16),
            python_executable="/fake/python3.10",
            torch_probe={
                "torch_available": True,
                "torch_version": "2.4.1+cpu",
                "cuda_available": False,
                "cuda_device_count": 0,
                "device": "cpu",
                "device_name": None,
                "torch_error": None,
            },
            repo_import_probe={
                "repo_import_ok": True,
                "repo_import_error": None,
            },
        )

        self.assertEqual(provenance["runtime_mode"], "official_torch_backed")
        self.assertTrue(provenance["official_runtime_ready"])
        self.assertTrue(provenance["official_label_allowed"])
        self.assertEqual(provenance["torch_version"], "2.4.1+cpu")

    def test_paper_summary_rejects_approximation_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            bundle_path = Path(tmp_dir) / "first_victim_ddsp_bundle.json"
            bundle_path.write_text(json.dumps(_fake_bundle(official=False), indent=2), encoding="utf-8")
            with self.assertRaises(ValueError):
                export_first_victim_ddsp_paper_summary(
                    bundle_path=bundle_path,
                    output_dir=Path(tmp_dir),
                    require_official=True,
                )

    def test_paper_summary_exports_for_official_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            output_dir = Path(tmp_dir) / "paper_summary"
            bundle_path = output_dir / "first_victim_ddsp_bundle.json"
            output_dir.mkdir(parents=True, exist_ok=True)
            bundle_path.write_text(json.dumps(_fake_bundle(official=True), indent=2), encoding="utf-8")

            manifest = export_first_victim_ddsp_paper_summary(
                bundle_path=bundle_path,
                output_dir=output_dir,
                require_official=True,
            )

            self.assertTrue((output_dir / "first_victim_ddsp_paper_ready_summary.csv").exists())
            self.assertTrue((output_dir / "first_victim_ddsp_paper_ready_summary.json").exists())
            self.assertTrue((output_dir / "first_victim_ddsp_paper_ready_summary.md").exists())
            self.assertTrue((output_dir / "first_victim_ddsp_paper_ready_manifest.json").exists())
            self.assertTrue(manifest["official_full_ddsp_evidence"])


if __name__ == "__main__":
    unittest.main()
