"""语义缓存 / 版本审计 / 使用统计 的回归测试。

- 缓存：纯函数 + 命中/未命中，不依赖 DB / Milvus。
- /version、/stats：走 conftest 的 mock app（SQLite），验证端到端形状。
"""
from __future__ import annotations

import uuid

import numpy as np

from rag_core.cache import SemanticCache, normalize_question


def test_normalize_question_ignores_punct_and_space():
    assert normalize_question("资本充足率是多少？") == normalize_question(" 资本充足率 是多少 ")


def test_cache_exact_hit():
    cache = SemanticCache()
    cache.clear()
    cache.put("资本充足率是多少？", None, None, "不得低于 10.5%", [{"clause_id": "X"}], 0.9)
    hit = cache.get("资本充足率是多少", None, None)  # 仅标点/空白不同
    assert hit is not None
    assert hit.answer == "不得低于 10.5%"
    assert cache.stats()["hits"] == 1


def test_cache_semantic_hit():
    cache = SemanticCache()
    cache.semantic = True
    cache.sim_threshold = 0.9
    cache.clear()
    vec = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    cache.put("问题甲", None, vec, "答案甲", [], 0.5)
    hit = cache.get("问题乙", None, np.array([0.99, 0.01, 0.0], dtype=np.float32))
    assert hit is not None and hit.answer == "答案甲"


def test_cache_miss_and_disabled():
    cache = SemanticCache()
    cache.clear()
    vec = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    cache.put("问题甲", None, vec, "答案甲", [], 0.5)
    # 正交向量 → 语义不命中；问题也不同 → 精确不命中
    assert cache.get("完全不同", None, np.array([0.0, 1.0, 0.0], dtype=np.float32)) is None
    cache.enabled = False
    assert cache.get("问题甲", None, vec) is None


def test_version_endpoint(client):
    resp = client.get("/api/v1/version")
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["summary"]["total"] > 0
    assert "validity" in data["summary"]
    assert isinstance(data["items"], list)


def test_stats_endpoint_after_chat(client):
    sid = f"stat_{uuid.uuid4().hex[:8]}"
    with client.stream("POST", "/api/v1/chat",
                       json={"question": "商业银行资本充足率要求", "session_id": sid}) as resp:
        assert resp.status_code == 200
        for _ in resp.iter_text():
            pass

    resp = client.get("/api/v1/stats")
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["audit"]["chat_total"] >= 1
    assert "cache" in data
    assert "version" in data
    assert isinstance(data["top_questions"], list)
