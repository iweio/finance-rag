"""PoT（Program of Thought）+ cost routing。

PoT 的核心：数字题不让 LLM 心算，而是生成**受限表达式**，由本模块执行。
安全边界：
- 只允许数字、括号、+ - * / % **；
- AST 白名单，拒绝变量名/函数调用/属性访问；
- 指数、结果大小、表达式长度都有限制。

对外：
    safe_eval("1000000*(5.5/100)") -> 55000.0
    expression_from_question("100 万的 5.5% 是多少") -> "1000000*(5.5/100)"
    choose_model(query, ...) -> "small" | "large"
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass

MAX_EXPR_LEN = 200
MAX_RESULT = 1e15
MAX_POW = 12

_PERCENT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*[%％]")
_FULLWIDTH = str.maketrans("０１２３４５６７８９＋－×÷（）．", "0123456789+-*/().")


class PotError(ValueError):
    pass


@dataclass
class PotResult:
    question: str
    expression: str
    value: float
    unit: str = ""
    ok: bool = True
    error: str = ""

    def format(self) -> str:
        if not self.ok:
            return f"无法计算：{self.error}"
        val = f"{self.value:,.6g}"
        return f"{val}{self.unit}"


def normalize_expr(expr: str) -> str:
    s = str(expr or "").translate(_FULLWIDTH).strip()
    s = s.replace("，", "").replace(",", "")
    s = _PERCENT_RE.sub(r"(\1/100)", s)
    return s


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        v = float(node.value)
        if abs(v) > MAX_RESULT:
            raise PotError("常量过大")
        return v
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        v = _eval(node.operand)
        return v if isinstance(node.op, ast.UAdd) else -v
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow)):
        a, b = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Add):
            out = a + b
        elif isinstance(node.op, ast.Sub):
            out = a - b
        elif isinstance(node.op, ast.Mult):
            out = a * b
        elif isinstance(node.op, ast.Div):
            if b == 0:
                raise PotError("除以 0")
            out = a / b
        elif isinstance(node.op, ast.Mod):
            if b == 0:
                raise PotError("对 0 取模")
            out = a % b
        else:
            if abs(b) > MAX_POW or abs(a) > 1e6:
                raise PotError("指数过大")
            out = a ** b
        if abs(out) > MAX_RESULT:
            raise PotError("结果过大")
        return float(out)
    raise PotError(f"不支持的语法：{type(node).__name__}")


def safe_eval(expr: str) -> float:
    s = normalize_expr(expr)
    if not s or len(s) > MAX_EXPR_LEN:
        raise PotError("表达式为空或过长")
    if not re.fullmatch(r"[\d\s+\-*/().%]+", s):
        raise PotError("表达式含非法字符")
    try:
        tree = ast.parse(s, mode="eval")
    except SyntaxError as exc:
        raise PotError(f"语法错误：{exc.msg}") from exc
    return _eval(tree)


def detect_numeric_query(query: str) -> bool:
    q = str(query or "")
    if re.search(r"\d", q) and re.search(r"[%％]|多少|几|比例|利率|利息|留存|罚息|倍|万元|亿元|计算|换算", q):
        return True
    return bool(re.search(r"多少|计算|换算|比例|利息", q) and re.search(r"[一二三四五六七八九十百千万亿]+", q))


def expression_from_question(question: str) -> str | None:
    """覆盖最常见的"A 的 B%"与"A×B%"两种问法；复杂题交给 LLM 生成表达式。"""
    q = str(question or "").translate(_FULLWIDTH).replace("，", ",")
    m = re.search(r"(\d+(?:\.\d+)?)\s*(万|亿)?\s*的\s*(\d+(?:\.\d+)?)\s*[%％]", q)
    if m:
        base = float(m.group(1))
        scale = {"万": 1e4, "亿": 1e8}.get(m.group(2) or "", 1)
        pct = float(m.group(3))
        return f"{base * scale:.0f}*({pct}/100)"
    m = re.search(r"(\d+(?:\.\d+)?)\s*(万|亿)?\s*[×*]\s*(\d+(?:\.\d+)?)\s*[%％]", q)
    if m:
        scale = {"万": 1e4, "亿": 1e8}.get(m.group(2) or "", 1)
        return f"{float(m.group(1)) * scale:.0f}*({m.group(3)}/100)"
    return None


def solve(question: str, expression: str | None = None) -> PotResult:
    expr = expression or expression_from_question(question)
    if not expr:
        return PotResult(question, "", 0.0, ok=False, error="没有识别出可计算表达式")
    try:
        value = safe_eval(expr)
    except PotError as exc:
        return PotResult(question, expr, 0.0, ok=False, error=str(exc))
    unit = "%" if "%" in question and "的" not in question[:8] else ""
    return PotResult(question, expr, value, unit=unit)


def build_pot_prompt(question: str, context: str) -> str:
    return (
        "你是数值计算器。只输出一个 JSON，不要解释：\n"
        '{"expression": "只含数字与 + - * / % ** 的表达式", "unit": "单位或空", "reason": "一句话"}\n'
        "规则：百分比写成 (5.5/100)；万=10000，亿=100000000；不要调用函数、不要写变量名。\n"
        f"问题：{question}\n可用上下文：{context[:1500]}"
    )


def choose_model(query: str, *, numeric: bool | None = None,
                 retrieval_top1: float = 0.0, context_chars: int = 0) -> tuple[str, str]:
    """极简 cost router：返回 (model_tier, reason)。真正的模型名由调用方映射。"""
    q = str(query or "")
    is_num = detect_numeric_query(q) if numeric is None else numeric
    if is_num:
        return "large", "数值题，走强模型 + PoT"
    if context_chars > 6000 or retrieval_top1 < 0.35:
        return "large", "上下文长或检索置信度低"
    if len(q) <= 40 and retrieval_top1 >= 0.6:
        return "small", "短问题且检索置信度高"
    return "small", "默认走小模型"
