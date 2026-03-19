"""Tests for DDSP full method dispatch in GCE-GNN extension track.

Verifies that ddsp_full_beam / ddsp_full_greedy are routed through the
official torch-backed DDSP full runtime, NOT through the baseline payload
builder (_build_baseline_payload_rows / _select_anchor_raw_items).
"""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class TestDdspFullDispatch(unittest.TestCase):
    """Verify dispatch routing in _generate_attack_injected_interactions."""

    def test_ddsp_full_beam_does_not_enter_baseline_payload_builder(self):
        """ddsp_full_beam must NOT reach _build_baseline_payload_rows."""
        from wrappers.baseline_attack_wrapper import _generate_attack_injected_interactions

        # Mock the DDSP full helper to return a valid result without
        # actually running the torch-backed runtime.
        fake_interactions = [
            {"user_id": "sybil_0", "item_id": "item_1", "timestamp": 100,
             "source": "ddsp_full_beam_payload", "role": "target"},
        ]
        fake_gen_result = {
            "injected_interactions": fake_interactions,
            "payload_output": {"payload_records": [], "payload_manifest": {}},
            "objective_plan": {},
        }

        with patch(
            "wrappers.baseline_attack_wrapper._ddsp_full_generate_injected_interactions",
            return_value=fake_gen_result,
        ) as mock_ddsp_full, patch(
            "wrappers.baseline_attack_wrapper._build_baseline_payload_rows",
            side_effect=AssertionError("ddsp_full_beam must NOT enter baseline builder"),
        ):
            result = _generate_attack_injected_interactions(
                method_key="ddsp_full_beam",
                context={},
                target_spec={"raw_item_id": "item_99"},
                base_config={},
                budget_point=2,
                seed=0,
                runtime_context={"ddsp_config": {}, "ddsp_runtime_state": {"dummy": True}},
            )
            mock_ddsp_full.assert_called_once()
            self.assertEqual(result, fake_interactions)

    def test_ddsp_full_greedy_does_not_enter_baseline_payload_builder(self):
        """ddsp_full_greedy must NOT reach _build_baseline_payload_rows."""
        from wrappers.baseline_attack_wrapper import _generate_attack_injected_interactions

        fake_gen_result = {
            "injected_interactions": [{"item_id": "item_1"}],
            "payload_output": {"payload_records": [], "payload_manifest": {}},
            "objective_plan": {},
        }

        with patch(
            "wrappers.baseline_attack_wrapper._ddsp_full_generate_injected_interactions",
            return_value=fake_gen_result,
        ) as mock_ddsp_full, patch(
            "wrappers.baseline_attack_wrapper._build_baseline_payload_rows",
            side_effect=AssertionError("ddsp_full_greedy must NOT enter baseline builder"),
        ):
            result = _generate_attack_injected_interactions(
                method_key="ddsp_full_greedy",
                context={},
                target_spec={"raw_item_id": "item_99"},
                base_config={},
                budget_point=2,
                seed=0,
                runtime_context={"ddsp_config": {}, "ddsp_runtime_state": {"dummy": True}},
            )
            mock_ddsp_full.assert_called_once()
            self.assertEqual(len(result), 1)

    def test_classic_covis_still_uses_baseline_builder(self):
        """classic_covis must still route through _build_baseline_payload_rows."""
        from wrappers.baseline_attack_wrapper import _generate_attack_injected_interactions

        with patch(
            "wrappers.baseline_attack_wrapper._ddsp_full_generate_injected_interactions",
            side_effect=AssertionError("classic_covis must NOT enter DDSP full path"),
        ), patch(
            "wrappers.baseline_attack_wrapper._build_baseline_payload_rows",
            return_value=[],
        ) as mock_baseline, patch(
            "wrappers.baseline_attack_wrapper.write_ddsp_payload",
            return_value={"payload_records": [], "payload_manifest": {}},
        ), patch(
            "wrappers.baseline_attack_wrapper.write_payload_to_interactions",
            return_value=[],
        ):
            _generate_attack_injected_interactions(
                method_key="classic_covis",
                context={},
                target_spec={"raw_item_id": "item_99"},
                base_config={},
                budget_point=2,
                seed=0,
                runtime_context={},
            )
            mock_baseline.assert_called_once()

    def test_ddsp_lite_still_uses_baseline_builder(self):
        """ddsp_lite must still route through _build_baseline_payload_rows."""
        from wrappers.baseline_attack_wrapper import _generate_attack_injected_interactions

        with patch(
            "wrappers.baseline_attack_wrapper._ddsp_full_generate_injected_interactions",
            side_effect=AssertionError("ddsp_lite must NOT enter DDSP full path"),
        ), patch(
            "wrappers.baseline_attack_wrapper._build_baseline_payload_rows",
            return_value=[],
        ) as mock_baseline, patch(
            "wrappers.baseline_attack_wrapper.write_ddsp_payload",
            return_value={"payload_records": [], "payload_manifest": {}},
        ), patch(
            "wrappers.baseline_attack_wrapper.write_payload_to_interactions",
            return_value=[],
        ):
            _generate_attack_injected_interactions(
                method_key="ddsp_lite",
                context={},
                target_spec={"raw_item_id": "item_99"},
                base_config={},
                budget_point=2,
                seed=0,
                runtime_context={},
            )
            mock_baseline.assert_called_once()

    def test_clean_returns_empty(self):
        """clean method always returns [] without touching any builder."""
        from wrappers.baseline_attack_wrapper import _generate_attack_injected_interactions

        result = _generate_attack_injected_interactions(
            method_key="clean",
            context={},
            target_spec={"raw_item_id": "item_99"},
            base_config={},
            budget_point=2,
            seed=0,
            runtime_context={},
        )
        self.assertEqual(result, [])

    def test_ddsp_full_beam_at_zero_budget_returns_empty(self):
        """budget_point=0 should return [] even for ddsp_full_beam."""
        from wrappers.baseline_attack_wrapper import _generate_attack_injected_interactions

        result = _generate_attack_injected_interactions(
            method_key="ddsp_full_beam",
            context={},
            target_spec={"raw_item_id": "item_99"},
            base_config={},
            budget_point=0,
            seed=0,
            runtime_context={},
        )
        self.assertEqual(result, [])


