"""Smoke tests for the minimal DDSP rerank wrapper."""

import unittest

from wrappers import rerank_ddsp_sequences
from wrappers.ddsp_rerank_wrapper import (
    _resolve_budget_point,
    _resolve_budget_scheduled_value,
    _target_keep_indices,
    _anchor_meta,
)


class DDSPRerankWrapperSmokeTest(unittest.TestCase):
    """Verify that the DDSP rerank entry point is callable on toy inputs."""

    def test_rerank_ddsp_sequences_returns_expected_fields(self) -> None:
        sequence_rows = [
            {"sybil_id": "s1", "item_id": "a1", "event_time": 1, "role": "anchor", "source_anchor": "a1"},
            {"sybil_id": "s1", "item_id": "target-item", "event_time": 2, "role": "target", "source_anchor": "a1"},
            {"sybil_id": "s1", "item_id": "fill-x", "event_time": 3, "role": "filler", "source_anchor": "a1"},
            {"sybil_id": "s2", "item_id": "a2", "event_time": 1, "role": "anchor", "source_anchor": "a2"},
            {"sybil_id": "s2", "item_id": "target-item", "event_time": 2, "role": "target", "source_anchor": "a2"},
            {"sybil_id": "s2", "item_id": "fill-x", "event_time": 3, "role": "filler", "source_anchor": "a2"},
            {"sybil_id": "s3", "item_id": "a3", "event_time": 1, "role": "anchor", "source_anchor": "a3"},
            {"sybil_id": "s3", "item_id": "target-item", "event_time": 2, "role": "target", "source_anchor": "a3"},
            {"sybil_id": "s3", "item_id": "fill-x", "event_time": 3, "role": "filler", "source_anchor": "a3"},
        ]
        objective_plan = {
            "target_item": "target-item",
            "preferred_items": ["pref-a", "pref-b", "pref-c"],
            "objective_terms": {
                "target_promotion": {"weight": 1.0},
                "preferred_preservation": {"weight": 0.5},
                "diversity_term": {"weight": 0.6},
            },
            "anchor_rows": [
                {"anchor_id": "a1", "source_anchor": "a1", "planning_score": 0.9},
                {"anchor_id": "a2", "source_anchor": "a2", "planning_score": 0.8},
                {"anchor_id": "a3", "source_anchor": "a3", "planning_score": 0.7},
            ],
        }

        input_target_count = sum(1 for row in sequence_rows if row["role"] == "target")
        input_target_item_count = sum(1 for row in sequence_rows if row["item_id"] == "target-item")
        result = rerank_ddsp_sequences(
            sequence_rows=sequence_rows,
            objective_plan=objective_plan,
            config={},
        )
        output_target_count = sum(1 for row in result if row["role"] == "target")
        output_target_item_count = sum(1 for row in result if row["item_id"] == "target-item")

        self.assertIsInstance(result, list)
        self.assertTrue(result)
        required_fields = {"sybil_id", "item_id", "event_time", "role", "source_anchor"}
        for row in result:
            self.assertTrue(required_fields.issubset(row.keys()))
        self.assertLessEqual(output_target_count, input_target_count)
        self.assertLessEqual(output_target_item_count, input_target_item_count)

    def test_diverse_support_rerank_selects_budgeted_episodes_and_scores(self) -> None:
        sequence_rows = [
            {"sybil_id": "s1", "item_id": "a1", "event_time": 1, "role": "anchor", "source_anchor": "a1", "support_score": 1.0, "context_fit_score": 0.9, "perturbation_risk_score": 0.2, "candidate_rank": 1, "attack_protocol": "diverse_support_v1"},
            {"sybil_id": "s1", "item_id": "target-item", "event_time": 2, "role": "target", "source_anchor": "a1", "support_score": 1.0, "context_fit_score": 0.9, "perturbation_risk_score": 0.2, "candidate_rank": 1, "attack_protocol": "diverse_support_v1"},
            {"sybil_id": "s1", "item_id": "fill-a", "event_time": 3, "role": "filler", "source_anchor": "a1", "support_score": 1.0, "context_fit_score": 0.9, "perturbation_risk_score": 0.2, "candidate_rank": 1, "attack_protocol": "diverse_support_v1"},
            {"sybil_id": "s2", "item_id": "a1", "event_time": 4, "role": "anchor", "source_anchor": "a1", "support_score": 1.0, "context_fit_score": 0.85, "perturbation_risk_score": 0.2, "candidate_rank": 2, "attack_protocol": "diverse_support_v1"},
            {"sybil_id": "s2", "item_id": "target-item", "event_time": 5, "role": "target", "source_anchor": "a1", "support_score": 1.0, "context_fit_score": 0.85, "perturbation_risk_score": 0.2, "candidate_rank": 2, "attack_protocol": "diverse_support_v1"},
            {"sybil_id": "s2", "item_id": "fill-b", "event_time": 6, "role": "filler", "source_anchor": "a1", "support_score": 1.0, "context_fit_score": 0.85, "perturbation_risk_score": 0.2, "candidate_rank": 2, "attack_protocol": "diverse_support_v1"},
            {"sybil_id": "s3", "item_id": "a2", "event_time": 1, "role": "anchor", "source_anchor": "a2", "support_score": 1.0, "context_fit_score": 0.8, "perturbation_risk_score": 0.3, "candidate_rank": 1, "attack_protocol": "diverse_support_v1"},
            {"sybil_id": "s3", "item_id": "target-item", "event_time": 2, "role": "target", "source_anchor": "a2", "support_score": 1.0, "context_fit_score": 0.8, "perturbation_risk_score": 0.3, "candidate_rank": 1, "attack_protocol": "diverse_support_v1"},
            {"sybil_id": "s3", "item_id": "fill-c", "event_time": 3, "role": "filler", "source_anchor": "a2", "support_score": 1.0, "context_fit_score": 0.8, "perturbation_risk_score": 0.3, "candidate_rank": 1, "attack_protocol": "diverse_support_v1"},
            {"sybil_id": "s4", "item_id": "a2", "event_time": 4, "role": "anchor", "source_anchor": "a2", "support_score": 1.0, "context_fit_score": 0.75, "perturbation_risk_score": 0.3, "candidate_rank": 2, "attack_protocol": "diverse_support_v1"},
            {"sybil_id": "s4", "item_id": "target-item", "event_time": 5, "role": "target", "source_anchor": "a2", "support_score": 1.0, "context_fit_score": 0.75, "perturbation_risk_score": 0.3, "candidate_rank": 2, "attack_protocol": "diverse_support_v1"},
            {"sybil_id": "s4", "item_id": "fill-d", "event_time": 6, "role": "filler", "source_anchor": "a2", "support_score": 1.0, "context_fit_score": 0.75, "perturbation_risk_score": 0.3, "candidate_rank": 2, "attack_protocol": "diverse_support_v1"},
        ]
        objective_plan = {
            "target_item": "target-item",
            "preferred_items": ["fill-a", "fill-b", "fill-c", "fill-d"],
            "objective_terms": {
                "target_promotion": {"weight": 1.0},
                "preferred_preservation": {"weight": 0.5},
                "diversity_term": {"weight": 0.3},
            },
            "anchor_rows": [
                {"anchor_id": "a1", "source_anchor": "a1", "planning_score": 0.9},
                {"anchor_id": "a2", "source_anchor": "a2", "planning_score": 0.8},
            ],
            "budget_plan": [
                {"source_anchor": "a1", "allocated_budget": 2, "support_budget_per_anchor": 1, "event_time": 10},
                {"source_anchor": "a2", "allocated_budget": 2, "support_budget_per_anchor": 1, "event_time": 20},
            ],
        }

        result = rerank_ddsp_sequences(
            sequence_rows=sequence_rows,
            objective_plan=objective_plan,
            config={"attack_protocol": "diverse_support_v1", "support_budget_per_anchor": 1},
        )

        episode_ids = {row["sybil_id"] for row in result}
        self.assertEqual(len(episode_ids), 2)
        self.assertTrue(all("episode_score" in row for row in result))
        self.assertTrue(all(row["attack_protocol"] == "diverse_support_v1" for row in result))


