"""检索层回归：pymilvus hit.entity 必须逐字段取，不能 dict(entity) 丢字段。"""
from __future__ import annotations

import unittest

import numpy as np

from rag_core.retriever import Retriever


class _Entity:
    def __init__(self, data):
        self._data = data

    def get(self, key, default=None):
        return self._data.get(key, default)


class _Hit:
    def __init__(self, cid, text):
        self.id = cid
        self.entity = _Entity({"text": text, "doc_title": "测试法规"})
        self.score = 0.88


class _Collection:
    def search(self, **kwargs):
        return [[_Hit("GOV-001-A19", "第十九条 存款人有权要求偿付。")]]


class RetrieverFieldTest(unittest.TestCase):
    def test_vector_hit_keeps_output_fields(self):
        r = Retriever.__new__(Retriever)
        r._collection = _Collection()
        hits = r._vector_search(np.zeros((1, 1024), dtype=np.float32), None, 1)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["clause_id"], "GOV-001-A19")
        self.assertEqual(hits[0]["text"], "第十九条 存款人有权要求偿付。")
        self.assertEqual(hits[0]["doc_title"], "测试法规")
        self.assertAlmostEqual(hits[0]["score"], 0.88)
