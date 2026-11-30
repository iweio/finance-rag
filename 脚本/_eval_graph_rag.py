"""50 题检索评测：走 rag_core.Retriever（向量+BM25+RRF+rerank[+GraphRAG]）。

    python 脚本/_eval_graph_rag.py
    ENABLE_GRAPH_RERANK=0 python 脚本/_eval_graph_rag.py   # baseline

与 _eval_retrieval.py 的区别：那个只测 Milvus 向量一路；这个测真实 chat/search
用的混合检索，可用来判断 GraphRAG rerank 是否真的提升 top-1/MRR。

只统计 fact/filter（有 expect 的题），abstain 不计入。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from rag_core.models import Filters  # noqa: E402
from rag_core.retriever import Retriever  # noqa: E402


def to_filters(f) -> Filters | None:
    """50题.jsonl 的 filter 是 Milvus 表达式字符串（Q41-Q46）。"""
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
    raise ValueError(f"无法解析 filter: {f!r}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--out", default=os.path.join(ROOT, "产出", "评估集", "结果_graph_rag.json"))
    args = ap.parse_args()

    qs = [json.loads(l) for l in open(
        os.path.join(ROOT, "产出", "评估集", "50题.jsonl"), encoding="utf-8") if l.strip()]
    scored = [q for q in qs if q.get("expect")]
    retriever = Retriever()
    mode = os.environ.get("ENABLE_GRAPH_RERANK", "1")
    print(f"GraphRAG={mode}  计入 {len(scored)} 题 / 共 {len(qs)} 题，k={args.k}")

    rows = []
    top1 = topk = 0
    mrr = 0.0
    for i, q in enumerate(scored, 1):
        f = q.get("filter")
        filters = to_filters(f)
        hits = retriever.retrieve(q["question"], filters, top_k=args.k)
        ids = [h.clause_id for h in hits]
        rank = next((j + 1 for j, cid in enumerate(ids) if cid in set(q["expect"])), None)
        if rank == 1:
            top1 += 1
        if rank is not None:
            topk += 1
            mrr += 1.0 / rank
        rows.append({"qid": q["qid"], "type": q.get("type"), "rank": rank,
                     "hits": ids, "expect": q["expect"]})
        print(f"  {i:02d}/{len(scored)} {q['qid']} rank={rank}")

    n = len(scored)
    result = {
        "graph_rerank": mode,
        "k": args.k,
        "n": n,
        "top1": top1 / n if n else 0,
        "topk": topk / n if n else 0,
        "mrr": mrr / n if n else 0,
        "rows": rows,
    }
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    json.dump(result, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\ntop-1 {top1}/{n} = {result['top1']:.1%}  "
          f"top-{args.k} {topk}/{n} = {result['topk']:.1%}  MRR {result['mrr']:.3f}")
    print(f"明细：{args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
