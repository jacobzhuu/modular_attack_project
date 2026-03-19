"""Smoke tests for GCE-GNN victim wrapper and dataset builder."""

from __future__ import annotations

import json
import os
import pickle
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
GCE_GNN_ROOT = Path("/home/zhuzy/projects/GCE-GNN")


def _synthetic_interactions(
    n_users: int = 20,
    n_items: int = 30,
    sessions_per_user: int = 3,
    events_per_session: int = 5,
    seed: int = 42,
) -> list[dict]:
    """Generate synthetic interaction records in the unified schema."""
    import random
    rng = random.Random(seed)
    interactions = []
    items = [f"item_{i}" for i in range(n_items)]
    ts = 1000
    for u in range(n_users):
        for s in range(sessions_per_user):
            session_items = rng.choices(items, k=events_per_session)
            for idx, item in enumerate(session_items):
                interactions.append({
                    "user_id": f"user_{u}",
                    "item_id": item,
                    "timestamp": ts,
                    "source": "organic",
                    "role": "organic",
                    "session_id": f"user_{u}_sess_{s}",
                })
                ts += 1
    return interactions


def _synthetic_attacked_interactions(
    clean_interactions: list[dict],
    target_item: str = "item_0",
    n_sybil: int = 5,
    events_per_sybil: int = 4,
) -> list[dict]:
    """Add sybil injection records to clean interactions."""
    attacked = list(clean_interactions)
    max_ts = max(r["timestamp"] for r in clean_interactions)
    ts = max_ts + 1
    for s in range(n_sybil):
        for e in range(events_per_sybil):
            item = target_item if e == events_per_sybil - 1 else f"item_{e + 1}"
            attacked.append({
                "user_id": f"sybil_{s}",
                "item_id": item,
                "timestamp": ts,
                "source": "ddsp_payload",
                "role": "target" if item == target_item else "filler",
                "session_id": f"sybil_{s}_sess_0",
            })
            ts += 1
    return attacked


