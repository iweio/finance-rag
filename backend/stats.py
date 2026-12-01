"""使用统计：在 audit_log 上聚合出运营看板数据，供 `/api/v1/stats` 使用。

只读聚合，不写库。口径：
- 缓存命中率 = 命中缓存的 chat 次数 / chat 总次数；
- 平均耗时 = 全部调用的 latency_ms 均值（含命中缓存的极短耗时，看总体体验）；
- 成本/token 来自 trace 的估算值（模型未回传 usage 时按字数估）。
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func as sa_func

from backend.models import AuditLog


def build_stats(db, *, cache: dict | None = None, version: dict | None = None,
                days: int = 14) -> dict:
    days = max(1, min(365, int(days or 14)))
    q = db.query

    chat_total = int(q(sa_func.count(AuditLog.audit_id))
                     .filter(AuditLog.endpoint == "chat").scalar() or 0)
    search_total = int(q(sa_func.count(AuditLog.audit_id))
                       .filter(AuditLog.endpoint == "search").scalar() or 0)
    cache_hits = int(q(sa_func.count(AuditLog.audit_id))
                     .filter(AuditLog.endpoint == "chat", AuditLog.cache_hit.is_(True)).scalar() or 0)
    errors = int(q(sa_func.count(AuditLog.audit_id))
                 .filter(AuditLog.status == "error").scalar() or 0)
    prompt_tokens = int(q(sa_func.coalesce(sa_func.sum(AuditLog.prompt_tokens), 0)).scalar() or 0)
    completion_tokens = int(q(sa_func.coalesce(sa_func.sum(AuditLog.completion_tokens), 0)).scalar() or 0)
    cost = float(q(sa_func.coalesce(sa_func.sum(AuditLog.cost), 0.0)).scalar() or 0.0)
    avg_latency = float(q(sa_func.avg(AuditLog.latency_ms)).scalar() or 0.0)

    top_rows = (
        q(AuditLog.query_text, sa_func.count(AuditLog.audit_id).label("n"))
        .filter(AuditLog.endpoint == "chat")
        .group_by(AuditLog.query_text)
        .order_by(sa_func.count(AuditLog.audit_id).desc())
        .limit(10)
        .all()
    )
    top_questions = [{"question": text, "count": int(n)} for text, n in top_rows]

    since = datetime.now() - timedelta(days=days - 1)
    day_col = sa_func.date(AuditLog.created_at).label("d")
    day_rows = (
        q(day_col, sa_func.count(AuditLog.audit_id).label("n"))
        .filter(AuditLog.created_at >= since)
        .group_by(day_col)
        .order_by(day_col)
        .all()
    )
    daily = [{"date": str(d), "count": int(n)} for d, n in day_rows]

    return {
        "window_days": days,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "audit": {
            "chat_total": chat_total,
            "search_total": search_total,
            "total": chat_total + search_total,
            "cache_hits": cache_hits,
            "cache_hit_rate": round(cache_hits / chat_total, 4) if chat_total else 0.0,
            "errors": errors,
            "avg_latency_ms": round(avg_latency, 1),
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
            "cost": round(cost, 6),
        },
        "cache": cache or {},
        "version": version or {},
        "daily": daily,
        "top_questions": top_questions,
    }
