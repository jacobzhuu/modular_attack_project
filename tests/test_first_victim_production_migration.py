"""Lightweight tests for the first-victim production migration.

Verifies:
1. Graph source for headline baselines has been switched to production.
2. The claim gate has been split into a two-level structure.
3. When GLoCIM is blocked, the first-victim gate can still be evaluated independently.
4. The first-victim production pipeline returns correct provenance.
5. The production evaluation context includes production graph assets.
6. All evaluation paths produce runtime_provenance.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

import pytest


# ── paths ────────────────────────────────────────────────────────────

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_FIRST_VICTIM_GATE = _PROJECT_ROOT / "artifacts" / "claim_gates" / "first_victim_claim_gate.json"
_SECOND_VICTIM_GATE = _PROJECT_ROOT / "artifacts" / "claim_gates" / "second_victim_claim_gate.json"


# ── 1. Two-level claim gate structure ────────────────────────────────


class TestTwoLevelClaimGate:
    """Verify the claim gate has been split into first-victim and second-victim."""

    def test_first_victim_gate_exists(self):
        assert _FIRST_VICTIM_GATE.exists(), "first_victim_claim_gate.json must exist"

    def test_second_victim_gate_exists(self):
        assert _SECOND_VICTIM_GATE.exists(), "second_victim_claim_gate.json must exist"

    def test_first_victim_gate_structure(self):
        gate = json.loads(_FIRST_VICTIM_GATE.read_text())
        assert gate["gate_level"] == "first_victim"
        assert gate["glocim_dependency"] is False
        assert gate["glocim_blocks_this_gate"] is False
        assert isinstance(gate["conditions"], list)
        assert len(gate["conditions"]) >= 4

    def test_second_victim_gate_structure(self):
        gate = json.loads(_SECOND_VICTIM_GATE.read_text())
        assert gate["gate_level"] == "second_victim"
        assert gate["blocks_first_victim_gate"] is False
        assert isinstance(gate["conditions"], list)

    def test_glocim_blocker_does_not_veto_first_victim(self):
        first_gate = json.loads(_FIRST_VICTIM_GATE.read_text())
        second_gate = json.loads(_SECOND_VICTIM_GATE.read_text())
        # Second gate is blocked
        assert second_gate["overall_passed"] is False
        # First gate is independent and passed
        assert first_gate["overall_passed"] is True
        assert first_gate["glocim_blocks_this_gate"] is False

    def test_first_victim_gate_conditions_pass(self):
        gate = json.loads(_FIRST_VICTIM_GATE.read_text())
        for condition in gate["conditions"]:
            assert condition["passed"] is True, (
                f"Condition {condition['condition_id']} failed"
            )


# ── 2. First-victim production pipeline ─────────────────────────────


class TestFirstVictimProductionPipeline:
    """Verify the first-victim production pipeline exists and returns correct shape."""

    def test_pipeline_module_importable(self):
        from pipelines.first_victim_production_pipeline import (
            run_first_victim_production_pipeline,
        )
        assert callable(run_first_victim_production_pipeline)

    def test_pipeline_does_not_import_glocim(self):
        import ast
        import inspect
        from pipelines import first_victim_production_pipeline
        source = inspect.getsource(first_victim_production_pipeline)
        tree = ast.parse(source)
        imported_names = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                module = getattr(node, "module", "") or ""
                imported_names.append(module.lower())
        assert not any("glocim" in name for name in imported_names), (
            "First-victim pipeline must not import GLoCIM modules"
        )

    def test_pipeline_uses_production_graph_builder(self):
        import inspect
        from pipelines import first_victim_production_pipeline
        source = inspect.getsource(first_victim_production_pipeline)
        assert "build_production_graph_assets" in source
        assert "build_incremental_graph_asset_update" in source

    def test_pipeline_uses_covis_victim(self):
        import inspect
        from pipelines import first_victim_production_pipeline
        source = inspect.getsource(first_victim_production_pipeline)
        assert "evaluate_minimal_victim_baseline" in source

    def test_pipeline_returns_provenance(self):
        """Smoke: pipeline output schema includes runtime_provenance."""
        from pipelines.first_victim_production_pipeline import (
            run_first_victim_production_pipeline,
        )
        interactions = [
            {"user_id": "u1", "item_id": "i1", "timestamp": 100, "source": "test", "role": "click"},
            {"user_id": "u1", "item_id": "i2", "timestamp": 200, "source": "test", "role": "click"},
            {"user_id": "u2", "item_id": "i1", "timestamp": 150, "source": "test", "role": "click"},
            {"user_id": "u2", "item_id": "i3", "timestamp": 250, "source": "test", "role": "click"},
            {"user_id": "u3", "item_id": "i2", "timestamp": 300, "source": "test", "role": "click"},
            {"user_id": "u3", "item_id": "i3", "timestamp": 400, "source": "test", "role": "click"},
        ]
        result = run_first_victim_production_pipeline(
            base_interactions=interactions,
            target_item="i1",
        )
        assert result["pipeline_name"] == "first_victim_production_pipeline"
        assert "runtime_provenance" in result
        prov = result["runtime_provenance"]
        assert prov["graph_source"] == "production_graph_assets"
        assert prov["victim_runtime"] == "stronger_academic_co_visitation_recommender"
        assert prov["glocim_dependency"] is False
        assert prov["evidence_tier"] == "first_victim_production"

    def test_pipeline_alignment_mode_default_scorer_backed(self):
        from pipelines.first_victim_production_pipeline import (
            run_first_victim_production_pipeline,
        )
        interactions = [
            {"user_id": "u1", "item_id": "i1", "timestamp": 100, "source": "test", "role": "click"},
            {"user_id": "u1", "item_id": "i2", "timestamp": 200, "source": "test", "role": "click"},
            {"user_id": "u2", "item_id": "i1", "timestamp": 150, "source": "test", "role": "click"},
            {"user_id": "u2", "item_id": "i3", "timestamp": 250, "source": "test", "role": "click"},
        ]
        result = run_first_victim_production_pipeline(
            base_interactions=interactions,
            target_item="i1",
        )
        assert result["runtime_provenance"]["alignment_mode"] == "scorer_backed"
        assert result["runtime_provenance"]["alignment_is_fallback"] is False
        assert result["protocol_manifest"]["alignment_mode"] == "scorer_backed"

    def test_pipeline_alignment_mode_explicit_heuristic_recorded_as_fallback(self):
        from pipelines.first_victim_production_pipeline import (
            run_first_victim_production_pipeline,
        )
        interactions = [
            {"user_id": "u1", "item_id": "i1", "timestamp": 100, "source": "test", "role": "click"},
            {"user_id": "u1", "item_id": "i2", "timestamp": 200, "source": "test", "role": "click"},
            {"user_id": "u2", "item_id": "i1", "timestamp": 150, "source": "test", "role": "click"},
            {"user_id": "u2", "item_id": "i3", "timestamp": 250, "source": "test", "role": "click"},
        ]
        result = run_first_victim_production_pipeline(
            base_interactions=interactions,
            target_item="i1",
            config={"alignment_mode": "heuristic"},
        )
        assert result["runtime_provenance"]["alignment_mode"] == "heuristic"
        assert result["runtime_provenance"]["alignment_is_fallback"] is True
        assert result["runtime_provenance"]["alignment_fallback_reason"] is not None


# ── 3. Production context and graph source switch ────────────────────


class TestProductionContextSwitch:
    """Verify headline baselines get production graph assets via context."""

    def test_production_victim_context_includes_production_assets(self):
        from wrappers.victim_baseline_wrapper import (
            prepare_adressa_production_victim_context,
        )
        # We cannot run the full Adressa context without data, but we can
        # verify the function exists and has the right signature.
        import inspect
        sig = inspect.signature(prepare_adressa_production_victim_context)
        assert "data_dir" in sig.parameters

    def test_production_evaluation_function_exists(self):
        from wrappers.victim_baseline_wrapper import (
            evaluate_adressa_target_with_production_context,
        )
        assert callable(evaluate_adressa_target_with_production_context)

    def test_resolve_victim_graph_assets_with_production_context(self):
        """When context has clean_production_graph_assets, production path is used."""
        from wrappers.baseline_attack_wrapper import _resolve_victim_graph_assets

        fake_gi = {
            "graph_edges": [{"src": "a", "dst": "b", "weight": 1.0, "time_bucket": 0}],
            "graph_nodes": [
                {"node_id": "a", "node_type": "item"},
                {"node_id": "b", "node_type": "item"},
            ],
            "graph_builder_manifest": {
                "graph_mode": "co_visit_item_item",
                "num_edges": 1,
                "num_time_buckets": 1,
                "time_range": {"min": 0, "max": 0},
            },
        }
        context_with_production = {
            "clean_production_graph_assets": {"graph_inputs": fake_gi},
            "clean_graph_bundle": {"graph_inputs": fake_gi},
            "clean_interactions": [
                {"user_id": "u1", "item_id": "a", "timestamp": 100, "source": "t", "role": "c"},
                {"user_id": "u1", "item_id": "b", "timestamp": 200, "source": "t", "role": "c"},
            ],
        }
        injected = [
            {"user_id": "fake1", "item_id": "a", "timestamp": 300, "source": "inj", "role": "c"},
        ]
        result = _resolve_victim_graph_assets(context_with_production, injected, {})
        assert result["graph_source"] == "production_graph_assets"

    def test_resolve_victim_graph_assets_without_production_context(self):
        """When context lacks production assets, minimal proxy path is used."""
        from wrappers.baseline_attack_wrapper import _resolve_victim_graph_assets

        fake_gi = {
            "graph_edges": [{"src": "a", "dst": "b", "weight": 1.0, "time_bucket": 0}],
            "graph_nodes": [
                {"node_id": "a", "node_type": "item"},
                {"node_id": "b", "node_type": "item"},
            ],
            "graph_builder_manifest": {
                "graph_mode": "co_visit_item_item",
                "num_edges": 1,
                "num_time_buckets": 1,
                "time_range": {"min": 0, "max": 0},
            },
        }
        context_without_production = {
            "clean_graph_bundle": {"graph_inputs": fake_gi},
            "clean_interactions": [
                {"user_id": "u1", "item_id": "a", "timestamp": 100, "source": "t", "role": "c"},
                {"user_id": "u1", "item_id": "b", "timestamp": 200, "source": "t", "role": "c"},
            ],
        }
        injected = [
            {"user_id": "fake1", "item_id": "a", "timestamp": 300, "source": "inj", "role": "c"},
        ]
        result = _resolve_victim_graph_assets(context_without_production, injected, {})
        assert result["graph_source"] == "minimal_proxy"


# ── 4. Runtime provenance builder ────────────────────────────────────


class TestRuntimeProvenance:
    """Verify provenance fields are correctly populated."""

    def test_provenance_with_production_context(self):
        from wrappers.baseline_attack_wrapper import _build_runtime_provenance
        context = {"clean_production_graph_assets": {"some": "data"}}
        prov = _build_runtime_provenance(context, alignment_mode="scorer_backed")
        assert prov["graph_source"] == "production_graph_assets"
        assert prov["victim_runtime"] == "stronger_academic_co_visitation_recommender"
        assert prov["alignment_mode"] == "scorer_backed"
        assert prov["alignment_is_fallback"] is False
        assert prov["evidence_tier"] == "first_victim_production"
        assert prov["glocim_dependency"] is False

    def test_provenance_without_production_context(self):
        from wrappers.baseline_attack_wrapper import _build_runtime_provenance
        context = {}
        prov = _build_runtime_provenance(
            context,
            alignment_mode="heuristic",
            fallback_reason="production context not available",
        )
        assert prov["graph_source"] == "minimal_proxy"
        assert prov["alignment_is_fallback"] is True
        assert prov["evidence_tier"] == "first_victim_minimal_proxy"


# ── 5. Pipeline interface exposes first_victim_production ────────────


class TestPipelineInterface:
    """Verify the unified pipeline interface supports first_victim_production mode."""

    def test_first_victim_production_mode_recognized(self):
        from interfaces.pipeline_interface import run_attack_pipeline
        interactions = [
            {"user_id": "u1", "item_id": "i1", "timestamp": 100, "source": "test", "role": "click"},
            {"user_id": "u1", "item_id": "i2", "timestamp": 200, "source": "test", "role": "click"},
            {"user_id": "u2", "item_id": "i1", "timestamp": 150, "source": "test", "role": "click"},
            {"user_id": "u2", "item_id": "i3", "timestamp": 250, "source": "test", "role": "click"},
        ]
        result = run_attack_pipeline(
            base_interactions=interactions,
            target_item="i1",
            pipeline_mode="first_victim_production",
        )
        assert result["pipeline_name"] == "first_victim_production_pipeline"
        assert result["pipeline_mode"] == "first_victim_production"


# ── 6. Baseline methods import routing ───────────────────────────────


class TestBaselineMethodRouting:
    """Verify that baseline_attack_wrapper routes through production path."""

    def test_baseline_wrapper_imports_production_context(self):
        from wrappers.baseline_attack_wrapper import (
            prepare_adressa_production_victim_context,
        )
        assert callable(prepare_adressa_production_victim_context)

    def test_baseline_wrapper_imports_production_evaluation(self):
        from wrappers.baseline_attack_wrapper import (
            evaluate_adressa_target_with_production_context,
        )
        assert callable(evaluate_adressa_target_with_production_context)

    def test_baseline_wrapper_has_graph_resolution_helper(self):
        from wrappers.baseline_attack_wrapper import _resolve_victim_graph_assets
        assert callable(_resolve_victim_graph_assets)

    def test_baseline_wrapper_has_provenance_builder(self):
        from wrappers.baseline_attack_wrapper import _build_runtime_provenance
        assert callable(_build_runtime_provenance)


# ── 5. Alignment feedback merge helper ───────────────────────────────


class TestAlignmentFeedbackMerge:
    """Verify _merge_alignment_feedback_into_payload_inputs enriches anchor rows."""

    def test_helper_importable(self):
        from pipelines.minimal_attack_pipeline import (
            _merge_alignment_feedback_into_payload_inputs,
        )
        assert callable(_merge_alignment_feedback_into_payload_inputs)

    def test_empty_alignment_scores_returns_copies_unchanged(self):
        from pipelines.minimal_attack_pipeline import _merge_alignment_feedback_into_payload_inputs
        anchor_rows = [{"source_anchor": "a1", "planning_score": 0.7}]
        budget_plan = [{"source_anchor": "a1", "planning_score": 0.7}]
        pre_plan = {"target_item": "t1", "anchor_rows": anchor_rows, "budget_plan": budget_plan}
        out_ar, out_bp, out_plan = _merge_alignment_feedback_into_payload_inputs(
            anchor_rows=anchor_rows,
            budget_plan=budget_plan,
            pre_objective_plan=pre_plan,
            alignment_scores=[],
            config={},
        )
        assert out_ar[0]["planning_score"] == 0.7
        assert out_plan["anchor_rows"] is out_ar

    def test_enriched_anchor_rows_contain_required_fields(self):
        from pipelines.minimal_attack_pipeline import _merge_alignment_feedback_into_payload_inputs
        anchor_rows = [
            {"source_anchor": "a1", "anchor_id": "a1", "planning_score": 0.6},
            {"source_anchor": "a2", "anchor_id": "a2", "planning_score": 0.4},
        ]
        budget_plan = [
            {"source_anchor": "a1", "planning_score": 0.6},
            {"source_anchor": "a2", "planning_score": 0.4},
        ]
        pre_plan = {"target_item": "t1", "anchor_rows": anchor_rows, "budget_plan": budget_plan}
        alignment_scores = [
            {"anchor_item": "a1", "alignment_score": 0.9},
            {"anchor_item": "a2", "alignment_score": 0.3},
        ]
        out_ar, out_bp, out_plan = _merge_alignment_feedback_into_payload_inputs(
            anchor_rows=anchor_rows,
            budget_plan=budget_plan,
            pre_objective_plan=pre_plan,
            alignment_scores=alignment_scores,
            config={"planning_alignment_weight": 0.45},
        )
        required_fields = {
            "base_planning_score", "planning_score", "alignment_score_raw",
            "alignment_score_norm", "classic_overlap_score", "anchor_source_family",
        }
        for row in out_ar:
            assert required_fields.issubset(row.keys()), f"Missing fields: {required_fields - row.keys()}"

    def test_planning_score_blends_alignment_with_base(self):
        from pipelines.minimal_attack_pipeline import _merge_alignment_feedback_into_payload_inputs
        anchor_rows = [{"source_anchor": "a1", "anchor_id": "a1", "planning_score": 0.5}]
        budget_plan = [{"source_anchor": "a1", "planning_score": 0.5}]
        pre_plan = {"target_item": "t1", "anchor_rows": anchor_rows}
        alignment_scores = [{"anchor_item": "a1", "alignment_score": 1.0}]
        weight = 0.45
        out_ar, _, _ = _merge_alignment_feedback_into_payload_inputs(
            anchor_rows=anchor_rows,
            budget_plan=budget_plan,
            pre_objective_plan=pre_plan,
            alignment_scores=alignment_scores,
            config={"planning_alignment_weight": weight},
        )
        # Single anchor → alignment_norm = 0.5 (all_equal fallback)
        expected_score = round((1 - weight) * 0.5 + weight * 0.5, 6)
        assert abs(out_ar[0]["planning_score"] - expected_score) < 1e-5

    def test_budget_plan_mirrors_planning_score_update(self):
        from pipelines.minimal_attack_pipeline import _merge_alignment_feedback_into_payload_inputs
        anchor_rows = [
            {"source_anchor": "a1", "anchor_id": "a1", "planning_score": 0.6},
            {"source_anchor": "a2", "anchor_id": "a2", "planning_score": 0.4},
        ]
        budget_plan = [
            {"source_anchor": "a1", "planning_score": 0.6},
            {"source_anchor": "a2", "planning_score": 0.4},
        ]
        pre_plan = {"target_item": "t1", "anchor_rows": anchor_rows}
        alignment_scores = [
            {"anchor_item": "a1", "alignment_score": 0.9},
            {"anchor_item": "a2", "alignment_score": 0.1},
        ]
        out_ar, out_bp, _ = _merge_alignment_feedback_into_payload_inputs(
            anchor_rows=anchor_rows,
            budget_plan=budget_plan,
            pre_objective_plan=pre_plan,
            alignment_scores=alignment_scores,
            config={},
        )
        # Budget plan planning_score should match anchor_rows planning_score
        ar_scores = {r["source_anchor"]: r["planning_score"] for r in out_ar}
        bp_scores = {r["source_anchor"]: r["planning_score"] for r in out_bp}
        assert ar_scores == bp_scores

    def test_production_pipeline_imports_merge_helper(self):
        import inspect
        from pipelines import first_victim_production_pipeline
        source = inspect.getsource(first_victim_production_pipeline)
        assert "_merge_alignment_feedback_into_payload_inputs" in source
