"""Tests for the staged GLoCIM chain wrapper."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from adapters.glocim.wrappers.glocim_chain_wrapper import build_glocim_chain_bundle


class GLoCIMChainWrapperTest(unittest.TestCase):
    """Verify long-chain selection stays explicit and deterministic."""

    def test_first_mode_uses_first_available_neighbor_per_step(self) -> None:
        trimmed_neighbors = {
            1: [3, 4, 0],
            2: [4, 6, 0],
            3: [5, 0, 0],
            4: [7, 0, 0],
        }

        bundle = build_glocim_chain_bundle(
            click_history_ids=[1, 2],
            trimmed_neighbors_dict=trimmed_neighbors,
            long_chain_len=3,
        )

        self.assertEqual(bundle["chain_sequences"][0]["chain_ids"], [1, 3, 5])
        self.assertEqual(bundle["chain_sequences"][1]["chain_ids"], [2, 4, 7])

    def test_score_mode_overrides_first_neighbor_when_scores_exist(self) -> None:
        trimmed_neighbors = {
            1: [3, 4, 0],
            4: [7, 8, 0],
        }
        scores = {
            (1, 3): 1.0,
            (1, 4): 10.0,
            (4, 7): 0.5,
            (4, 8): 5.0,
        }

        bundle = build_glocim_chain_bundle(
            click_history_ids=[1],
            trimmed_neighbors_dict=trimmed_neighbors,
            long_chain_len=3,
            selection_mode="score",
            neighbor_score_lookup=scores,
        )

        self.assertEqual(bundle["chain_sequences"][0]["chain_ids"], [1, 4, 8])
        self.assertEqual(bundle["chain_sequences"][0]["selection_trace"][0]["selection_mode"], "score")


if __name__ == "__main__":
    unittest.main()
