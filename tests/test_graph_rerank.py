"""GraphRAG rerank 的单测（需要 kg/out/serving；没有产物时自动跳过）。"""
from __future__ import annotations

import os
import unittest

from rag_core.graph_rerank import GraphRanker

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVING = os.path.join(ROOT, "kg", "out", "serving")


@unittest.skipUnless(os.path.isfile(os.path.join(SERVING, "embeddings.npz")),
                     "serving/embeddings.npz 不存在，跳过 GraphRAG 单测")
class GraphRerankTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = GraphRanker(SERVING)

    def test_index_matches_embeddings(self):
        self.assertEqual(len(self.r.ids), 8352)
        self.assertEqual(self.r.vec.shape, (8352, 256))

    def test_rerank_adds_graph_features_and_keeps_candidates(self):
        ids = [cid[2:] for cid in self.r.ids[:5]]
        hits = [{"clause_id": cid, "score": 1.0 - i * 0.1, "text": "x"}
                for i, cid in enumerate(ids)]
        out = self.r.rerank(hits, 5)
        self.assertEqual(len(out), 5)
        self.assertEqual({h["clause_id"] for h in out}, set(ids))
        for h in out:
            self.assertIn("graph", h)
            self.assertIn("cos", h["graph"])
            self.assertIn("prox", h["graph"])
            self.assertGreaterEqual(h["graph"]["cos"], 0.0)
            self.assertLessEqual(h["graph"]["cos"], 1.0)

    def test_no_candidates_returns_empty(self):
        self.assertEqual(self.r.rerank([], 5), [])
