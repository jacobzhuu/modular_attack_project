"""Tests for phase-0 AttackBudget and VictimRuntimeBundle contracts."""

from __future__ import annotations

import unittest

from interfaces.attack_contracts import (
    AttackBudget,
    VictimRuntimeBundle,
    attack_budget_from_budget_point,
    attack_budget_from_legacy_config,
    resolve_attack_budget,
    resolve_victim_runtime_bundle,
    victim_runtime_bundle_from_manifest,
)


class AttackContractsTest(unittest.TestCase):
    """Validate the frozen production-grade contract objects."""

    def test_attack_budget_from_budget_point_fields(self) -> None:
        budget = attack_budget_from_budget_point(
            budget_point=2,
            config={"max_anchors": 3, "default_window_id": "main"},
        )

        self.assertEqual(budget.num_fake_users, 3)
        self.assertEqual(budget.max_events_per_user, 6)
        self.assertEqual(budget.window_budgets, {"main": 18})
        self.assertEqual(budget.max_target_rows, 4)
        self.assertEqual(budget.max_changed_edges, 18)
        self.assertEqual(budget.max_sessions, 3)
        self.assertEqual(budget.max_session_length, 6)

    def test_attack_budget_from_legacy_config_keeps_window_budgets(self) -> None:
        budget = attack_budget_from_legacy_config(
            {
                "max_anchors": 2,
                "window_budgets": {"0": 4, "1": 6},
                "max_target_rows_per_anchor": 3,
            }
        )

        self.assertEqual(budget.window_budgets, {"0": 4, "1": 6})
        self.assertEqual(budget.max_target_rows, 6)
        self.assertEqual(budget.max_changed_edges, 10)
        self.assertEqual(budget.max_total_edge_weight_delta, 10.0)

    def test_resolve_attack_budget_accepts_frozen_mapping(self) -> None:
        resolved = resolve_attack_budget(
            {
                "num_fake_users": 2,
                "max_events_per_user": 5,
                "window_budgets": {"0": 10},
                "max_target_rows": 6,
                "max_changed_edges": 7,
                "max_total_edge_weight_delta": 7.5,
                "max_sessions": 2,
                "max_session_length": 5,
            }
        )
        self.assertIsInstance(resolved, AttackBudget)
        self.assertEqual(resolved.to_config_overrides()["total_budget"], 10)

    def test_victim_runtime_bundle_from_manifest(self) -> None:
        runtime_manifest = {
            "config": {"model": {"model_name": "GLORY"}, "path": {"ckp_dir": "/tmp/ckpt"}},
            "path_manifest": {"dataset_dir": "/tmp/data"},
            "dependency_report": {"torch": {"available": True}},
            "direct_import_report": {"models.GLORY": {"ok": True}},
            "selected_checkpoint": {"path": "/tmp/ckpt/model.pth"},
            "ready_for_direct_victim_inference": True,
        }

        bundle = victim_runtime_bundle_from_manifest(runtime_manifest)
        self.assertEqual(bundle.runtime_name, "GLORY")
        self.assertEqual(bundle.path_type, "direct")
        self.assertTrue(bundle.ready_for_inference)
        self.assertEqual(bundle.checkpoint_path, "/tmp/ckpt/model.pth")
        self.assertEqual(bundle.graph_asset_paths["dataset_dir"], "/tmp/data")

    def test_resolve_victim_runtime_bundle_from_mapping(self) -> None:
        bundle = resolve_victim_runtime_bundle(
            runtime_bundle={
                "runtime_name": "glocim_proxy",
                "path_type": "proxy_fallback",
                "checkpoint_path": None,
                "graph_asset_paths": {"dataset_dir": "/tmp/data"},
                "dependency_manifest": {"dependencies": {}},
                "ready_for_inference": False,
            }
        )
        self.assertIsInstance(bundle, VictimRuntimeBundle)
        self.assertFalse(bundle.ready_for_inference)


if __name__ == "__main__":
    unittest.main()
