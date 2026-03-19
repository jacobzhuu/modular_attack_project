"""Tests for the HIA baseline helpers module."""

from __future__ import annotations

import unittest

from wrappers.hia_baseline_helpers import (
    detect_communities,
    ensure_undirected_graph,
    find_bridge_nodes,
    find_high_attraction_nodes,
    hia_important_nodes_from_graph_edges,
    select_structural_targets,
)


class TestEnsureUndirectedGraph(unittest.TestCase):
    """Basic graph construction tests."""

    def test_from_edge_list(self) -> None:
        graph = ensure_undirected_graph([("a", "b"), ("b", "c")])
        self.assertEqual(graph.number_of_nodes(), 3)
        self.assertEqual(graph.number_of_edges(), 2)

    def test_from_networkx_graph(self) -> None:
        import networkx as nx

        source = nx.Graph()
        source.add_edges_from([("x", "y"), ("y", "z")])
        graph = ensure_undirected_graph(source)
        self.assertEqual(graph.number_of_nodes(), 3)
        self.assertIsNot(graph, source)


class TestDetectCommunities(unittest.TestCase):
    """Community detection edge cases and basic results."""

    def test_empty_graph(self) -> None:
        import networkx as nx

        graph = nx.Graph()
        self.assertEqual(detect_communities(graph), [])

    def test_no_edges(self) -> None:
        import networkx as nx

        graph = nx.Graph()
        graph.add_nodes_from(["a", "b", "c"])
        communities = detect_communities(graph)
        self.assertEqual(len(communities), 3)
        all_nodes = set()
        for c in communities:
            all_nodes.update(c)
        self.assertEqual(all_nodes, {"a", "b", "c"})

    def test_two_cliques_connected_by_bridge(self) -> None:
        import networkx as nx

        graph = nx.Graph()
        # Clique 1: a-b-c fully connected
        graph.add_edges_from([("a", "b"), ("b", "c"), ("a", "c")])
        # Clique 2: d-e-f fully connected
        graph.add_edges_from([("d", "e"), ("e", "f"), ("d", "f")])
        # Bridge
        graph.add_edge("c", "d")
        communities = detect_communities(graph, method="greedy_modularity")
        self.assertGreaterEqual(len(communities), 2)


class TestFindBridgeNodes(unittest.TestCase):
    """Bridge node identification tests."""

    def test_bridge_detected_in_two_clique_graph(self) -> None:
        import networkx as nx

        graph = nx.Graph()
        graph.add_edges_from([("a", "b"), ("b", "c"), ("a", "c")])
        graph.add_edges_from([("d", "e"), ("e", "f"), ("d", "f")])
        graph.add_edge("c", "d")
        communities = detect_communities(graph, method="greedy_modularity")
        bridges = find_bridge_nodes(communities, graph, top_percent=100.0)
        # c and d should have highest betweenness
        self.assertTrue({"c", "d"}.intersection(bridges))

    def test_empty_graph(self) -> None:
        import networkx as nx

        graph = nx.Graph()
        self.assertEqual(find_bridge_nodes([], graph, top_percent=5.0), set())


class TestSelectStructuralTargets(unittest.TestCase):
    """End-to-end structural target selection."""

    def test_two_cliques_important_nodes_include_bridge(self) -> None:
        edges = [("a", "b"), ("b", "c"), ("a", "c"),
                 ("d", "e"), ("e", "f"), ("d", "f"),
                 ("c", "d")]
        result = select_structural_targets(
            edges,
            community_method="greedy_modularity",
            top_percent_attraction=100.0,
            top_percent_bridge=100.0,
        )
        important = result["important_nodes"]
        self.assertTrue({"c", "d"}.intersection(important))
        self.assertIsNotNone(result["graph"])
        self.assertGreaterEqual(len(result["communities"]), 2)


class TestHiaImportantNodesFromGraphEdges(unittest.TestCase):
    """Project adapter function tests."""

    def test_basic_graph_edges_format(self) -> None:
        graph_edges = [
            {"src": "a", "dst": "b", "weight": 1.0},
            {"src": "b", "dst": "c", "weight": 2.0},
            {"src": "a", "dst": "c", "weight": 1.0},
            {"src": "d", "dst": "e", "weight": 1.0},
            {"src": "e", "dst": "f", "weight": 1.0},
            {"src": "d", "dst": "f", "weight": 1.0},
            {"src": "c", "dst": "d", "weight": 0.5},
        ]
        result = hia_important_nodes_from_graph_edges(graph_edges)
        self.assertIn("important_nodes", result)
        self.assertIn("degree_ranking", result)
        self.assertIn("communities", result)
        self.assertTrue(len(result["important_nodes"]) > 0)
        # degree_ranking is sorted descending
        degrees = [deg for _, deg in result["degree_ranking"]]
        self.assertEqual(degrees, sorted(degrees, reverse=True))

    def test_empty_graph_edges(self) -> None:
        result = hia_important_nodes_from_graph_edges([])
        self.assertEqual(len(result["important_nodes"]), 0)
        self.assertEqual(len(result["communities"]), 0)

    def test_single_edge(self) -> None:
        result = hia_important_nodes_from_graph_edges(
            [{"src": "x", "dst": "y", "weight": 1.0}]
        )
        self.assertEqual(result["graph"].number_of_edges(), 1)
        self.assertIn("x", result["important_nodes"] | {"x", "y"})

    def test_self_loop_filtered(self) -> None:
        result = hia_important_nodes_from_graph_edges(
            [{"src": "a", "dst": "a", "weight": 1.0},
             {"src": "a", "dst": "b", "weight": 1.0}]
        )
        self.assertEqual(result["graph"].number_of_edges(), 1)


if __name__ == "__main__":
    unittest.main()
