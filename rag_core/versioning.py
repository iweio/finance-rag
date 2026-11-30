"""Version Mgr：法规版本链、as-of 过滤、软删除、chunk delta。

设计原则：
- **不判断哪个版本正确**，只记录"某版本在什么时间区间内有效"；
- 旧版本不物理删除，`valid_to` + `status` 标记（soft delete）；
- 检索侧用 `visible_doc_ids(as_of)` 过滤，默认只看当前有效版本。

当前语料的版本元数据在 `数据源/旧版(已被修订)/` 与 `数据源/失效/`，
本模块不负责解析文件，只负责"版本记录 + 时间过滤"。
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Iterable

_DATE_FORMATS = ("%Y%m%d", "%Y-%m-%d", "%Y/%m/%d")
_WS = re.compile(r"\s+")


def parse_date(value) -> date | None:
    if value in (None, "", 0):
        return None
    if isinstance(value, date):
        return value
    s = str(value).strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def chunk_fingerprint(text: str) -> str:
    """chunk 内容指纹：忽略空白差异，用于 delta 检测。"""
    return hashlib.sha256(_WS.sub(" ", str(text or "")).strip().encode("utf-8")).hexdigest()[:16]


@dataclass
class VersionRecord:
    doc_id: str
    title: str
    version: str
    valid_from: date | None = None
    valid_to: date | None = None
    status: str = "有效"          # 有效 / 尚未生效 / 已废止
    is_current: bool = True
    source_file: str | None = None

    def covers(self, as_of: date, include_inactive: bool = False) -> bool:
        if not include_inactive and self.status in ("已废止", "失效"):
            return False
        if self.valid_from and as_of < self.valid_from:
            return False
        if self.valid_to and as_of >= self.valid_to:
            return False
        return True


@dataclass
class DeltaResult:
    added: list[str]
    removed: list[str]
    changed: list[str]
    unchanged: list[str]

    @property
    def summary(self) -> dict:
        return {"added": len(self.added), "removed": len(self.removed),
                "changed": len(self.changed), "unchanged": len(self.unchanged)}


class VersionRegistry:
    def __init__(self, records: Iterable[VersionRecord]):
        self.records = list(records)

    @classmethod
    def from_json(cls, path: str) -> "VersionRegistry":
        raw = json.load(open(path, encoding="utf-8"))
        items = raw.get("records", raw) if isinstance(raw, dict) else raw
        return cls(VersionRecord(
            doc_id=x["doc_id"], title=x.get("title", ""), version=str(x.get("version", "")),
            valid_from=parse_date(x.get("valid_from")), valid_to=parse_date(x.get("valid_to")),
            status=x.get("status", "有效"), is_current=bool(x.get("is_current", True)),
            source_file=x.get("source_file"),
        ) for x in items)

    def select(self, doc_id: str, as_of: date, include_inactive: bool = False) -> VersionRecord | None:
        """同一 doc_id 在 as_of 当天有效的那一版；没有则 None。"""
        cands = [r for r in self.records
                 if r.doc_id == doc_id and r.covers(as_of, include_inactive)]
        if not cands:
            return None
        return max(cands, key=lambda r: r.valid_from or date.min)

    def visible_versions(self, as_of: date, include_inactive: bool = False) -> dict[str, VersionRecord]:
        out: dict[str, VersionRecord] = {}
        for doc_id in {r.doc_id for r in self.records}:
            rec = self.select(doc_id, as_of, include_inactive)
            if rec is not None:
                out[doc_id] = rec
        return out

    def visible_doc_ids(self, as_of: date, include_inactive: bool = False) -> set[str]:
        return set(self.visible_versions(as_of, include_inactive))

    def soft_delete(self, doc_id: str, version: str, valid_to: date,
                    status: str = "已废止") -> VersionRecord:
        """把某版本标记为在 valid_to 失效，不删除记录。"""
        for i, r in enumerate(self.records):
            if r.doc_id == doc_id and str(r.version) == str(version):
                self.records[i] = replace(r, valid_to=valid_to, status=status, is_current=False)
                return self.records[i]
        raise KeyError(f"version not found: {doc_id}@{version}")


def diff_chunks(old: dict[str, str], new: dict[str, str]) -> DeltaResult:
    """按 chunk_id + 内容指纹比较两版；changed 视为 remove+add。"""
    old_ids, new_ids = set(old), set(new)
    common = old_ids & new_ids
    changed = sorted(k for k in common if chunk_fingerprint(old[k]) != chunk_fingerprint(new[k]))
    return DeltaResult(
        added=sorted(new_ids - old_ids),
        removed=sorted(old_ids - new_ids),
        changed=changed,
        unchanged=sorted(common - set(changed)),
    )