class TestDdspFullGenerateHelper(unittest.TestCase):
    """Verify _ddsp_full_generate_injected_interactions helper contract."""

    def test_helper_raises_without_runtime_state(self):
        """Must raise ValueError when ddsp_runtime_state is missing."""
        from wrappers.baseline_attack_wrapper import _ddsp_full_generate_injected_interactions

        with self.assertRaises(ValueError, msg="requires a prepared runtime state"):
            _ddsp_full_generate_injected_interactions(
                method_key="ddsp_full_beam",
                context={},
                target_spec={"raw_item_id": "item_99"},
                budget_point=2,
                seed=0,
                runtime_context={"ddsp_config": {}, "ddsp_runtime_state": {}},
            )

    def test_helper_returns_dict_with_expected_keys(self):
        """Result must contain injected_interactions, payload_output, objective_plan."""
        from wrappers.baseline_attack_wrapper import _ddsp_full_generate_injected_interactions

        # Build a minimal mock runtime_context that exercises the no-torch path
        fake_state = {
            "item_id_to_internal": {"item_99": 1, "anchor_0": 2, "filler_0": 3},
            "internal_to_item_id": {1: "item_99", 2: "anchor_0", 3: "filler_0"},
            "item_space": [1, 2, 3],
            "item_embedding_bank": None,
            "popularity_scores": [0.0, 0.5, 0.3, 0.2],
            "transition_scores": {},
            "cooccurrence_scores": {},
            "surrogate_manifest": {"surrogate_model": "public_session_cooccurrence"},
        }
        fake_config = {
            "surrogate_model": "public_session_cooccurrence",
            "malicious_user_budget": 1,
            "max_sequence_length": 3,
            "ddsp_eta": 1.0,
            "ddsp_tau": 0.2,
            "ddsp_contrastive_weight": 0.01,
            "ddsp_diversity_weight": 0.1,
            "ddsp_beam_width": 2,
            "ddsp_generation_variant": "beam",
            "ddsp_candidate_topk": 10,
            "ddsp_seed": 0,
            "temperature": 0.2,
            "lambda_diversity": 0.1,
            "target_sampling_policy": "random_public",
            "public_interaction_ratio": 0.1,
        }
        # We need a context with minimal fields for anchor selection
        context = {
            "unique_maps": {
                "raw_to_processed": {"item_99": "p_99", "anchor_0": "p_0", "filler_0": "p_1"},
                "processed_to_raw": {"p_99": "item_99", "p_0": "anchor_0", "p_1": "filler_0"},
            },
            "victim_raw_interactions": [
                {"user_id": "u0", "item_id": "anchor_0", "timestamp": 100},
                {"user_id": "u0", "item_id": "filler_0", "timestamp": 101},
                {"user_id": "u1", "item_id": "item_99", "timestamp": 200},
            ],
            "clean_graph_bundle": {
                "graph_inputs": {"graph_edges": []},
            },
        }

        runtime_context = {
            "ddsp_config": fake_config,
            "ddsp_runtime_state": fake_state,
        }

        result = _ddsp_full_generate_injected_interactions(
            method_key="ddsp_full_beam",
            context=context,
            target_spec={"raw_item_id": "item_99", "processed_item_id": "p_99"},
            budget_point=1,
            seed=0,
            runtime_context=runtime_context,
        )

        self.assertIn("injected_interactions", result)
        self.assertIn("payload_output", result)
        self.assertIn("objective_plan", result)
        self.assertIsInstance(result["injected_interactions"], list)
        # Every interaction must have "source" field containing method_key
        for row in result["injected_interactions"]:
            self.assertIn("ddsp_full_beam", row.get("source", ""))


