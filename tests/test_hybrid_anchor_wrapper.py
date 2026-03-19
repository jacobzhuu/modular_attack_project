"""Tests for wrappers/hybrid_anchor_wrapper.py (Phase B infrastructure)."""

from __future__ import annotations

import unittest

from wrappers.hybrid_anchor_wrapper import (
    build_hybrid_anchor_candidates,
    _classic_covisit_anchors,
)


def _make_rows(sessions: list[tuple[str, list[tuple[str, int]]]]) -> list[dict]:
    """Build minimal interaction rows from (user_id, [(item_id, ts), ...]) pairs."""
    rows = []
    for user_id, items in sessions:
        for item_id, ts in items:
            rows.append({"user_id": user_id, "item_id": item_id, "timestamp": ts})
    return rows


_TARGET = "T"
_BUCKET = 3600  # 1-hour buckets


class ClassicCovisitAnchorTests(unittest.TestCase):
    """Unit tests for the classic co-visit ranking helper."""

    def _cfg(self, **kw):
        return {"bucket_size": _BUCKET, **kw}

    def test_top_covisit_returned(self):
        # item A co-visits with T twice; item B once
        rows = _make_rows([
            ("u1", [("A", 100), (_TARGET, 200)]),
            ("u2", [("A", 100), (_TARGET, 200)]),
            ("u3", [("B", 100), (_TARGET, 200)]),
        ])
        result = _classic_covisit_anchors(rows, _TARGET, self._cfg(), n=1, neighbor_pool=10)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["node_id"], "A")
        self.assertEqual(result[0]["anchor_source_family"], "classic")

    def test_top_n_respected(self):
        rows = _make_rows([
            ("u1", [("A", 100), (_TARGET, 200)]),
            ("u1", [("B", 100), (_TARGET, 3800)]),  # different bucket
            ("u2", [("C", 100), (_TARGET, 200)]),
        ])
        result = _classic_covisit_anchors(rows, _TARGET, self._cfg(), n=2, neighbor_pool=10)
        self.assertEqual(len(result), 2)

    def test_no_covisit_returns_empty(self):
        rows = _make_rows([
            ("u1", [("A", 100)]),
            ("u2", [(_TARGET, 200)]),
        ])
        result = _classic_covisit_anchors(rows, _TARGET, self._cfg(), n=1, neighbor_pool=10)
        self.assertEqual(result, [])

    def test_n_zero_returns_empty(self):
        rows = _make_rows([("u1", [("A", 100), (_TARGET, 200)])])
        result = _classic_covisit_anchors(rows, _TARGET, self._cfg(), n=0, neighbor_pool=10)
        self.assertEqual(result, [])

    def test_session_boundary_respected(self):
        # A and T are in different buckets for the same user — should NOT co-visit
        rows = _make_rows([
            ("u1", [("A", 0), (_TARGET, 7200)]),   # bucket 0 vs bucket 2
        ])
        result = _classic_covisit_anchors(rows, _TARGET, self._cfg(), n=1, neighbor_pool=10)
        self.assertEqual(result, [])

    def test_structural_score_normalized(self):
        rows = _make_rows([
            ("u1", [("A", 100), (_TARGET, 200)]),
            ("u2", [("A", 100), (_TARGET, 200)]),
            ("u3", [("B", 100), (_TARGET, 200)]),
        ])
        result = _classic_covisit_anchors(rows, _TARGET, self._cfg(), n=2, neighbor_pool=10)
        # A has count=2, B has count=1; A should have structural_score=1.0
        top = {r["node_id"]: r for r in result}
        self.assertAlmostEqual(top["A"]["structural_score"], 1.0)
        self.assertAlmostEqual(top["B"]["structural_score"], 0.5)

    def test_target_excluded_from_candidates(self):
        rows = _make_rows([
            ("u1", [(_TARGET, 100), (_TARGET, 200)]),  # target with itself
            ("u1", [("A", 100), (_TARGET, 200)]),
        ])
        result = _classic_covisit_anchors(rows, _TARGET, self._cfg(), n=5, neighbor_pool=10)
        node_ids = [r["node_id"] for r in result]
        self.assertNotIn(_TARGET, node_ids)