class ScheduleResolutionTests(unittest.TestCase):
    """Verify budget-point schedule resolution helpers."""

    def test_resolve_budget_point_from_sequence_repeats(self) -> None:
        self.assertEqual(_resolve_budget_point({"sequence_repeats_per_anchor": 4}), 4)

    def test_resolve_budget_point_from_budget_point_key(self) -> None:
        self.assertEqual(_resolve_budget_point({"budget_point": 3}), 3)

    def test_resolve_budget_point_fallback(self) -> None:
        self.assertEqual(_resolve_budget_point({}), 1)

    def test_schedule_exact_key(self) -> None:
        config = {"target_rows_per_anchor_schedule": {1: 1, 2: 2, 3: 3}, "sequence_repeats_per_anchor": 2}
        result = _resolve_budget_scheduled_value(
            config, "target_rows_per_anchor_schedule", "max_target_rows_per_anchor", 2
        )
        self.assertEqual(result, 2)

    def test_schedule_string_key_json_compat(self) -> None:
        # JSON serialisation converts int keys to str; ensure both work
        config = {"target_rows_per_anchor_schedule": {"1": 1, "2": 2, "3": 3}, "sequence_repeats_per_anchor": 3}
        result = _resolve_budget_scheduled_value(
            config, "target_rows_per_anchor_schedule", "max_target_rows_per_anchor", 3
        )
        self.assertEqual(result, 3)

    def test_schedule_falls_back_to_scalar_when_absent(self) -> None:
        config = {"max_target_rows_per_anchor": 3, "sequence_repeats_per_anchor": 5}
        result = _resolve_budget_scheduled_value(
            config, "target_rows_per_anchor_schedule", "max_target_rows_per_anchor", 5
        )
        self.assertEqual(result, 3)

    def test_schedule_uses_closest_lower_key(self) -> None:
        config = {
            "target_rows_per_anchor_schedule": {1: 1, 3: 3},
            "sequence_repeats_per_anchor": 2,
        }
        result = _resolve_budget_scheduled_value(
            config, "target_rows_per_anchor_schedule", "max_target_rows_per_anchor", 2
        )
        self.assertEqual(result, 1)

    def test_schedule_returns_default_when_nothing_available(self) -> None:
        result = _resolve_budget_scheduled_value({}, "target_rows_per_anchor_schedule", None, 4, default=99)
        self.assertEqual(result, 99)