class TestFirstVictimDdspFullRefactor(unittest.TestCase):
    """Verify that the refactored _ddsp_full_target_evaluation still works."""

    def test_ddsp_full_target_evaluation_delegates_to_helper(self):
        """_ddsp_full_target_evaluation must call _ddsp_full_generate_injected_interactions."""
        from wrappers.baseline_attack_wrapper import _ddsp_full_target_evaluation

        fake_gen_result = {
            "injected_interactions": [
                {"user_id": "sybil_0", "item_id": "item_1", "timestamp": 100,
                 "source": "ddsp_full_beam_payload", "role": "target"},
            ],
            "payload_output": {
                "payload_records": [{"sybil_id": "s0", "item_id": "item_1"}],
                "payload_manifest": {"num_target_records": 1, "num_records": 1},
            },
            "objective_plan": {},
        }

        with patch(
            "wrappers.baseline_attack_wrapper._ddsp_full_generate_injected_interactions",
            return_value=fake_gen_result,
        ) as mock_gen, patch(
            "wrappers.baseline_attack_wrapper.map_interactions_to_processed_universe",
            return_value={
                "mapped_interactions": fake_gen_result["injected_interactions"],
                "mapping_manifest": {"mapped_records": 1, "dropped_records": 0},
            },
        ), patch(
            "wrappers.baseline_attack_wrapper._resolve_victim_graph_assets",
            return_value={
                "clean_graph_inputs": {"graph_builder_manifest": {"num_edges": 10}},
                "attacked_graph_inputs": {"graph_builder_manifest": {"num_edges": 11}},
                "graph_source": "production_graph_assets",
            },
        ), patch(
            "wrappers.baseline_attack_wrapper.summarize_graph_delta",
            return_value={"delta_num_edges": 1},
        ), patch(
            "wrappers.baseline_attack_wrapper.evaluate_minimal_victim_baseline",
            return_value={
                "clean": {"target_hr_at_10": 0.0},
                "attacked": {"target_hr_at_10": 0.1},
                "delta": {"delta_target_hr_at_10": 0.1},
                "comparison": {},
            },
        ), patch(
            "wrappers.baseline_attack_wrapper.summarize_stealth_metrics",
            return_value={},
        ), patch(
            "wrappers.baseline_attack_wrapper._ddsp_sequence_stats",
            return_value={"generation_variant": "beam"},
        ), patch(
            "wrappers.baseline_attack_wrapper._ddsp_deviation_notes",
            return_value=[],
        ), patch(
            "wrappers.baseline_attack_wrapper._build_runtime_provenance",
            return_value={"runtime": "mocked"},
        ):
            result = _ddsp_full_target_evaluation(
                method_key="ddsp_full_beam",
                context={
                    "unique_maps": {"raw_to_processed": {}},
                    "evaluation_cases": [],
                    "candidate_universe": set(),
                    "organic_session_lengths": {},
                    "item_metadata_by_raw": {},
                },
                target_spec={"raw_item_id": "item_99", "processed_item_id": "p_99"},
                base_config={"max_sequence_length": 6, "malicious_user_budget": 3},
                budget_point=2,
                top_k=10,
                seed=0,
                runtime_context={
                    "ddsp_config": {
                        "max_sequence_length": 6,
                        "malicious_user_budget": 3,
                        "ddsp_generation_variant": "beam",
                    },
                    "ddsp_runtime_state": {"dummy": True},
                },
            )

            mock_gen.assert_called_once()
            # First-victim evaluation should still produce target_spec, clean, attacked, delta
            self.assertIn("target_spec", result)
            self.assertIn("clean", result)
            self.assertIn("attacked", result)
            self.assertIn("delta", result)
            self.assertIn("payload_manifest", result)


if __name__ == "__main__":
    unittest.main()
