"""检索分段计时：定位 2.7s 花在哪一步。只打印，不写文件（产出目录只读）。"""
from __future__ import annotations

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

Q = "商业银行资本充足率的最低监管要求是多少"


def main() -> int:
    from rag_core.retriever import Retriever

    r = Retriever()
    r._connect_milvus()
    r._build_bm25()
    r._load_embed_model()
    r._load_reranker()

    print(f"rerank max_length={getattr(r._reranker, 'max_length', None)}")

    # 1. 编码
    t0 = time.perf_counter()
    qv = r._encode_query(Q)
    print(f"encode            {(time.perf_counter()-t0)*1000:8.1f} ms")

    # 2. 向量检索
    t0 = time.perf_counter()
    vec = r._vector_search(qv, None, 50)
    print(f"vector top50      {(time.perf_counter()-t0)*1000:8.1f} ms  hits={len(vec)}")

    # 3. BM25
    t0 = time.perf_counter()
    bm = r._bm25_search(Q, None, 50)
    print(f"bm25 top50        {(time.perf_counter()-t0)*1000:8.1f} ms  hits={len(bm)}")

    # 4. RRF
    t0 = time.perf_counter()
    fused = r._rrf_fusion(vec, bm, 50)
    print(f"rrf               {(time.perf_counter()-t0)*1000:8.1f} ms  hits={len(fused)}")

    pairs = [(Q, h.get("text") or "") for h in fused]

    # 5. rerank 全量（当前配置）
    for limit in (50, 20):
        sub = pairs[:limit]
        t0 = time.perf_counter()
        r._reranker.predict(sub, show_progress_bar=False)
        print(f"rerank {len(sub):>2} pairs   {(time.perf_counter()-t0)*1000:8.1f} ms")

    # 6. 只有 20 条、截断 256
    old_len = getattr(r._reranker, "max_length", None)
    try:
        r._reranker.max_length = 256
        t0 = time.perf_counter()
        r._reranker.predict(pairs[:20], show_progress_bar=False)
        print(f"rerank 20 @256    {(time.perf_counter()-t0)*1000:8.1f} ms")
    finally:
        if old_len is not None:
            r._reranker.max_length = old_len

    # 7. graph rerank
    t0 = time.perf_counter()
    r._graph_rerank([dict(h) for h in fused[:20]], 10)
    print(f"graph rerank      {(time.perf_counter()-t0)*1000:8.1f} ms")

    # 8. 端到端（当前配置）
    t0 = time.perf_counter()
    hits = r.retrieve(Q, None, 10)
    print(f"retrieve e2e      {(time.perf_counter()-t0)*1000:8.1f} ms  n={len(hits)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())