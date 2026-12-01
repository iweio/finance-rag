"""RagEngine — P1 交付给 P3 的唯一入口。

4 个方法一一对应 API.md 的前 4 个接口：
  answer_stream       → POST /api/v1/chat
  search              → POST /api/v1/search
  get_clause          → GET  /api/v1/clause/{clause_id}
  get_related_clauses → GET  /api/v1/clause/{clause_id}/related

P3 只依赖这个类，不感知 Milvus、embedding、rerank 的内部实现。
"""
from __future__ import annotations

import logging
import os
from dataclasses import asdict
from typing import Iterator

from rag_core.cache import CacheEntry, SemanticCache
from rag_core.enhancements import filter_active_clauses, pot_enabled, version_gate_enabled
from rag_core.errors import RagError
from rag_core.models import (
    Filters, ClauseBrief, RelatedClause, ClauseDetail,
    SearchResult, SearchItem, Event,
)
from rag_core.pot import detect_numeric_query, solve
from rag_core.retriever import Retriever
from rag_core.generator import _sources_data, generate_stream
from rag_core.trace import Trace

logger = logging.getLogger(__name__)

# trace 成本计量：单价按每百万 token（元），可在 .env 覆盖。默认取 qwen-plus 量级。
PRICE_IN_PER_M = float(os.environ.get("LLM_PRICE_IN_PER_M", "0.8"))
PRICE_OUT_PER_M = float(os.environ.get("LLM_PRICE_OUT_PER_M", "2.0"))