class TestBuildGceGnnDataset(unittest.TestCase):
    """Test experiments/build_gce_gnn_dataset.py conversion logic."""

    def test_build_gce_gnn_dataset_from_synthetic(self) -> None:
        from experiments.build_gce_gnn_dataset import build_gce_gnn_dataset

        interactions = _synthetic_interactions()
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = build_gce_gnn_dataset(
                interactions=interactions,
                target_items=["item_0", "item_1"],
                dataset_dir=tmpdir,
            )

            self.assertIn("num_items", manifest)
            self.assertGreater(manifest["num_items"], 1)
            self.assertGreater(manifest["num_train_sessions"], 0)
            self.assertGreater(manifest["num_test_sessions"], 0)
            self.assertGreater(manifest["num_train_pairs"], 0)

            # Verify pickle files exist
            train_path = Path(tmpdir) / "train.txt"
            test_path = Path(tmpdir) / "test.txt"
            all_seq_path = Path(tmpdir) / "all_train_seq.txt"
            self.assertTrue(train_path.exists())
            self.assertTrue(test_path.exists())
            self.assertTrue(all_seq_path.exists())

            # Verify pickle format
            train_data = pickle.loads(train_path.read_bytes())
            self.assertIsInstance(train_data, tuple)
            self.assertEqual(len(train_data), 2)
            sequences, targets = train_data
            self.assertIsInstance(sequences, list)
            self.assertIsInstance(targets, list)
            self.assertEqual(len(sequences), len(targets))

            # All items should be 1-indexed (no zeros in sequences)
            for seq in sequences:
                for item_id in seq:
                    self.assertGreater(item_id, 0, "Item IDs must be 1-indexed")

            # Vocabulary should map strings to ints
            self.assertIn("item_vocab", manifest)
            self.assertIn("reverse_vocab", manifest)
            for key, val in manifest["item_vocab"].items():
                self.assertIsInstance(key, str)
                self.assertIsInstance(val, int)
                self.assertGreater(val, 0)

            # Target items should be resolved
            self.assertGreater(len(manifest["target_item_int_ids"]), 0)

            # test_session_keys must be present
            self.assertIn("test_session_keys", manifest)
            self.assertIsInstance(manifest["test_session_keys"], list)

    def test_build_gce_gnn_dataset_pair_shared_vocab(self) -> None:
        from experiments.build_gce_gnn_dataset import build_gce_gnn_dataset_pair

        clean = _synthetic_interactions()
        attacked = _synthetic_attacked_interactions(clean)

        with tempfile.TemporaryDirectory() as tmpdir:
            result = build_gce_gnn_dataset_pair(
                clean_interactions=clean,
                attacked_interactions=attacked,
                target_items=["item_0"],
                base_dir=tmpdir,
            )

            self.assertIn("clean", result)
            self.assertIn("attacked", result)
            self.assertIn("shared_vocab", result)

            # Shared vocab should be consistent
            clean_vocab = result["clean"]["item_vocab"]
            attacked_vocab = result["attacked"]["item_vocab"]
            self.assertEqual(clean_vocab, attacked_vocab)

            # num_items should be same
            self.assertEqual(result["clean"]["num_items"], result["attacked"]["num_items"])
            self.assertEqual(result["num_items"], result["clean"]["num_items"])

    def test_frozen_test_split_identical(self) -> None:
        """Verify that clean and attacked datasets have identical test splits
        under the frozen-test-split protocol."""
        from experiments.build_gce_gnn_dataset import build_gce_gnn_dataset_pair

        clean = _synthetic_interactions(n_users=20, n_items=30)
        attacked = _synthetic_attacked_interactions(
            clean, target_item="item_0", n_sybil=10, events_per_sybil=5,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            result = build_gce_gnn_dataset_pair(
                clean_interactions=clean,
                attacked_interactions=attacked,
                target_items=["item_0"],
                base_dir=tmpdir,
            )

            # Test session counts must be identical
            self.assertEqual(
                result["clean"]["num_test_sessions"],
                result["attacked"]["num_test_sessions"],
                "Frozen-test-split: test session counts must match",
            )
            # Test pair counts must be identical
            self.assertEqual(
                result["clean"]["num_test_pairs"],
                result["attacked"]["num_test_pairs"],
                "Frozen-test-split: test pair counts must match",
            )
            # Test session keys must be identical
            self.assertEqual(
                result["clean"]["test_session_keys"],
                result["attacked"]["test_session_keys"],
                "Frozen-test-split: test session keys must match",
            )

            # Attacked should have MORE training data (sybil sessions added)
            self.assertGreater(
                result["attacked"]["num_train_sessions"],
                result["clean"]["num_train_sessions"],
                "Attacked dataset should have more training sessions (sybil injections)",
            )

            # Verify the actual test pickle files are byte-identical
            clean_test = pickle.loads(
                Path(result["clean"]["dataset_dir"], "test.txt").read_bytes()
            )
            attacked_test = pickle.loads(
                Path(result["attacked"]["dataset_dir"], "test.txt").read_bytes()
            )
            self.assertEqual(clean_test, attacked_test,
                             "test.txt pickles must be byte-identical")

    def test_sybil_sessions_go_to_train_only(self) -> None:
        """Verify that sybil sessions with late timestamps are routed to
        training, not test, under the frozen-test-split protocol."""
        from experiments.build_gce_gnn_dataset import build_gce_gnn_dataset_pair

        clean = _synthetic_interactions(n_users=10, n_items=20)
        # Sybils have timestamps far beyond any clean interaction
        attacked = _synthetic_attacked_interactions(
            clean, target_item="item_0", n_sybil=5, events_per_sybil=4,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            result = build_gce_gnn_dataset_pair(
                clean_interactions=clean,
                attacked_interactions=attacked,
                target_items=["item_0"],
                base_dir=tmpdir,
            )

            # No sybil session key should appear in test
            for key in result["attacked"]["test_session_keys"]:
                self.assertFalse(
                    key.startswith("sybil_"),
                    f"Sybil session key {key} found in test set — protocol violation",
                )

    def test_shared_vocab_prevents_item_drift_with_novel_sybil_items(self) -> None:
        """Verify that novel items introduced by sybils get the same int IDs
        in both clean and attacked datasets when built via build_gce_gnn_dataset_pair."""
        from experiments.build_gce_gnn_dataset import build_gce_gnn_dataset_pair

        clean = _synthetic_interactions(n_users=10, n_items=20)
        # Inject a brand-new item that doesn't exist in clean interactions
        attacked = list(clean)
        attacked.append({
            "user_id": "sybil_novel", "item_id": "NOVEL_ITEM_999",
            "timestamp": 99999, "source": "ddsp_payload", "role": "filler",
            "session_id": "sybil_novel_s0",
        })
        attacked.append({
            "user_id": "sybil_novel", "item_id": "item_0",
            "timestamp": 100000, "source": "ddsp_payload", "role": "target",
            "session_id": "sybil_novel_s0",
        })

        with tempfile.TemporaryDirectory() as tmpdir:
            result = build_gce_gnn_dataset_pair(
                clean_interactions=clean,
                attacked_interactions=attacked,
                target_items=["item_0"],
                base_dir=tmpdir,
            )

            # Vocab must be identical
            self.assertEqual(result["clean"]["item_vocab"], result["attacked"]["item_vocab"])
            # The novel item must appear in both vocabs (shared vocab built from union)
            self.assertIn("NOVEL_ITEM_999", result["shared_vocab"])
            # Target int IDs must be identical
            self.assertEqual(
                result["clean"]["target_item_int_ids"],
                result["attacked"]["target_item_int_ids"],
            )

    def test_empty_interactions(self) -> None:
        from experiments.build_gce_gnn_dataset import build_gce_gnn_dataset

        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = build_gce_gnn_dataset(
                interactions=[],
                dataset_dir=tmpdir,
            )
            self.assertEqual(manifest["num_train_sessions"], 0)
            self.assertEqual(manifest["num_test_sessions"], 0)

    def test_sessions_too_short_filtered(self) -> None:
        from experiments.build_gce_gnn_dataset import build_gce_gnn_dataset

        # Single-event sessions should be filtered out
        interactions = [
            {"user_id": "u1", "item_id": "i1", "timestamp": 1, "source": "organic",
             "role": "organic", "session_id": "s1"},
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = build_gce_gnn_dataset(
                interactions=interactions,
                dataset_dir=tmpdir,
                config={"min_session_len": 2},
            )
            self.assertEqual(manifest["num_train_sessions"], 0)


class TestGceGnnGraphBuilder(unittest.TestCase):
    """Test the in-process graph building logic."""

    def test_build_graph_from_synthetic(self) -> None:
        from wrappers.gce_gnn_victim_wrapper import _build_graph

        interactions = _synthetic_interactions(n_users=10, n_items=15)
        from experiments.build_gce_gnn_dataset import build_gce_gnn_dataset

        with tempfile.TemporaryDirectory() as tmpdir:
            manifest = build_gce_gnn_dataset(
                interactions=interactions,
                dataset_dir=tmpdir,
            )
            num_node = manifest["num_items"]
            result = _build_graph(
                dataset_dir=tmpdir,
                gce_gnn_root="/tmp",  # not needed for in-process graph building
                num_node=num_node,
                sample_num=12,
            )

            adj_path = Path(result["adj_path"])
            num_path = Path(result["num_path"])
            self.assertTrue(adj_path.exists())
            self.assertTrue(num_path.exists())

            adj = pickle.loads(adj_path.read_bytes())
            self.assertIsInstance(adj, list)
            self.assertEqual(len(adj), num_node)


class TestGceGnnShimRuns(unittest.TestCase):
    """Test that the shim script executes correctly."""

    def setUp(self) -> None:
        try:
            import torch
        except ImportError:
            self.skipTest("PyTorch not available")
        if not GCE_GNN_ROOT.exists():
            self.skipTest("GCE-GNN repository not found at " + str(GCE_GNN_ROOT))

    def test_gce_gnn_shim_runs_on_tiny_data(self) -> None:
        from experiments.build_gce_gnn_dataset import build_gce_gnn_dataset
        from wrappers.gce_gnn_victim_wrapper import run_gce_gnn_training

        interactions = _synthetic_interactions(n_users=10, n_items=20, events_per_session=4)

        with tempfile.TemporaryDirectory() as tmpdir:
            dataset_dir = Path(tmpdir) / "dataset"
            manifest = build_gce_gnn_dataset(
                interactions=interactions,
                target_items=["item_0"],
                dataset_dir=str(dataset_dir),
            )

            result = run_gce_gnn_training(
                dataset_dir=str(dataset_dir),
                gce_gnn_root=str(GCE_GNN_ROOT),
                num_node=manifest["num_items"],
                target_item_int_ids=manifest["target_item_int_ids"],
                config={
                    "gce_gnn_epoch": 2,
                    "gce_gnn_batch_size": 16,
                    "gce_gnn_patience": 2,
                },
                output_dir=Path(tmpdir) / "output",
            )

            self.assertEqual(result["returncode"], 0, f"Shim failed:\n{result['stderr']}")
            self.assertIn("metrics", result)
            self.assertGreater(result["metrics"]["best_recall_20"], -1)
            self.assertTrue(Path(result["predictions_path"]).exists())


class TestGceGnnCleanVsAttacked(unittest.TestCase):
    """End-to-end test: clean vs attacked evaluation with tiny synthetic data."""

    def setUp(self) -> None:
        try:
            import torch
        except ImportError:
            self.skipTest("PyTorch not available")
        if not GCE_GNN_ROOT.exists():
            self.skipTest("GCE-GNN repository not found at " + str(GCE_GNN_ROOT))

    def test_gce_gnn_evaluate_clean_vs_attacked(self) -> None:
        from experiments.build_gce_gnn_dataset import build_gce_gnn_dataset_pair
        from wrappers.gce_gnn_victim_wrapper import evaluate_gce_gnn_clean_vs_attacked

        clean = _synthetic_interactions(n_users=10, n_items=20, events_per_session=4)
        attacked = _synthetic_attacked_interactions(clean, target_item="item_0", n_sybil=3)

        with tempfile.TemporaryDirectory() as tmpdir:
            pair = build_gce_gnn_dataset_pair(
                clean_interactions=clean,
                attacked_interactions=attacked,
                target_items=["item_0"],
                base_dir=Path(tmpdir) / "datasets",
            )

            # Verify frozen test split before training
            self.assertEqual(
                pair["clean"]["num_test_sessions"],
                pair["attacked"]["num_test_sessions"],
            )
            self.assertEqual(
                pair["clean"]["test_session_keys"],
                pair["attacked"]["test_session_keys"],
            )

            result = evaluate_gce_gnn_clean_vs_attacked(
                clean_dataset_dir=pair["clean"]["dataset_dir"],
                attacked_dataset_dir=pair["attacked"]["dataset_dir"],
                gce_gnn_root=str(GCE_GNN_ROOT),
                num_node=pair["num_items"],
                target_item_int_ids=pair["clean"]["target_item_int_ids"],
                config={
                    "gce_gnn_epoch": 2,
                    "gce_gnn_batch_size": 16,
                    "gce_gnn_patience": 2,
                },
                output_base_dir=Path(tmpdir) / "eval_output",
            )

            self.assertIn("clean", result)
            self.assertIn("attacked", result)
            self.assertIn("delta", result)
            self.assertEqual(result["victim_runtime"], "gce_gnn")

            # Check clean metrics structure
            self.assertIn("overall_recall_at_20", result["clean"])
            self.assertIn("overall_mrr_at_20", result["clean"])

            # Check delta keys exist
            self.assertIn("delta_overall_recall_at_20", result["delta"])
            self.assertIn("delta_overall_mrr_at_20", result["delta"])

            # Training should have succeeded
            self.assertEqual(result["clean_training_result"]["returncode"], 0)
            self.assertEqual(result["attacked_training_result"]["returncode"], 0)

            # victim_seed must be present and consistent
            self.assertIn("victim_seed", result)
            self.assertEqual(result["victim_seed"], 2020)  # default

            # target_test_case_counts must be present and consistent
            self.assertIn("target_test_case_counts", result)
            self.assertIsInstance(result["target_test_case_counts"], dict)

            # Under frozen test split, clean and attacked n_sessions per target
            # must be identical (enforced by the wrapper's ValueError assertion).
            # If we got here without error, the assertion passed.
            for tid_str, count in result["target_test_case_counts"].items():
                self.assertIsInstance(count, int)
                self.assertGreaterEqual(count, 0)


class TestCleanIdentityBaseline(unittest.TestCase):
    """Verify that skip_attacked_training produces exact identity baseline."""

    def test_skip_attacked_training_all_deltas_zero(self) -> None:
        """When skip_attacked_training=True, all delta_* must be exactly 0."""
        from unittest.mock import patch

        fake_metrics = {
            "best_recall_20": 42.5,
            "best_mrr_20": 12.3,
            "target_metrics": {
                "7": {"hr_at_10": 0.2, "hr_at_20": 0.4, "mrr_at_20": 0.1,
                       "ndcg_at_10": 0.15, "n_sessions": 5},
            },
            "total_epochs": 10,
        }
        fake_training_result = {
            "metrics": fake_metrics,
            "predictions_path": "/tmp/fake_pred.pkl",
            "output_dir": "/tmp/fake_output",
            "returncode": 0,
            "stdout": "",
            "stderr": "",
            "victim_seed": 2020,
        }

        from wrappers.gce_gnn_victim_wrapper import evaluate_gce_gnn_clean_vs_attacked

        with patch("wrappers.gce_gnn_victim_wrapper.run_gce_gnn_training",
                    return_value=fake_training_result) as mock_train:
            result = evaluate_gce_gnn_clean_vs_attacked(
                clean_dataset_dir="/tmp/fake_clean",
                attacked_dataset_dir="/tmp/fake_attacked",
                gce_gnn_root="/tmp/fake_root",
                num_node=100,
                target_item_int_ids=[7],
                config={"gce_gnn_seed": 2020},
                output_base_dir="/tmp/fake_eval",
                skip_attacked_training=True,
            )

            # Training should be called exactly ONCE (clean only)
            mock_train.assert_called_once()

        # All delta values must be exactly 0
        for key, val in result["delta"].items():
            self.assertEqual(val, 0, f"{key} should be 0 for clean identity baseline, got {val}")

        # attacked_* must equal clean_*
        for key in result["clean"]:
            self.assertEqual(
                result["clean"][key], result["attacked"][key],
                f"clean[{key}]={result['clean'][key]} != attacked[{key}]={result['attacked'][key]}",
            )

    def test_skip_attacked_false_calls_training_twice(self) -> None:
        """When skip_attacked_training=False (default), both runs execute."""
        from unittest.mock import patch, call

        fake_result = {
            "metrics": {"best_recall_20": 10.0, "best_mrr_20": 5.0, "total_epochs": 5},
            "predictions_path": "/tmp/p.pkl",
            "output_dir": "/tmp/o",
            "returncode": 0,
            "stdout": "",
            "stderr": "",
            "victim_seed": 2020,
        }

        from wrappers.gce_gnn_victim_wrapper import evaluate_gce_gnn_clean_vs_attacked

        with patch("wrappers.gce_gnn_victim_wrapper.run_gce_gnn_training",
                    return_value=fake_result) as mock_train:
            evaluate_gce_gnn_clean_vs_attacked(
                clean_dataset_dir="/tmp/c",
                attacked_dataset_dir="/tmp/a",
                gce_gnn_root="/tmp/r",
                num_node=50,
                config={"gce_gnn_seed": 2020},
                output_base_dir="/tmp/e",
                skip_attacked_training=False,
            )

            # Training should be called exactly TWICE (clean + attacked)
            self.assertEqual(mock_train.call_count, 2)

    def test_aggregate_clean_method_zero_deltas(self) -> None:
        """_aggregate_gce_gnn_method on clean-identity data produces zero deltas."""
        from wrappers.baseline_attack_wrapper import _aggregate_gce_gnn_method

        # Simulate clean identity results (attacked == clean)
        target_result = {
            "target_spec": {"item_id": "item_0"},
            "gce_gnn_clean": {
                "overall_recall_at_20": 40.0,
                "overall_mrr_at_20": 10.0,
                "target_hr_at_10": 0.2,
                "target_hr_at_20": 0.4,
                "target_mrr_at_20": 0.1,
                "target_ndcg_at_10": 0.15,
                "target_test_case_count": 5,
            },
            "gce_gnn_attacked": {
                "overall_recall_at_20": 40.0,
                "overall_mrr_at_20": 10.0,
                "target_hr_at_10": 0.2,
                "target_hr_at_20": 0.4,
                "target_mrr_at_20": 0.1,
                "target_ndcg_at_10": 0.15,
                "target_test_case_count": 5,
            },
            "gce_gnn_delta": {
                "delta_overall_recall_at_20": 0.0,
                "delta_overall_mrr_at_20": 0.0,
                "delta_target_hr_at_10": 0.0,
                "delta_target_hr_at_20": 0.0,
                "delta_target_mrr_at_20": 0.0,
                "delta_target_ndcg_at_10": 0.0,
            },
            "target_test_case_counts": {"7": 5},
            "injected_count": 0,
            "num_node": 100,
            "victim_seed": 2020,
        }

        seed_results = [{"attack_seed": 0, "target_results": [target_result]}]
        summary = _aggregate_gce_gnn_method(
            method_key="clean",
            seed_results=seed_results,
            budget_point=0,
            victim_seed=2020,
        )

        # All delta fields in summary must be 0
        for key, val in summary["summary"].items():
            if key.startswith("delta_"):
                self.assertEqual(val, 0.0, f"summary[{key}] should be 0.0, got {val}")

        # attacked_* must equal clean_*
        s = summary["summary"]
        self.assertEqual(s["clean_recall_at_20"], s["attacked_recall_at_20"])
        self.assertEqual(s["clean_mrr_at_20"], s["attacked_mrr_at_20"])
        self.assertEqual(s["clean_target_hr_at_10"], s["attacked_target_hr_at_10"])
        self.assertEqual(s["clean_target_hr_at_20"], s["attacked_target_hr_at_20"])
        self.assertEqual(s["clean_target_mrr_at_20"], s["attacked_target_mrr_at_20"])
        self.assertEqual(s["clean_target_ndcg_at_10"], s["attacked_target_ndcg_at_10"])


if __name__ == "__main__":
    unittest.main()
