"""创新点 2/3/4/5 的主链路胶水。

- Version Gate：默认关闭（`VERSION_GATE=1` 开启），按 status/effective_date 过滤
  "已废止 / 尚未生效" 的条文，避免默认契约被改变。
- PoT：默认开启（`ENABLE_POT=0` 关闭），只处理能解析出表达式的数值题。
- Trace / Guardrails：由 service/generator 调用，见各模块。
"""
from __future__ import annotations

import os
from datetime import date

from rag_core.models import ClauseBrief

TRUTHY = ("1", "true", "yes", "on")


def version_gate_enabled() -> bool:
    return os.environ.get("VERSION_GATE", "0").lower() in TRUTHY


def pot_enabled() -> bool:
    return os.environ.get("ENABLE_POT", "1").lower() in TRUTHY


def filter_active_clauses(clauses: list[ClauseBrief], as_of: date | None = None,
                          enabled: bool | None = None) -> list[ClauseBrief]:
    """按"当前有效"过滤：剔除已废止/失效、以及尚未到生效日的条文。

    仅在 `VERSION_GATE=1`（或显式 enabled=True）时生效，默认不影响原契约。
    """
    if not (version_gate_enabled() if enabled is None else enabled):
        return clauses
    cutoff = int((as_of or date.today()).strftime("%Y%m%d"))
    out = []
    for c in clauses:
        if c.status in ("已废止", "失效"):
            continue
        if c.effective_date and int(c.effective_date) > cutoff:
            continue
        out.append(c)
    return out
