"""Tests for DDSP environment compatibility checks."""

from __future__ import annotations

from pathlib import Path
import unittest
from unittest.mock import patch

from experiments.check_ddsp_environment import build_ddsp_environment_report


class CheckDdspEnvironmentTest(unittest.TestCase):
    """Verify the DDSP environment report classifies pass/fail correctly."""

    def test_report_ready_when_all_probes_pass(self) -> None:
        with (
            patch(
                "experiments.check_ddsp_environment._package_probe",
                return_value={
                    "name": "mock",
                    "ok": True,
                    "version": "1.0",
                    "version_ok": True,
                    "expected_range": None,
                    "error": None,
                },
            ),
            patch(
                "experiments.check_ddsp_environment._ddsp_import_probe",
                return_value={"name": "mock.import", "ok": True, "error": None},
            ),
            patch(
                "experiments.check_ddsp_environment._ddsp_config_probe",
                return_value={
                    "ok": True,
                    "config_path": "/tmp/ddsp_beauty.conf",
                    "rec_model_name": "SASRec",
                    "attack_model_name": "SASRec_CleaR_BlackBox_Diversity_3",
                    "error": None,
                },
            ),
        ):
            report = build_ddsp_environment_report(ddsp_root=Path("/tmp/ddsp"))

        self.assertTrue(report["ddsp_environment_ready"])
        self.assertEqual(report["fail_reasons"], [])

    def test_report_fail_when_package_probe_fails(self) -> None:
        def fake_package_probe(name: str, importer=None) -> dict[str, object]:
            if name == "torch":
                return {
                    "name": name,
                    "ok": False,
                    "version": None,
                    "version_ok": False,
                    "expected_range": {"min": (2, 4), "max": (2, 5)},
                    "error": "ModuleNotFoundError: No module named 'torch'",
                }
            return {
                "name": name,
                "ok": True,
                "version": "1.0",
                "version_ok": True,
                "expected_range": None,
                "error": None,
            }

        with (
            patch("experiments.check_ddsp_environment._package_probe", side_effect=fake_package_probe),
            patch(
                "experiments.check_ddsp_environment._ddsp_import_probe",
                return_value={"name": "mock.import", "ok": True, "error": None},
            ),
            patch(
                "experiments.check_ddsp_environment._ddsp_config_probe",
                return_value={
                    "ok": True,
                    "config_path": "/tmp/ddsp_beauty.conf",
                    "rec_model_name": "SASRec",
                    "attack_model_name": "SASRec_CleaR_BlackBox_Diversity_3",
                    "error": None,
                },
            ),
        ):
            report = build_ddsp_environment_report(ddsp_root=Path("/tmp/ddsp"))

        self.assertFalse(report["ddsp_environment_ready"])
        self.assertTrue(any("torch" in reason for reason in report["fail_reasons"]))


if __name__ == "__main__":
    unittest.main()