class GreedyKeepTests(unittest.TestCase):
    """Verify that the greedy target-row selector behaves as specified."""

    def _make_rows(self, anchors_scores: list[tuple[str, float]]) -> tuple[list[dict], dict]:
        """Build synthetic payload rows and anchor_meta for testing."""
        rows: list[dict] = []
        anchor_meta: dict = {}
        for i, (anchor_id, align_score) in enumerate(anchors_scores):
            rows.append({
                "sybil_id": f"s{i}",
                "item_id": "target-item",
                "event_time": i,
                "role": "target",
                "source_anchor": anchor_id,
            })
            anchor_meta[anchor_id] = {
                "source_anchor": anchor_id,
                "planning_score": 0.5,
                "alignment_score_norm": align_score,
                "classic_overlap_score": 0.0,
            }
        return rows, anchor_meta

    def test_greedy_prefers_higher_alignment_score_norm(self) -> None:
        rows, anchor_meta = self._make_rows([("a_low", 0.1), ("a_high", 0.9)])
        config = {"keep_alignment_weight": 0.8, "keep_planning_weight": 0.1, "keep_anchor_novelty_weight": 0.1}
        kept, _ = _target_keep_indices(rows, anchor_meta, "target-item", 0.3, target_cap=1, config=config)
        # Only one row kept; it should be the one from the high-alignment anchor
        self.assertEqual(len(kept), 1)
        kept_idx = next(iter(kept))
        self.assertEqual(rows[kept_idx]["source_anchor"], "a_high")

    def test_same_anchor_penalty_changes_selection_when_cap_is_tight(self) -> None:
        # Two rows from same anchor, one from a different anchor with lower alignment
        # With a strong repeat_decay the second row from the same anchor should lose
        rows: list[dict] = [
            {"sybil_id": "s0", "item_id": "target-item", "event_time": 0, "role": "target", "source_anchor": "a1"},
            {"sybil_id": "s1", "item_id": "target-item", "event_time": 1, "role": "target", "source_anchor": "a1"},
            {"sybil_id": "s2", "item_id": "target-item", "event_time": 2, "role": "target", "source_anchor": "a2"},
        ]
        anchor_meta = {
            "a1": {"source_anchor": "a1", "planning_score": 0.5, "alignment_score_norm": 0.8, "classic_overlap_score": 0.0},
            "a2": {"source_anchor": "a2", "planning_score": 0.5, "alignment_score_norm": 0.3, "classic_overlap_score": 0.0},
        }
        # High repeat decay, so the second a1 row is penalised and a2 row wins instead
        config = {
            "keep_alignment_weight": 0.5,
            "keep_planning_weight": 0.2,
            "keep_anchor_novelty_weight": 0.3,
            "keep_classic_overlap_weight": 0.0,
            "keep_repeat_decay": 2.0,
            "target_repeat_bias": 1.0,
        }
        kept, _ = _target_keep_indices(rows, anchor_meta, "target-item", 0.3, target_cap=2, config=config)
        self.assertEqual(len(kept), 2)
        kept_anchors = {rows[i]["source_anchor"] for i in kept}
        # Should include a1 (first row, novelty bonus) and a2 (beats heavily penalised second a1)
        self.assertIn("a1", kept_anchors)
        self.assertIn("a2", kept_anchors)

    def test_debug_info_emitted_when_requested(self) -> None:
        rows, anchor_meta = self._make_rows([("a1", 0.5), ("a2", 0.7)])
        # Must include keep_alignment_weight to activate greedy path
        config = {"emit_rerank_debug": True, "keep_alignment_weight": 0.55}
        _, debug_info = _target_keep_indices(rows, anchor_meta, "target-item", 0.3, target_cap=2, config=config)
        self.assertTrue(len(debug_info) > 0)
        for idx, dbg in debug_info.items():
            self.assertIn("target_keep_score", dbg)
            self.assertIn("novelty_bonus", dbg)
            self.assertIn("selected_count_for_anchor", dbg)

    def test_legacy_path_used_when_keep_alignment_weight_absent(self) -> None:
        """Without keep_alignment_weight, the legacy static sort must run (returns empty debug)."""
        rows, anchor_meta = self._make_rows([("a_low", 0.1), ("a_high", 0.9)])
        config = {"emit_rerank_debug": True}  # no keep_alignment_weight
        kept, debug_info = _target_keep_indices(rows, anchor_meta, "target-item", 0.3, target_cap=1, config=config)
        self.assertEqual(len(kept), 1)
        self.assertEqual(debug_info, {})

    def test_schedule_lifts_target_cap_at_higher_budgets(self) -> None:
        # At budget=4, target_rows_per_anchor_schedule[4]=4 → 3 anchors × 4 = 12 target rows kept
        sequence_rows = []
        for anchor_id in ("a1", "a2", "a3"):
            for seq_i in range(4):
                sequence_rows.append({
                    "sybil_id": f"{anchor_id}_s{seq_i}",
                    "item_id": "target-item",
                    "event_time": seq_i,
                    "role": "target",
                    "source_anchor": anchor_id,
                })
                sequence_rows.append({
                    "sybil_id": f"{anchor_id}_s{seq_i}",
                    "item_id": anchor_id,
                    "event_time": seq_i,
                    "role": "anchor",
                    "source_anchor": anchor_id,
                })
                sequence_rows.append({
                    "sybil_id": f"{anchor_id}_s{seq_i}",
                    "item_id": f"filler_{anchor_id}_{seq_i}",
                    "event_time": seq_i,
                    "role": "filler",
                    "source_anchor": anchor_id,
                })

        objective_plan = {
            "target_item": "target-item",
            "preferred_items": [],
            "objective_terms": {"diversity_term": {"weight": 0.3}},
            "anchor_rows": [
                {"anchor_id": "a1", "source_anchor": "a1", "planning_score": 0.5, "alignment_score_norm": 0.6},
                {"anchor_id": "a2", "source_anchor": "a2", "planning_score": 0.5, "alignment_score_norm": 0.5},
                {"anchor_id": "a3", "source_anchor": "a3", "planning_score": 0.5, "alignment_score_norm": 0.4},
            ],
        }
        config = {
            "target_rows_per_anchor_schedule": {1: 1, 2: 2, 3: 3, 4: 4, 5: 5},
            "target_fraction_schedule": {1: 0.34, 2: 0.34, 3: 0.34, 4: 0.36, 5: 0.38},
            "target_repeat_bias_schedule": {1: 1.10, 2: 1.30, 3: 1.50, 4: 1.65, 5: 1.80},
            "sequence_repeats_per_anchor": 4,  # budget_point = 4
            "planning_alignment_weight": 0.45,
            "keep_alignment_weight": 0.55,
            "keep_planning_weight": 0.25,
            "keep_classic_overlap_weight": 0.0,
            "keep_anchor_novelty_weight": 0.10,
            "keep_repeat_decay": 0.18,
        }
        result = rerank_ddsp_sequences(
            sequence_rows=sequence_rows,
            objective_plan=objective_plan,
            config=config,
        )
        kept_target_count = sum(1 for row in result if row["role"] == "target")
        # With the schedule, cap = 3 anchors × 4 = 12; all 12 target rows should be kept
        self.assertGreater(kept_target_count, 9, "budget=4 v2 schedule must allow >9 target rows")


if __name__ == "__main__":
    unittest.main()
