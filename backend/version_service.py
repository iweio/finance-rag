"""数据版本审计（Version Mgr 的“审计”侧）。

数据源是 `产出/语料元数据.xlsx`（与 `/meta/filters` 同源、同 mtime 缓存）。
每份文档按“当前时点”算一个有效性判定，供 `/api/v1/version` 审计用：

    已失效   status ∈ {已废止, 失效}
    已过期   有 expire_date 且 ≤ 今天
    未生效   status == 尚未生效，或 effective_date > 今天
    已修订   status == 已修订（被新版取代，仅旧版留存）
    现行有效 其余

同时给出“90 天内到期”预警，方便运营提前处理到期的制度文件。

注意：这只是**观测/审计**，不改检索结果。要真的把失效/未生效条文从检索里剔除，
打开 `VERSION_GATE=1`（见 rag_core/enhancements.py），默认关闭以保持原契约。
"""
from __future__ import annotations

import threading
from datetime import date

from backend.corpus_meta import CorpusMetaError, current_mtime, load_meta_by_doc

EXPIRING_SOON_DAYS = 90

_LOCK = threading.Lock()
_CACHE: dict = {"mtime": None, "records": None}


def _as_int(value) -> int | None:
    try:
        if value is None or value == "":
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _today() -> int:
    return int(date.today().strftime("%Y%m%d"))


def _validity(status: str, effective_date: int | None, expire_date: int | None,
              today: int) -> str:
    if status in ("已废止", "失效"):
        return "已失效"
    if expire_date is not None and expire_date <= today:
        return "已过期"
    if status == "尚未生效" or (effective_date is not None and effective_date > today):
        return "未生效"
    if status == "已修订":
        return "已修订"
    return "现行有效"


def _days_to_expire(expire_date: int | None, today: int) -> int | None:
    if expire_date is None:
        return None
    # 只按“天”粗算，够做到期预警；不追求跨月精确到分秒。
    from datetime import datetime
    try:
        d_exp = datetime.strptime(str(expire_date), "%Y%m%d")
        d_now = datetime.strptime(str(today), "%Y%m%d")
        return (d_exp - d_now).days
    except ValueError:
        return None


def _load_records() -> list[dict]:
    mtime = current_mtime()
    with _LOCK:
        if _CACHE["mtime"] == mtime and _CACHE["records"] is not None:
            return _CACHE["records"]

    by_doc = load_meta_by_doc()
    today = _today()
    records: list[dict] = []
    for doc_id, meta in by_doc.items():
        status = str(meta.get("status") or "")
        eff = _as_int(meta.get("effective_date"))
        exp = _as_int(meta.get("expire_date"))
        validity = _validity(status, eff, exp, today)
        records.append({
            "doc_id": str(doc_id),
            "doc_title": str(meta.get("doc_title") or ""),
            "status": status,
            "validity": validity,
            "publish_date": _as_int(meta.get("publish_date")),
            "effective_date": eff,
            "expire_date": exp,
            "days_to_expire": _days_to_expire(exp, today),
            "domain": str(meta.get("domain") or ""),
            "org": str(meta.get("org") or ""),
            "doc_type": str(meta.get("doc_type") or ""),
        })
    records.sort(key=lambda r: (r["doc_id"] or ""))
    with _LOCK:
        _CACHE.update(mtime=mtime, records=records)
    return records


def summary() -> dict:
    records = _load_records()
    today = _today()
    by_status: dict[str, int] = {}
    validity: dict[str, int] = {}
    effective: list[int] = []
    expiring_soon = 0
    for r in records:
        by_status[r["status"]] = by_status.get(r["status"], 0) + 1
        validity[r["validity"]] = validity.get(r["validity"], 0) + 1
        if r["effective_date"] is not None:
            effective.append(r["effective_date"])
        dte = r["days_to_expire"]
        if dte is not None and 0 <= dte <= EXPIRING_SOON_DAYS:
            expiring_soon += 1
    return {
        "total": len(records),
        "by_status": by_status,
        "validity": validity,
        "expired": validity.get("已失效", 0) + validity.get("已过期", 0),
        "pending": validity.get("未生效", 0),
        "expiring_soon": expiring_soon,
        "expiring_soon_days": EXPIRING_SOON_DAYS,
        "effective_range": {
            "min": min(effective) if effective else None,
            "max": max(effective) if effective else None,
        },
        "as_of": today,
    }


def list_documents(
    status: str | None = None,
    validity: str | None = None,
    q: str | None = None,
    page: int = 1,
    size: int = 20,
) -> dict:
    records = _load_records()
    if status:
        records = [r for r in records if r["status"] == status]
    if validity:
        records = [r for r in records if r["validity"] == validity]
    if q:
        needle = q.strip().lower()
        records = [
            r for r in records
            if needle in r["doc_id"].lower() or needle in r["doc_title"].lower()
        ]
    total = len(records)
    page = max(1, page)
    size = max(1, min(200, size))
    start = (page - 1) * size
    return {
        "summary": summary(),
        "total": total,
        "page": page,
        "size": size,
        "items": records[start:start + size],
    }


__all__ = ["summary", "list_documents", "CorpusMetaError"]