class RagEngine:
    """金融制度知识库 RAG 引擎。"""

    def __init__(self) -> None:
        self._retriever = Retriever()
        self._cache = SemanticCache()

    def warmup(self) -> dict[str, str]:
        """启动预热：提前加载检索/重排模型，避免首个请求冷启动。"""
        warmer = getattr(self._retriever, "warmup", None)
        return warmer() if callable(warmer) else {}

    def cache_stats(self) -> dict:
        """语义缓存的实时统计（/stats 用）。"""
        return self._cache.stats()

    def _replay_cache(self, entry: CacheEntry, question: str, session_id: str) -> Iterator[Event]:
        """缓存命中：把缓存的答案原样回放，成本记 0。"""
        trace = Trace(question, metadata={"session_id": session_id, "cache_hit": True})
        with trace.stage("cache"):
            text = entry.answer
        yield Event("delta", {"text": text})
        yield Event("sources", {"sources": entry.sources})
        yield Event("score", {"score": entry.score})
        trace_data = trace.finish()
        yield Event("done", {
            **trace_data,
            "qa_id": -1,
            "elapsed_ms": int(trace_data["total_ms"]),
            "cache_hit": True,
            "mode": "cache",
            "guard": {"passed": True, "action": "pass", "issues": []},
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "estimated": True},
            "trace": trace_data,
        })

    def answer_stream(
        self,
        question: str,
        filters: Filters | None = None,
        session_id: str = "",
    ) -> Iterator[Event]:
        """问答（流式）。先查语义缓存，未命中再检索 + 调 LLM 生成，逐事件 yield。

        增强点：
        - Semantic Cache：命中直接回放，跳过检索与生成（done.cache_hit=True）；
        - Trace：记录检索/生成（或缓存）耗时，附在 done 事件里；
        - Version Gate：VERSION_GATE=1 时过滤已废止/未生效；
        - PoT：数值题且能解析表达式时，直接计算，不让 LLM 心算。
        """
        if not question or not question.strip():
            raise RagError("RETRIEVE_FAILED", "问题不能为空")
        if len(question) > 500:
            raise RagError("RETRIEVE_FAILED", "问题不能超过 500 字")

        cache = self._cache
        query_vec = None
        if cache.enabled:
            try:
                query_vec = self._retriever.encode_query(question)
            except Exception as exc:  # noqa: BLE001 - 向量化失败就只做精确匹配
                logger.warning("缓存查询向量化失败，本次仅精确匹配：%s", exc)
                query_vec = None
            hit = cache.get(question, filters, query_vec)
            if hit is not None:
                yield from self._replay_cache(hit, question, session_id)
                return

        trace = Trace(question, metadata={"session_id": session_id})
        with trace.stage("retrieval"):
            clauses = self._retriever.retrieve(
                question, filters, top_k=5, query_vec=query_vec)
            clauses = filter_active_clauses(clauses, enabled=version_gate_enabled())

        if pot_enabled() and clauses and detect_numeric_query(question):
            result = solve(question)
            if result.ok:
                with trace.stage("pot"):
                    text = f"计算结果：{result.expression} = {result.value:,.6g}{result.unit}"
                yield Event("delta", {"text": text})
                yield Event("sources", {"sources": _sources_data(clauses)})
                yield Event("score", {"score": max((c.score for c in clauses), default=0.0)})
                trace_data = trace.finish()
                yield Event("done", {
                    "qa_id": -1,
                    "elapsed_ms": int(trace_data["total_ms"]),
                    "pot": {"expression": result.expression, "value": result.value},
                    "trace": trace_data,
                })
                return

        answer_parts: list[str] = []
        sources_data: list[dict] = []
        score_val = 0.0
        done_data: dict | None = None
        with trace.stage("generation"):
            for event in generate_stream(question, clauses):
                if event.event == "done":
                    done_data = dict(event.data)
                else:
                    if event.event == "delta":
                        answer_parts.append(str(event.data.get("text", "")))
                    elif event.event == "sources":
                        sources_data = event.data.get("sources") or []
                    elif event.event == "score":
                        score_val = float(event.data.get("score") or 0.0)
                    yield event
        if done_data is not None:
            usage = done_data.get("usage") or {}
            trace.add_tokens(
                int(usage.get("prompt_tokens") or 0),
                int(usage.get("completion_tokens") or 0),
                PRICE_IN_PER_M, PRICE_OUT_PER_M,
            )
            done_data["trace"] = trace.finish()
            done_data.setdefault("cache_hit", False)
            answer_text = "".join(answer_parts)
            # 只缓存“正常作答”，拒答/拦截不进缓存（理由：可能因临时阈值/抖动而变）
            if (cache.enabled and query_vec is not None
                    and done_data.get("mode") in ("llm", "extractive")
                    and (done_data.get("guard") or {}).get("action") != "block"
                    and answer_text.strip()):
                cache.put(question, filters, query_vec, answer_text, sources_data, score_val)
            yield Event("done", done_data)

    def search(
        self,
        keyword: str,
        filters: Filters | None = None,
        page: int = 1,
        size: int = 10,
    ) -> SearchResult:
        """关键词检索。混合检索（向量 + BM25 + RRF + rerank）。"""
        if not keyword or not keyword.strip():
            raise RagError("RETRIEVE_FAILED", "关键词不能为空")
        if len(keyword) > 100:
            raise RagError("RETRIEVE_FAILED", "关键词不能超过 100 字")
        if page < 1:
            page = 1
        if size < 1 or size > 50:
            size = 10

        total, items = self._retriever.search(keyword, filters, page, size)
        return SearchResult(total=total, page=page, size=size, items=items)

    def get_clause(self, clause_id: str) -> ClauseDetail:
        """条文详情。查不到抛 RagError("NOT_FOUND", ...)。"""
        if not clause_id or not clause_id.strip():
            raise RagError("NOT_FOUND", "clause_id 不能为空")

        hit = self._retriever.get_clause(clause_id)
        return ClauseDetail(
            clause_id=hit["clause_id"],
            doc_id=hit.get("doc_id", ""),
            doc_title=hit.get("doc_title", ""),
            clause_no=hit.get("clause_no", ""),
            clause_index=hit.get("clause_index", 0),
            chapter=hit.get("chapter"),
            text=hit.get("text", ""),
            doc_type=hit.get("doc_type", ""),
            domain=hit.get("domain", ""),
            org=hit.get("org", ""),
            # B3：这 4 个字段原来硬编码 None/0；`expire_date` 允许是 None（159/159 全空），
            # 但 `doc_number` / `publish_date` / `fetched_at` 是有值的，不能丢。
            doc_number=hit.get("doc_number"),
            publish_date=hit.get("publish_date"),
            effective_date=hit.get("effective_date"),
            expire_date=hit.get("expire_date"),
            status=hit.get("status", ""),
            source_url=hit.get("source_url"),
            fetched_at=int(hit.get("fetched_at") or 0),
            chunk_type=hit.get("chunk_type") or "clause",
        )

    def get_clauses(self, clause_ids: list[str]) -> list[ClauseDetail]:
        """批量取条文详情（P3 的收藏列表用）。

        这是对 MODULE.md 4 个方法之外的**增补**：不改变原 4 个方法的签名，
        只用来避免「50 条收藏 = 50 次 Milvus 查询」。
        单条查不到（条文被下架/删过）**跳过**，不让整页收藏因为一条失效而 500。
        """
        ids = [c for c in dict.fromkeys(clause_ids) if c]
        if not ids:
            return []
        out: list[ClauseDetail] = []
        for cid in ids:
            try:
                out.append(self.get_clause(cid))
            except RagError as exc:
                if exc.code != "NOT_FOUND":
                    raise
        return out

    def get_related_clauses(
        self, clause_id: str, top_k: int = 5,
    ) -> list[RelatedClause]:
        """条文关联查询。"""
        if not clause_id or not clause_id.strip():
            raise RagError("NOT_FOUND", "clause_id 不能为空")
        if top_k < 1 or top_k > 20:
            top_k = 5

        related = self._retriever.get_related(clause_id, top_k)
        result = []
        for hit, rel_type in related:
            text = hit.get("text", "")
            snippet = text[:200] + "..." if len(text) > 200 else text
            result.append(RelatedClause(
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
                relation_type=rel_type,
            ))
        return result
