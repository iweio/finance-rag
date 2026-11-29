"""RagEngine — P1 交付给 P3 的唯一入口。

4 个方法一一对应 API.md 的前 4 个接口：
  answer_stream       → POST /api/v1/chat
  search              → POST /api/v1/search
  get_clause          → GET  /api/v1/clause/{clause_id}
  get_related_clauses → GET  /api/v1/clause/{clause_id}/related

P3 只依赖这个类，不感知 Milvus、embedding、rerank 的内部实现。
"""
from __future__ import annotations

from dataclasses import asdict
from typing import Iterator

from rag_core.enhancements import filter_active_clauses, pot_enabled
from rag_core.errors import RagError
from rag_core.models import (
    Filters, ClauseBrief, RelatedClause, ClauseDetail,
    SearchResult, SearchItem, Event,
)
from rag_core.pot import detect_numeric_query, solve
from rag_core.retriever import Retriever
from rag_core.generator import _sources_data, generate_stream
from rag_core.trace import Trace


class RagEngine:
    """金融制度知识库 RAG 引擎。"""

    def __init__(self) -> None:
        self._retriever = Retriever()

    def answer_stream(
        self,
        question: str,
        filters: Filters | None = None,
        session_id: str = "",
    ) -> Iterator[Event]:
        """问答（流式）。先检索，再调 LLM 生成，逐事件 yield。

        增强点：
        - Trace：记录检索/生成（或 PoT）耗时，附在 done 事件里；
        - Version Gate：VERSION_GATE=1 时过滤已废止/未生效；
        - PoT：数值题且能解析表达式时，直接计算，不让 LLM 心算。
        """
        if not question or not question.strip():
            raise RagError("RETRIEVE_FAILED", "问题不能为空")
        if len(question) > 500:
            raise RagError("RETRIEVE_FAILED", "问题不能超过 500 字")

        trace = Trace(question, metadata={"session_id": session_id})
        with trace.stage("retrieval"):
            clauses = self._retriever.retrieve(question, filters, top_k=5)
            clauses = filter_active_clauses(clauses)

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

        done_data: dict | None = None
        with trace.stage("generation"):
            for event in generate_stream(question, clauses):
                if event.event == "done":
                    done_data = dict(event.data)
                else:
                    yield event
        if done_data is not None:
            done_data["trace"] = trace.finish()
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
