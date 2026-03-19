"""Tests for the staged GLoCIM victim wrapper."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from adapters.glocim.wrappers.glocim_chain_wrapper import build_glocim_chain_bundle
from adapters.glocim.wrappers.glocim_graph_wrapper import build_glocim_graph_bundle
from adapters.glocim.wrappers.glocim_victim_wrapper import rank_candidates_with_glocim_victim


class GLoCIMVictimWrapperTest(unittest.TestCase):
    """Verify the proxy victim ranking stays callable and explicit."""

    def test_proxy_ranking_prefers_multi_supported_first_hop_candidate(self) -> None:
        neighbor_dict = {
            1: [3, 4],
            2: [4, 5],
            3: [6],
            4: [7],
            5: [8],
        }
        trimmed_neighbors = {
            1: [3, 4, 0],
            2: [4, 5, 0],
            3: [6, 0, 0],
            4: [7, 0, 0],
            5: [8, 0, 0],
        }

        graph_bundle = build_glocim_graph_bundle(
            click_history_ids=[1, 2],
            neighbor_dict=neighbor_dict,
            k_hops=2,
            num_neighbors=2,
        )
        chain_bundle = build_glocim_chain_bundle(
            click_history_ids=[1, 2],
            trimmed_neighbors_dict=trimmed_neighbors,
            long_chain_len=3,
        )

        result = rank_candidates_with_glocim_victim(
            click_history_ids=[1, 2],
            candidate_ids=[4, 5, 7, 8],
            neighbor_dict=neighbor_dict,
            trimmed_neighbors_dict=trimmed_neighbors,
            graph_bundle=graph_bundle,
            chain_bundle=chain_bundle,
            scoring_mode="auto",
        )

        self.assertEqual(result["execution_mode"], "proxy_graph_overlap")
        self.assertEqual(result["ranked_candidates"][0], 4)
        self.assertEqual(result["candidate_scores"][0]["candidate_id"], 4)
        self.assertGreater(result["candidate_scores"][0]["score"], result["candidate_scores"][1]["score"])


if __name__ == "__main__":
    unittest.main()