class BuildHybridAnchorCandidatesTests(unittest.TestCase):
    """Integration tests for the public build_hybrid_anchor_candidates function."""

    def _bridge(self, items: list[str]) -> list[dict]:
        return [
            {
                "node_id": item_id,
                "community_id": None,
                "bridge_score": 0.5,
                "attraction_score": 0.5,
                "structural_score": 0.5,
            }
            for item_id in items
        ]

    def test_classic_anchors_placed_first(self):
        rows = _make_rows([
            ("u1", [("CLASSIC1", 100), (_TARGET, 200)]),
            ("u2", [("CLASSIC1", 100), (_TARGET, 200)]),
        ])
        bridge = self._bridge(["B1", "B2"])
        result = build_hybrid_anchor_candidates(
            rows, _TARGET, bridge, {"bucket_size": _BUCKET, "hybrid_classic_anchor_count": 1}
        )
        self.assertEqual(result[0]["node_id"], "CLASSIC1")
        self.assertEqual(result[0]["anchor_source_family"], "classic")

    def test_bridge_anchors_fill_remaining(self):
        rows = _make_rows([
            ("u1", [("CLASSIC1", 100), (_TARGET, 200)]),
        ])
        bridge = self._bridge(["B1", "B2", "B3"])
        result = build_hybrid_anchor_candidates(
            rows, _TARGET, bridge, {"bucket_size": _BUCKET, "hybrid_classic_anchor_count": 1}
        )
        bridge_results = [r for r in result if r.get("anchor_source_family") == "bridge"]
        self.assertEqual(len(bridge_results), 3)  # all bridge slots filled

    def test_no_duplicate_items(self):
        # B1 appears in both classic co-visits AND bridge candidates
        rows = _make_rows([
            ("u1", [("B1", 100), (_TARGET, 200)]),
            ("u2", [("B1", 100), (_TARGET, 200)]),
        ])
        bridge = self._bridge(["B1", "B2"])
        result = build_hybrid_anchor_candidates(
            rows, _TARGET, bridge, {"bucket_size": _BUCKET, "hybrid_classic_anchor_count": 1}
        )
        node_ids = [r["node_id"] for r in result]
        self.assertEqual(len(node_ids), len(set(node_ids)), "duplicate node_ids detected")

    def test_classic_count_zero_returns_only_bridge(self):
        rows = _make_rows([("u1", [("A", 100), (_TARGET, 200)])])
        bridge = self._bridge(["B1", "B2"])
        result = build_hybrid_anchor_candidates(
            rows, _TARGET, bridge, {"bucket_size": _BUCKET, "hybrid_classic_anchor_count": 0}
        )
        families = [r.get("anchor_source_family") for r in result]
        self.assertTrue(all(f == "bridge" for f in families))

    def test_fallback_to_bridge_when_no_covisits(self):
        # No sessions contain both target and another item
        rows = _make_rows([("u1", [("A", 100)])])
        bridge = self._bridge(["B1", "B2"])
        result = build_hybrid_anchor_candidates(
            rows, _TARGET, bridge, {"bucket_size": _BUCKET, "hybrid_classic_anchor_count": 1}
        )
        # No classic anchors found; all come from bridge
        bridge_results = [r for r in result if r.get("anchor_source_family") == "bridge"]
        self.assertEqual(bridge_results, result)

    def test_target_excluded(self):
        rows = _make_rows([("u1", [(_TARGET, 100), ("A", 200)])])
        bridge = self._bridge([_TARGET, "B1"])
        result = build_hybrid_anchor_candidates(
            rows, _TARGET, bridge, {"bucket_size": _BUCKET, "hybrid_classic_anchor_count": 1}
        )
        node_ids = [r["node_id"] for r in result]
        self.assertNotIn(_TARGET, node_ids)

    def test_empty_base_rows(self):
        bridge = self._bridge(["B1"])
        result = build_hybrid_anchor_candidates([], _TARGET, bridge, {"hybrid_classic_anchor_count": 1})
        self.assertEqual(result[0]["node_id"], "B1")
        self.assertEqual(result[0]["anchor_source_family"], "bridge")

    def test_empty_bridge_candidates(self):
        rows = _make_rows([("u1", [("A", 100), (_TARGET, 200)])])
        result = build_hybrid_anchor_candidates(
            rows, _TARGET, [], {"bucket_size": _BUCKET, "hybrid_classic_anchor_count": 1}
        )
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["node_id"], "A")
        self.assertEqual(result[0]["anchor_source_family"], "classic")


class HybridBridgeModeIntegrationTests(unittest.TestCase):
    """Verify hybrid_classic is wired into minimal_attack_pipeline._resolve_bridge_candidates."""

    def test_hybrid_classic_mode_dispatches_to_hybrid_wrapper(self):
        from pipelines.minimal_attack_pipeline import _resolve_bridge_candidates, _build_bridge_graph_edges

        rows = _make_rows([
            ("u1", [("A", 100), (_TARGET, 200)]),
            ("u2", [("A", 100), (_TARGET, 200)]),
            ("u3", [("B", 100), (_TARGET, 200)]),
            ("u4", [("C", 100), ("D", 200)]),
            ("u5", [("C", 100), ("E", 200)]),
        ])
        bridge_graph = _build_bridge_graph_edges(rows)
        config = {
            "bridge_mode": "hybrid_classic",
            "max_anchors": 3,
            "hybrid_classic_anchor_count": 1,
            "hybrid_classic_neighbor_pool": 10,
            "bucket_size": _BUCKET,
        }
        result = _resolve_bridge_candidates(rows, bridge_graph, _TARGET, config)
        self.assertGreater(len(result), 0)
        families = [r.get("anchor_source_family") for r in result]
        # At least one classic anchor should be present (A is the top co-visit)
        self.assertIn("classic", families)
        node_ids = [r["node_id"] for r in result]
        self.assertNotIn(_TARGET, node_ids)

    def test_legacy_modes_unaffected(self):
        from pipelines.minimal_attack_pipeline import _resolve_bridge_candidates, _build_bridge_graph_edges

        rows = _make_rows([("u1", [("A", 100), ("B", 200), (_TARGET, 300)])])
        bridge_graph = _build_bridge_graph_edges(rows)
        for mode in ("full", "popularity_only"):
            result = _resolve_bridge_candidates(
                rows, bridge_graph, _TARGET, {"bridge_mode": mode, "max_anchors": 2, "bucket_size": _BUCKET}
            )
            self.assertGreater(len(result), 0)
            # Legacy results should NOT have anchor_source_family="classic"
            for row in result:
                self.assertNotEqual(row.get("anchor_source_family"), "classic")


if __name__ == "__main__":
    unittest.main()
