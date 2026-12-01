"""混合检索：向量 + BM25 + RRF 融合 + rerank。

向量检索走 Milvus（语义匹配），BM25 走本地索引（精确匹配：文号、专有名词、法规简称）。
RRF（Reciprocal Rank Fusion）按排名倒数加权融合两个列表，无需调权重。
rerank 用 bge-reranker 对融合后的 top-N 精排到 top-k。

三条不可违反（契约/MODULE.md §8）：
1. query 必须加 QUERY_PREFIX，passage 不加。
2. normalize_embeddings=True，与 Milvus COSINE 配对。
3. search_params 必须显式写 ef=256（理由是可复现，不是更准）。
"""
from __future__ import annotations

import html
import json
import logging
import os
import re
import time
from typing import Any

import numpy as np

from rag_core.errors import RagError
from rag_core.models import Filters, ClauseBrief

logger = logging.getLogger(__name__)


def _tune_torch_threads() -> int:
    """把 torch 线程数压到合理值。

    实测（24 核容器，bge-m3 + bge-reranker，单条 512 token）：
        24 线程：编码 1764 ms / 重排 20 对 19395 ms
        16 线程：编码   51 ms / 重排 20 对   711 ms
         8 线程：编码   55 ms / 重排 20 对  1161 ms
    默认 24 路会把 CPU 推理拖慢一个数量级（线程超订、互相抢核），
    所以统一压到 12 路（留出核给并发请求），可用 TORCH_NUM_THREADS 覆盖。
    """
    try:
        import torch
    except ImportError:
        return 0
    want = int(os.environ.get("TORCH_NUM_THREADS", "0"))
    if want <= 0:
        want = max(1, min(12, os.cpu_count() or 4))
    try:
        torch.set_num_threads(want)
        logger.info("torch 线程数 = %d", want)
    except Exception as exc:  # noqa: BLE001
        logger.warning("设置 torch 线程数失败：%s", exc)
    return want


_tune_torch_threads()

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

EMBED_MODEL = os.environ.get("EMBED_MODEL", "BAAI/bge-m3")
EMBED_DIM = int(os.environ.get("EMBED_DIM", "1024"))
QUERY_PREFIX = os.environ.get("QUERY_PREFIX", "为这个句子生成表示以用于检索相关文章：")

MILVUS_HOST = os.environ.get("MILVUS_HOST", "localhost")
MILVUS_PORT = int(os.environ.get("MILVUS_PORT", "19530"))
MILVUS_COLLECTION = os.environ.get("MILVUS_COLLECTION", "finance_clause")

SEARCH_EF = 256
RERANK_TOP_N = int(os.environ.get("RERANK_TOP_N", "50"))
# search 只需要按页给结果，不必对全部候选跑 cross-encoder（CPU 约 0.7s/条）。
# 只重排前 N 条，其余保持 RRF 顺序，total/分页不受影响。
SEARCH_RERANK_N = int(os.environ.get("SEARCH_RERANK_N", "20"))
# chat 同理：最终只用 top_k=5，重排全部 50 条只是白算 40 秒。
RETRIEVE_RERANK_N = int(os.environ.get("RETRIEVE_RERANK_N", "20"))
RERANK_FINAL_K = 10
# cross-encoder 批内会按最长序列补 padding；批量 32 时被长条文拖慢一倍以上
RERANK_BATCH_SIZE = int(os.environ.get("RERANK_BATCH_SIZE", "4"))
RRF_K = 60

OUTPUT_FIELDS = [
    "clause_id", "doc_id", "doc_title", "clause_no", "chapter",
    "text", "status", "effective_date", "source_url", "clause_index",
    "org", "domain", "doc_type", "topic_tags",
    # B3：`/clause/{id}` 的元数据卡片要这 5 个字段，v1 漏了它们，
    # service 只能硬编码 None/0，前端拿到的是空文号、空公布日、fetched_at=0。
    "doc_number", "publish_date", "expire_date", "fetched_at", "chunk_type",
]


def _pick_device(env_name: str) -> str:
    """EMBED_DEVICE/RERANK_DEVICE：auto 时有 CUDA 用 CUDA，否则 CPU。"""
    want = os.environ.get(env_name, "auto").strip().lower()
    if want and want != "auto":
        return want
    try:
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


