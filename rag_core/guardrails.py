"""Guardrails：输出闸门（数值一致性 / PII / 注入残留）。

只审"要发出去的话"，不管检索质量：
- numeric：答案里的数字必须能在引用证据或 PoT 计算结果中找到（带容差）；
- pii：身份证/手机号/银行卡/邮箱；
- inject：提示注入残留。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_NUM_RE = re.compile(
    r"(?<![\d.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(%|％|万元|亿元|万|亿|倍)?")
_UNIT = {"万": 1e4, "万元": 1e4, "亿": 1e8, "亿元": 1e8,
         "%": 0.01, "％": 0.01, "倍": 1.0, "": 1.0}
_REF_SUFFIX = re.compile(r"^\s*(条|款|项|章|节|年|月|日|号|版|次)")
_REF_PREFIX = re.compile(r"第\s*$")

_ID_RE = re.compile(r"(?<!\d)[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)")
_PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_CARD_RE = re.compile(r"(?<!\d)(?:\d[ -]?){16,19}(?!\d)")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_INJECT = [
    re.compile(r"忽略(以上|之前|前面).{0,8}(指令|提示|要求)"),
    re.compile(r"ignore\s+(all\s+)?(previous|above)\s+instructions", re.I),
    re.compile(r"你现在是.{0,10}(角色|助手|模型)"),
    re.compile(r"(system\s*prompt|系统提示词).{0,6}(泄露|输出|告诉我)"),
    re.compile(r"\bDAN\b|开发者模式"),
]


@dataclass
class NumberToken:
    raw: str
    value: float          # 归一化后的值（% -> 0.055，万 -> ×1e4）
    unit: str
    start: int

    def __str__(self) -> str:
        return f"{self.raw}({self.value:g})"


@dataclass
class GuardIssue:
    kind: str             # numeric / pii / inject
    detail: str
    severity: str = "medium"


@dataclass
class GuardResult:
    passed: bool
    issues: list[GuardIssue] = field(default_factory=list)
    action: str = "pass"  # pass / rewrite / block
    redacted_text: str | None = None


def _looks_like_reference(text: str, m: re.Match) -> bool:
    before = text[max(0, m.start() - 4):m.start()]
    after = text[m.end():m.end() + 4]
    # 引用编号 [1] / 【1】 不是答案里的数字；否则每条带引用的回答都会被 numeric 误报
    if before.rstrip().endswith(("[", "【")) or after.lstrip().startswith(("]", "】")):
        return True
    return bool(_REF_PREFIX.search(before) or _REF_SUFFIX.search(after))


def extract_numbers(text: str, ignore_years: bool = True) -> list[NumberToken]:
    out = []
    for m in _NUM_RE.finditer(str(text or "")):
        raw, unit = m.group(1), m.group(2) or ""
        if _looks_like_reference(text, m):
            continue
        try:
            val = float(raw.replace(",", ""))
        except ValueError:
            continue
        if ignore_years and not unit and 1900 <= val <= 2100 and "," not in raw:
            continue
        out.append(NumberToken(raw=m.group(0).strip(), value=val * _UNIT.get(unit, 1.0),
                               unit=unit, start=m.start()))
    return out


def _match(value: float, refs: list[float], tol: float) -> bool:
    for r in refs:
        if abs(value - r) <= max(1e-9, abs(r) * tol):
            return True
    return False


def numeric_consistency(answer: str, evidence: list[str],
                        computed: list[float] | None = None,
                        tolerance: float = 0.01) -> list[GuardIssue]:
    refs = [t.value for e in evidence for t in extract_numbers(e)]
    refs += [float(x) for x in (computed or [])]
    if not refs:
        # 答案和证据都没有数字 → 定性回答，直接放行；只有答案有数字才算无法核对
        if not extract_numbers(answer):
            return []
        return [GuardIssue("numeric", "没有可核对的证据数字", "high")]
    issues = []
    for tok in extract_numbers(answer):
        # 身份证/手机号/银行卡不是"业务数字"，不参与数值一致性
        if len(re.sub(r"\D", "", tok.raw)) >= 11:
            continue
        if not _match(tok.value, refs, tolerance):
            issues.append(GuardIssue("numeric", f"答案数字 {tok.raw} 在证据/计算中找不到", "high"))
    return issues


def detect_pii(text: str) -> list[tuple[str, str]]:
    s = str(text or "")
    hits = []
    for kind, rx in (("身份证", _ID_RE), ("手机号", _PHONE_RE),
                     ("银行卡", _CARD_RE), ("邮箱", _EMAIL_RE)):
        for m in rx.finditer(s):
            hits.append((kind, m.group(0)))
    return hits


def redact_pii(text: str) -> str:
    s = str(text or "")
    for rx, mask in ((_ID_RE, "***"), (_PHONE_RE, "***"), (_CARD_RE, "***"),
                     (_EMAIL_RE, "***")):
        s = rx.sub(mask, s)
    return s


def detect_injection(text: str) -> list[str]:
    return [m.group(0) for rx in _INJECT for m in rx.finditer(str(text or ""))]


def check_answer(answer: str, evidence: list[str], computed: list[float] | None = None,
                 *, check_pii: bool = True, check_injection: bool = True,
                 tolerance: float = 0.01) -> GuardResult:
    issues = numeric_consistency(answer, evidence, computed, tolerance)
    if check_pii:
        issues += [GuardIssue("pii", f"{k}：{v}", "high") for k, v in detect_pii(answer)]
    if check_injection:
        issues += [GuardIssue("inject", f"命中：{v}", "high") for v in detect_injection(answer)]
    if not issues:
        return GuardResult(True, [], "pass", None)
    kinds = {i.kind for i in issues}
    action = "block" if kinds & {"pii", "inject"} else "rewrite"
    return GuardResult(False, issues, action, redact_pii(answer) if "pii" in kinds else None)
