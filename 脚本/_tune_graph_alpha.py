"""一次 reranker、离线扫 GraphRAG alpha / 图扩展候选。

    python 脚本/_tune_graph_alpha.py

流程：
1. 47 题各取 RRF top-20 候选；
2. 所有 (query, text) 一次性 batch rerank（避免每个 alpha 重跑模型）；
3. 对 alpha 网格重排，算 top-1/top-5/MRR；
4. 再从 seed 的 NEXT/CITES 邻居扩展候选，补 rerank 后再算一遍。
"""
from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from rag_core.graph_rerank import GraphRanker  # noqa: E402
from rag_core.models import Filters  # noqa: E402
from rag_core.retriever import OUTPUT_FIELDS, Retriever  # noqa: E402


def to_filters(f):
    if not f:
        return None
    if isinstance(f, dict):
        return Filters(**f)
    m = re.search(r'domain\s*==\s*"([^"]+)"', str(f))
    if m:
        return Filters(domain=m.group(1))
    m = re.search(r'status\s*==\s*"([^"]+)"', str(f))
    if m:
        return Filters(status=m.group(1))
    m = re.search(r'org\s*==\s*"([^"]+)"', str(f))
    if m:
        return Filters(org=m.group(1))
    raise ValueError(f)


def metrics(rows, key):
    n = len(rows)
    t1 = tk = 0
    mrr = 0.0
    for r in rows:
        ids = [h["clause_id"] for h in r[key]]
        rank = next((i + 1 for i, cid in enumerate(ids) if cid in set(r["expect"])), None)
        if rank == 1:
            t1 += 1
        if rank:
            tk += 1
            mrr += 1.0 / rank
    return {"top1": t1 / n, "top5": tk / n, "mrr": mrr / n}


def main() -> int:
    qs = [json.loads(l) for l in open(
        os.path.join(ROOT, "产出", "评估集", "50题.jsonl"), encoding="utf-8") if l.strip()]
    qs = [q for q in qs if q.get("expect")]
    r = Retriever()
    r._load_reranker()
    ranker = GraphRanker()

    rows = []
    pairs = []
    for q in qs:
        f = to_filters(q.get("filter"))
        qv = r._encode_query(q["question"])
        vec = r._vector_search(qv, f.to_milvus_expr() if f else None, 20)
        bm = r._bm25_search(q["question"], f.to_milvus_expr() if f else None, 20)
        fused = r._rrf_fusion(vec, bm, 20)
        row = {"qid": q["qid"], "expect": q["expect"], "hits": fused}
        rows.append(row)
        pairs.extend((q["question"], h.get("text") or "") for h in fused)

    print(f"batch rerank {len(pairs)} pairs …")
    scores = r._reranker.predict(pairs, batch_size=16, show_progress_bar=False)
    k = 0
    for row in rows:
        for h in row["hits"]:
            h["score"] = float(scores[k])
            k += 1

    print("\n== alpha grid（未扩展） ==")
    grid = [0.0, 0.02, 0.03, 0.05, 0.08, 0.1, 0.15]
    results = {}
    for a in grid:
        for row in rows:
            hits = [dict(h) for h in row["hits"]]
            row["ranked"] = ranker.rerank(hits, 5, alpha=a)
        m = metrics(rows, "ranked")
        results[str(a)] = m
        print(f"alpha={a:<4} top1={m['top1']:.1%} top5={m['top5']:.1%} MRR={m['mrr']:.3f}")

    # 图扩展：seed 1 跳邻居里不在原候选的，补抓 Milvus 文本再 rerank
    print("\n== graph expansion ==")
    extra_pairs = []
    for row in rows:
        extra = ranker.expand(row["hits"], max_extra=10)
        row["extra_ids"] = extra
        got = []
        for cid in extra:
            try:
                got.append(r.get_clause(cid))
            except Exception:  # noqa: BLE001
                pass
        row["extra_hits"] = got
        extra_pairs.extend((row["qid"], h.get("text") or "") for h in got)
    # 用 qid 找回 question
    qmap = {q["qid"]: q["question"] for q in qs}
    extra_scores = r._reranker.predict(
        [(qmap[qid], text) for qid, text in extra_pairs], batch_size=16,
        show_progress_bar=False) if extra_pairs else []
    idx = 0
    for row in rows:
        for h in row["extra_hits"]:
            h["score"] = float(extra_scores[idx])
            idx += 1

    for a in grid:
        for row in rows:
            hits = [dict(h) for h in row["hits"] + row["extra_hits"]]
            row["ranked_exp"] = ranker.rerank(hits, 5, alpha=a)
        m = metrics(rows, "ranked_exp")
        results[f"exp_{a}"] = {**m, "extra": sum(len(x["extra_hits"]) for x in rows)}
        print(f"alpha={a:<4} exp top1={m['top1']:.1%} top5={m['top5']:.1%} MRR={m['mrr']:.3f}")

    out = os.path.join(ROOT, "产出", "评估集", "结果_alpha_grid.json")
    json.dump(results, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n写入 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