class Retriever:
    """混合检索引擎。"""

    def __init__(self) -> None:
        self._milvus = None
        self._collection = None
        self._embed_model = None
        self._bm25 = None
        self._bm25_ids: list[str] = []
        self._bm25_texts: list[str] = []
        self._bm25_meta: list[dict] = []
        self._reranker = None

    def warmup(self) -> dict[str, str]:
        """启动预热：提前加载 Milvus 连接、embedding、BM25、reranker、图排序，
        并各跑一次前向，把首次请求的模型加载与 CUDA 初始化开销挪到启动阶段。

        顺序加载而非并发：避免 sentence-transformers 首次并发加载的 meta tensor 竞态。
        任一步失败只告警不抛出——保持原来"用到才报错"的降级行为，不阻断启动。
        """
        t0 = time.perf_counter()
        report: dict[str, str] = {}

        def _step(name: str, fn) -> None:
            s = time.perf_counter()
            try:
                fn()
                report[name] = f"ok {1000 * (time.perf_counter() - s):.0f}ms"
            except Exception as exc:  # noqa: BLE001
                report[name] = f"fail: {exc}"
                logger.warning("预热 %s 失败（保留懒加载）：%s", name, exc)

        def _warm_graph() -> None:
            from rag_core.graph_rerank import get_ranker
            get_ranker()

        _step("milvus", self._connect_milvus)
        _step("embedding", lambda: self._encode_query("预热"))
        _step("bm25", self._build_bm25)
        _step("reranker", lambda: self._rerank(
            "预热查询", [{"clause_id": "_warmup", "text": "预热条文"}], 1))
        _step("graph_rerank", _warm_graph)

        logger.info("检索预热完成 %.1fs %s", time.perf_counter() - t0, report)
        return report

    def _connect_milvus(self) -> None:
        if self._collection is not None:
            return
        try:
            from pymilvus import Collection, connections
            connections.connect(alias="default", host=MILVUS_HOST, port=MILVUS_PORT)
            self._collection = Collection(MILVUS_COLLECTION)
            self._collection.load()
        except Exception as e:
            raise RagError("RETRIEVE_FAILED", f"Milvus 连接失败: {e}") from e

    def _load_embed_model(self) -> None:
        if self._embed_model is not None:
            return
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError:
            raise RagError("RETRIEVE_FAILED",
                           "缺 sentence-transformers。pip install sentence-transformers")
        device = _pick_device("EMBED_DEVICE")
        self._embed_model = SentenceTransformer(EMBED_MODEL, device=device)
        logger.info("embedding 模型就绪：%s device=%s", EMBED_MODEL, device)

    def _load_reranker(self) -> None:
        if self._reranker is not None:
            return
        try:
            from sentence_transformers import CrossEncoder
        except ImportError:
            raise RagError("RETRIEVE_FAILED",
                           "缺 sentence-transformers。pip install sentence-transformers")
        model_name = os.environ.get("RERANK_MODEL", "BAAI/bge-reranker-v2-m3")
        # 该模型 tokenizer 上限 8192，不设 max_length 时会把长条文整段编码，
        # CPU 上单条约 0.8s；截到 512 token 是 bge reranker 的常规用法。
        max_length = int(os.environ.get("RERANK_MAX_LENGTH", "512"))
        device = _pick_device("RERANK_DEVICE")
        self._reranker = CrossEncoder(model_name, device=device, max_length=max_length)
        logger.info("rerank 模型就绪：%s device=%s", model_name, device)

    def _build_bm25(self) -> None:
        if self._bm25 is not None:
            return
        try:
            from rank_bm25 import BM25Okapi
        except ImportError:
            raise RagError("RETRIEVE_FAILED",
                           "缺 rank_bm25。pip install rank-bm25")

        import jieba
        chunks_dir = os.path.join(ROOT, "产出", "chunks")
        if not os.path.isdir(chunks_dir):
            raise RagError("RETRIEVE_FAILED", "产出/chunks 不存在，先跑 pipeline.py --all")

        texts: list[str] = []
        ids: list[str] = []
        meta: list[dict] = []
        for fp in sorted(os.listdir(chunks_dir)):
            if not fp.endswith(".jsonl"):
                continue
            with open(os.path.join(chunks_dir, fp), encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    row = json.loads(line)
                    texts.append(row.get("embed_text", "") or row.get("text", ""))
                    ids.append(row["clause_id"])
                    meta.append({
                        "doc_id": row.get("doc_id", ""),
                        "doc_title": row.get("doc_title", ""),
                        "clause_no": row.get("clause_no", ""),
                        "clause_index": row.get("clause_index", 0),
                        "chapter": row.get("chapter"),
                        "text": row.get("text", ""),
                        "is_short": row.get("is_short", False),
                    })

        tokenized = [list(jieba.cut(t)) for t in texts]
        self._bm25 = BM25Okapi(tokenized)
        self._bm25_ids = ids
        self._bm25_texts = texts
        self._bm25_meta = meta

    def _encode_query(self, question: str) -> np.ndarray:
        self._load_embed_model()
        vec = self._embed_model.encode(
            QUERY_PREFIX + question,
            normalize_embeddings=True,
        )
        return vec.astype(np.float32).reshape(1, -1)

    def encode_query(self, question: str) -> np.ndarray:
        """对外暴露查询向量化（语义缓存要用同一份向量，避免重复编码）。"""
        return self._encode_query(question)

    def _vector_search(
        self, query_vec: np.ndarray, expr: str | None, top_k: int,
    ) -> list[dict]:
        self._connect_milvus()
        try:
            results = self._collection.search(
                data=query_vec,
                anns_field="embedding",
                param={"metric_type": "COSINE", "params": {"ef": SEARCH_EF}},
                limit=top_k,
                expr=expr,
                output_fields=OUTPUT_FIELDS,
            )
        except Exception as e:
            raise RagError("RETRIEVE_FAILED", f"Milvus 查询失败: {e}") from e

        hits = []
        for hit_list in results:
            for hit in hit_list:
                # pymilvus 2.5 的 hit.entity 是 Entity；dict(entity) 只给主键，
                # 必须逐字段 get，否则 text/status/doc_title 全丢，rerank 拿空文本。
                row = {f: hit.entity.get(f) for f in OUTPUT_FIELDS}
                if not row.get("clause_id"):
                    row["clause_id"] = hit.id
                row["score"] = hit.score
                hits.append(row)
        return hits

    def _bm25_search(
        self, keyword: str, expr_filter: str | None, top_k: int,
    ) -> list[dict]:
        self._build_bm25()
        import jieba
        tokens = list(jieba.cut(keyword))
        scores = self._bm25.get_scores(tokens)

        filter_set = None
        if expr_filter:
            filter_set = self._apply_filter(expr_filter)

        indexed = [(i, scores[i]) for i in range(len(scores))]
        if filter_set is not None:
            indexed = [(i, s) for i, s in indexed if i in filter_set]
        indexed.sort(key=lambda x: -x[1])

        hits = []
        for i, score in indexed[:top_k]:
            m = self._bm25_meta[i]
            hits.append({
                "clause_id": self._bm25_ids[i],
                "doc_id": m["doc_id"],
                "doc_title": m["doc_title"],
                "clause_no": m["clause_no"],
                "clause_index": m["clause_index"],
                "chapter": m["chapter"],
                "text": m["text"],
                "score": float(score),
                "status": "",
                "effective_date": None,
                "source_url": None,
                "org": "",
                "domain": "",
                "doc_type": "",
            })
        return hits

    def _apply_filter(self, expr: str | None) -> set[int] | None:
        if not expr:
            return None
        self._connect_milvus()
        try:
            results = self._collection.query(
                expr=expr,
                output_fields=["clause_id"],
            )
            return {r["clause_id"] for r in results}
        except Exception:
            return None

    def _rrf_fusion(
        self, vec_hits: list[dict], bm25_hits: list[dict], top_k: int,
    ) -> list[dict]:
        score_map: dict[str, float] = {}
        hit_map: dict[str, dict] = {}

        for rank, hit in enumerate(vec_hits):
            cid = hit["clause_id"]
            score_map[cid] = score_map.get(cid, 0.0) + 1.0 / (RRF_K + rank + 1)
            hit_map[cid] = hit

        for rank, hit in enumerate(bm25_hits):
            cid = hit["clause_id"]
            score_map[cid] = score_map.get(cid, 0.0) + 1.0 / (RRF_K + rank + 1)
            if cid not in hit_map:
                hit_map[cid] = hit

        sorted_ids = sorted(score_map, key=lambda x: -score_map[x])
        fused = []
        for cid in sorted_ids[:top_k]:
            h = dict(hit_map[cid])
            h["score"] = score_map[cid]
            fused.append(h)
        return fused

    def _rerank(self, question: str, hits: list[dict], top_k: int) -> list[dict]:
        if not hits:
            return []
        self._load_reranker()
        pairs = [(question, h.get("text", "")) for h in hits]
        # 按文本长度排序后小批推理：CrossEncoder 一个 batch 会把短文本补齐到批内最长，
        # 混排时 padding 浪费极大。实测 20 条真实条文（平均 166 字、最长 518 字）：
        #   原始顺序 batch=4 → 3828 ms；按长度排序 batch=2 → 2486 ms。
        order = sorted(range(len(pairs)), key=lambda i: len(pairs[i][1]))
        ordered = [pairs[i] for i in order]
        try:
            raw = self._reranker.predict(
                ordered, show_progress_bar=False, batch_size=RERANK_BATCH_SIZE,
            )
            scores = [None] * len(pairs)
            for pos, src in enumerate(order):
                scores[src] = raw[pos]
        except Exception as e:
            raise RagError("RETRIEVE_FAILED", f"Rerank 失败: {e}") from e

        for h, s in zip(hits, scores):
            h["score"] = float(s)
        hits.sort(key=lambda x: -x["score"])
        return hits[:top_k]

    @staticmethod
    def _hit_to_brief(hit: dict) -> ClauseBrief:
        text = hit.get("text", "")
        snippet = text[:200] + "..." if len(text) > 200 else text
        return ClauseBrief(
            clause_id=hit["clause_id"],
            doc_id=hit.get("doc_id", ""),
            doc_title=hit.get("doc_title", ""),
            clause_no=hit.get("clause_no", ""),
            clause_index=hit.get("clause_index", 0),
            chapter=hit.get("chapter"),
            snippet=snippet,
            score=hit.get("score", 0.0),
            status=hit.get("status", ""),
            effective_date=hit.get("effective_date"),
            source_url=hit.get("source_url"),
        )

    @staticmethod
    def _make_highlight(text: str, keyword: str) -> str:
        escaped_text = html.escape(text)
        escaped_kw = html.escape(keyword)
        pattern = re.compile(re.escape(escaped_kw), re.IGNORECASE)
        return pattern.sub(f"<em>{escaped_kw}</em>", escaped_text)

    def _graph_expand(self, question: str, hits: list[dict]) -> list[dict]:
        """可选：从 seed 的 1 跳子图补候选，再 rerank（默认关，实测无额外增益）。"""
        if os.environ.get("ENABLE_GRAPH_EXPAND", "0").lower() in ("0", "false", "no", "off"):
            return hits
        try:
            from rag_core.graph_rerank import get_ranker
            ranker = get_ranker()
            if ranker is None:
                return hits
            extra_ids = ranker.expand(hits, max_extra=int(os.environ.get("GRAPH_EXPAND_K", "10")))
            if not extra_ids:
                return hits
            seen = {h["clause_id"] for h in hits}
            extra = []
            for cid in extra_ids:
                if cid in seen:
                    continue
                try:
                    extra.append(self.get_clause(cid))
                except RagError:
                    continue
            if not extra:
                return hits
            extra = self._rerank(question, extra, len(extra))
            return hits + extra
        except Exception as exc:  # noqa: BLE001
            logger.warning("GraphRAG 扩展降级：%s", exc)
            return hits

    def _graph_rerank(self, hits: list[dict], top_n: int) -> list[dict]:
        """GraphRAG 重排：HGT 向量 + 图邻近度；缺产物时静默降级。"""
        if not hits:
            return []
        try:
            from rag_core.graph_rerank import get_ranker
            ranker = get_ranker()
            if ranker is None:
                return hits[:top_n]
            return ranker.rerank(hits, top_n)
        except Exception as exc:  # noqa: BLE001
            logger.warning("GraphRAG rerank 降级：%s", exc)
            return hits[:top_n]

    def retrieve(
        self, question: str, filters: Filters | None, top_k: int = 10,
        query_vec: np.ndarray | None = None,
    ) -> list[ClauseBrief]:
        expr = filters.to_milvus_expr() if filters else None
        # 语义缓存已算过查询向量就别再编码一次；未传则照常编码。
        if query_vec is None:
            query_vec = self._encode_query(question)

        fetch_k = max(top_k * 3, RERANK_TOP_N)
        vec_hits = self._vector_search(query_vec, expr, fetch_k)
        # chat 与 search 一致：BM25 也参与融合。之前这里传 []，导致问答实际是纯向量，
        # 文号/法规简称这类精确词召回不住（仓库版本已修，本次对齐）。
        bm25_hits = self._bm25_search(question, expr, fetch_k)
        fused = self._rrf_fusion(vec_hits, bm25_hits, fetch_k)
        # 先多留一倍候选，GraphRAG 才有重排空间；最后一刀到 top_k
        head = fused[:RETRIEVE_RERANK_N]
        reranked = self._rerank(question, head, max(top_k * 2, 10))
        reranked = self._graph_expand(question, reranked)
        reranked = self._graph_rerank(reranked, top_k)
        return [self._hit_to_brief(h) for h in reranked]

    def search(
        self, keyword: str, filters: Filters | None, page: int, size: int,
    ) -> tuple[int, list[dict]]:
        from rag_core.models import SearchItem
        expr = filters.to_milvus_expr() if filters else None
        query_vec = self._encode_query(keyword)

        fetch_k = max(size * 5, RERANK_TOP_N)
        vec_hits = self._vector_search(query_vec, expr, fetch_k)
        bm25_hits = self._bm25_search(keyword, expr, fetch_k)
        fused = self._rrf_fusion(vec_hits, bm25_hits, fetch_k)
        head = fused[:SEARCH_RERANK_N]
        reranked = self._rerank(keyword, head, len(head))
        seen_ids = {h["clause_id"] for h in reranked}
        reranked += [h for h in fused if h["clause_id"] not in seen_ids]
        reranked = self._graph_expand(keyword, reranked)
        reranked = self._graph_rerank(reranked, fetch_k)

        total = len(reranked)
        start = (page - 1) * size
        page_hits = reranked[start: start + size]

        items = []
        for h in page_hits:
            text = h.get("text", "")
            snippet = text[:200] + "..." if len(text) > 200 else text
            items.append(SearchItem(
                clause_id=h["clause_id"],
                doc_title=h.get("doc_title", ""),
                clause_no=h.get("clause_no", ""),
                snippet=snippet,
                highlight=self._make_highlight(snippet, keyword),
                status=h.get("status", ""),
                source_url=h.get("source_url"),
                score=h.get("score", 0.0),
            ))
        return total, items

    def get_clause(self, clause_id: str) -> dict:
        self._connect_milvus()
        try:
            results = self._collection.query(
                expr=f'clause_id == "{clause_id}"',
                output_fields=OUTPUT_FIELDS,
            )
        except Exception as e:
            raise RagError("RETRIEVE_FAILED", f"Milvus 查询失败: {e}") from e
        if not results:
            raise RagError("NOT_FOUND", f"条文 {clause_id} 不存在")
        return results[0]

    def get_related(
        self, clause_id: str, top_k: int = 5,
    ) -> list[tuple[dict, str]]:
        self._connect_milvus()
        try:
            results = self._collection.query(
                expr=f'clause_id == "{clause_id}"',
                output_fields=["doc_id", "chapter", "clause_index", "text"],
            )
        except Exception as e:
            raise RagError("RETRIEVE_FAILED", f"Milvus 查询失败: {e}") from e
        if not results:
            raise RagError("NOT_FOUND", f"条文 {clause_id} 不存在")

        src = results[0]
        doc_id = src["doc_id"]
        chapter = src.get("chapter", "")
        clause_index = src.get("clause_index", 0)
        src_text = src.get("text", "")

        related: list[tuple[dict, str]] = []

        parts = []
        if chapter:
            parts.append(f'doc_id == "{doc_id}"')
            parts.append(f'chapter == "{chapter}"')
            parts.append(f'clause_id != "{clause_id}"')
            expr = " and ".join(parts)
            try:
                siblings = self._collection.query(
                    expr=expr, output_fields=OUTPUT_FIELDS,
                )
            except Exception:
                siblings = []
            for s in siblings[:3]:
                related.append((s, "同章"))

        base_expr = f'doc_id == "{doc_id}" and clause_id != "{clause_id}"'
        try:
            same_doc = self._collection.query(
                expr=base_expr, output_fields=OUTPUT_FIELDS,
            )
        except Exception:
            same_doc = []
        existing_ids = {r["clause_id"] for r, _ in related}
        for s in same_doc:
            if s["clause_id"] not in existing_ids and len(related) < top_k:
                related.append((s, "同条" if s.get("clause_no", "").startswith(
                    src.get("clause_no", "")[:3]) else "相似"))
                existing_ids.add(s["clause_id"])

        if len(related) < top_k:
            query_vec = self._encode_query(src_text)
            vec_hits = self._vector_search(
                query_vec, f'clause_id != "{clause_id}"', top_k * 2,
            )
            for h in vec_hits:
                if h["clause_id"] not in existing_ids and len(related) < top_k:
                    related.append((h, "相似"))
                    existing_ids.add(h["clause_id"])

        return related[:top_k]
