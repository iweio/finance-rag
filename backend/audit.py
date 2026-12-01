"""调用审计写入（Audit Log）。

设计原则：**尽力而为，绝不影响主响应**。写失败只记 warning，不抛——
审计是旁路，不能让一次 DB 抖动把已经生成好的答案打成 500。

每次 chat/search 记一行：谁（user_id）、哪个入口（endpoint）、问了什么、
是否命中缓存、成功/失败（status/error_code）、耗时、token、成本、命中的条文 id。
`/api/v1/stats` 就在这张表上汇总。
"""
from __future__ import annotations

import logging
import os

from backend.database import SessionLocal
from backend.models import AuditLog

logger = logging.getLogger("backend.audit")

TRUTHY = ("1", "true", "yes", "on")


def audit_enabled() -> bool:
    return os.environ.get("AUDIT_ENABLED", "1").strip().lower() in TRUTHY


def record(
    endpoint: str,
    query: str,
    *,
    user_id: int | None = None,
    cache_hit: bool = False,
    status: str = "ok",
    error_code: int | None = None,
    latency_ms: int = 0,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    cost: float = 0.0,
    top_clause_ids: list[str] | None = None,
) -> None:
    if not audit_enabled():
        return
    try:
        with SessionLocal() as db:
            db.add(AuditLog(
                user_id=user_id,
                endpoint=endpoint,
                query_text=(query or "")[:500],
                cache_hit=bool(cache_hit),
                status=status,
                error_code=error_code,
                latency_ms=max(0, int(latency_ms)),
                prompt_tokens=max(0, int(prompt_tokens)),
                completion_tokens=max(0, int(completion_tokens)),
                cost=float(cost or 0.0),
                top_clause_ids=list(top_clause_ids) if top_clause_ids else None,
            ))
            db.commit()
    except Exception as exc:  # noqa: BLE001 - 审计失败不影响主流程
        logger.warning("审计日志写入失败（忽略）：%s", exc)
