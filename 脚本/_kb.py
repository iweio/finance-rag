"""知识库流水线的公共底座：读文本 + 锚点。

`_meta.py`（生成元数据表）、`_verify.py`（校验）、`pipeline.py`（切分）三方共用这一份。
**不要再各写一份**：分开写的后果是「数出来一个数、切出来另一个数」，而且查不出是哪边错了。
本项目真踩到了：`_verify.py` 读原始文本数出 7830，`pipeline.py` 读清洗后文本切出 7789，
差的 41 个是清洗的硬换行合并规则吃掉的（`SZSE-001` 少 25、`PBC-074` 少 16）。
现在 `pipeline.py` 跑的时候会自己核对，对不上直接中止。

表格规则对应 SPEC.md §3.5：PDF 用 `find_tables()` 检出表格并重取非表格区域文本；
DOCX 按 `w:p` / `w:tbl` 文档流原位输出。表格行统一渲染成 Markdown 行（`| a | b |`），
供 pipeline 切分为 `chunk_type == "table"` 的整表 chunk。
锚点规则对应 SPEC.md §3 / §3.6；表格行不参与锚点检测。
"""
from __future__ import annotations

import re

from _ocr import is_scanned_pages, pdf_pages_via_ocr as _ocr_pages


def _ocr(p: str):
    """OCR 路径入口（包一层只为打日志，导入在 _ocr 模块内已是惰性）。"""
    import logging
    logging.getLogger("_kb").info("%s：无文本层，走 OCR", p)
    return _ocr_pages(p)

# ---------- 读文本（SPEC §3.5）----------


def _cell_text(v) -> str:
    """PDF extract()/DOCX cell.text 共用的单元格归一：压空白、换行转空格、转义 Markdown 竖线。"""
    if v is None:
        return ""
    s = " ".join(str(v).split())
    return s.replace("|", r"\|")


def _markdown_row(values: list[str]) -> str:
    return "| " + " | ".join(values) + " |"


def _rect_intersection_area(a: fitz.Rect, b: fitz.Rect) -> float:
    import fitz
    x0, y0 = max(a.x0, b.x0), max(a.y0, b.y0)
    x1, y1 = min(a.x1, b.x1), min(a.y1, b.y1)
    return max(0.0, x1 - x0) * max(0.0, y1 - y0)


def _pdf_page_text(pg: fitz.Page) -> str:
    """读一页 PDF：检出表格区域 → Markdown 表行原位插回；其余文本剔除表格 cell 后按坐标拼接。"""
    import fitz
    finder = pg.find_tables()
    table_items: list[tuple[float, float, str]] = []
    cell_rects: list[fitz.Rect] = []

    for tab in finder.tables:
        tab_rect = fitz.Rect(tab.bbox)
        rows = tab.extract() or []
        md_rows: list[str] = []
        for row in rows:
            vals = [_cell_text(c) for c in row]
            if not any(vals):
                continue
            md_rows.append(_markdown_row(vals))
        if not md_rows:
            continue
        table_items.append((tab_rect.y0, tab_rect.x0, "\n".join(md_rows)))
        cells = getattr(tab, "cells", None)
        if cells:
            cell_rects.extend(fitz.Rect(c) for c in cells if c)
        else:
            cell_rects.append(tab_rect)

    if not table_items:
        return pg.get_text()

    text_items: list[tuple[float, float, str]] = []
    for b in pg.get_text("blocks", sort=True):
        x0, y0, x1, y1, txt = b[0], b[1], b[2], b[3], b[4]
        content = txt.strip("\n")
        if not content.strip():
            continue
        br = fitz.Rect(x0, y0, x1, y1)
        area = max(1e-6, _rect_intersection_area(br, br))
        in_table = False
        for cr in cell_rects:
            inter = _rect_intersection_area(br, cr)
            if inter / area > 0.55 or (cr.contains(fitz.Point((x0 + x1) / 2, (y0 + y1) / 2))):
                in_table = True
                break
        if not in_table:
            text_items.append((y0, x0, content))

    return "\n".join(
        content for _, _, content in sorted(text_items + table_items, key=lambda x: (round(x[0], 1), x[1]))
        if content.strip()
    )


def _docx_table_markdown(tbl) -> list[str]:
    """把一张 docx 表按行渲染成 Markdown 行。

    合并单元格按「行内水平合并」处理：python-docx 会在每个被合并的 grid 位置重复返回
    同一个底层 `w:tc`，这里用 `c._tc` 去重；同时保留旧的 `c.text == prev` 判据作为
    兜底（个别生成器会复制文本而不是复用 tc）。**去重作用域限定在单行内**——旧的
    全局 `prev` 会把不同行里恰好同名的表头/数值也误吃掉。
    """
    out: list[str] = []
    for row in tbl.rows:
        seen_tc: set[int] = set()
        prev_txt: str | None = None
        vals: list[str] = []
        for c in row.cells:
            tc_id = id(c._tc)
            txt = _cell_text(c.text)
            if tc_id in seen_tc:
                continue
            if txt and txt == prev_txt:
                continue
            seen_tc.add(tc_id)
            vals.append(txt)
            prev_txt = txt
        if any(vals):
            out.append(_markdown_row(vals))
    return out


# OCR 开关（SPEC §3.5）："auto" 只对扫描件走 OCR；"force" 全部 PDF 走 OCR；
# "off" 永不。由 pipeline.py 的 --ocr 参数设置。
OCR_MODE = "auto"


def read_pages(p: str) -> list[str]:
    """按页读。PDF 一页一项；DOCX 无页概念，整篇算一页。

    清洗第 1 条「去页眉页脚」要按页统计重复行，所以这里保留页边界。

    DOCX 必须按文档流读：遍历 `document.element.body` 的顶层 `w:p` / `w:tbl` 子元素，
    段落和表格交替输出；表格按行渲染成 Markdown 表行，**不再追加到全文末尾**。

    PDF 扫描件（无文本层）走 OCR 兜底：`_ocr.pdf_pages_via_ocr` 返回同样的
    list[页文本] 结构，Markdown 表行与文本层路径的表格输出格式一致，
    下游清洗 / 锚点 / 切分不需要区分两条路。
    """
    if p.lower().endswith(".pdf"):
        import fitz
        with fitz.open(p) as d:
            pages = [pg.get_text() for pg in d]
        if OCR_MODE != "off" and (OCR_MODE == "force"
                                  or is_scanned_pages(pages)):
            return _ocr(p)
        with fitz.open(p) as d:
            return [_pdf_page_text(pg) for pg in d]

    d = docx.Document(p)
    from docx.oxml.ns import qn
    p_by_id = {id(x._element): x for x in d.paragraphs}
    t_by_id = {id(x._element): x for x in d.tables}
    lines: list[str] = []
    for child in d.element.body.iterchildren():
        if child.tag == qn("w:p"):
            para = p_by_id.get(id(child))
            if para is not None and para.text.strip():
                lines.append(para.text)
        elif child.tag == qn("w:tbl"):
            tbl = t_by_id.get(id(child))
            if tbl is not None:
                lines.extend(_docx_table_markdown(tbl))
    return ["\n".join(lines)]


def read_text(p: str) -> str:
    """PDF / DOCX 全文。

    PDF 分页必须 "\\n".join，用 "" 会把跨页两行粘成一行、吃掉行首锚点。
    """
    return "\n".join(read_pages(p))


# ---------- 表格行（清洗 / 锚点 / 切分共用）----------


def is_table_line(s: str) -> bool:
    """Markdown 表行判据：整行去空白后以 `|` 开头并以 `|` 结尾。"""
    t = s.strip()
    return len(t) >= 2 and t.startswith("|") and t.endswith("|") and "\n" not in t


def mask_table_lines(text: str) -> str:
    """把 Markdown 表行替换为等长 `!`（保留换行与偏移），供锚点正则做结构保护。

    不能用空格：三个锚点正则的行首都写成 `^\\s*`，空格会被跨行吞掉，
    把表行下一行的「第X条」误当成表行内部的锚点。
    """
    parts = text.split("\n")
    return "\n".join("!" * len(x) if is_table_line(x) else x for x in parts)


# ---------- 锚点（SPEC §3）----------

CN = "一二三四五六七八九十百零〇"
RE_HEAD = re.compile(rf"^\s*第([{CN}\d]+)条", re.M)
RE_DUN = re.compile(r"^\s*([一二三四五六七八九十]+)、", re.M)
RE_BARE = re.compile(r"^\s*(\d+(?:\.\d+)+)(?![\.\d])\s*[\s　]?(?=\S)", re.M)

MIN_HEAD = 3        # 「第X条」最低命中数
MIN_DUN = 2         # 「一、」最低命中数
MIN_BARE = 3        # 「X.Y.Z」最低命中数

# 行首「第X条」的假锚点：PDF 会在「《期货交易管理条例》\n第八十二条」这种地方断行，
# 行首的条号其实是**援引别的法规**，不是本文条款。判据取最窄的一种——前一行的末尾
# 是书名号收尾。实测全库只影响 2 份，且逐一核对确认那两处都是援引：
#   CSRC-020 股票期权交易试点管理办法  第八十二条 → 援引《期货交易管理条例》
#   PBC-057 人行公告〔2026〕第25号       第三十一条 → 援引《征信机构管理办法》
# 更宽的判据（前一行非句末标点即剔除）会误杀 111/118 份的真条款，已弃用。见 SPEC §3.6。
REF_TAIL = re.compile(r"》\s*$")

_CN_DIGIT = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8,
             "九": 9, "零": 0, "〇": 0}


def cn2int(s: str) -> int:
    """中文数字转阿拉伯（SPEC §2.2）。条号量级 ≤ 千，够用。"""
    if s.isdigit():
        return int(s)
    total = num = 0
    for ch in s:
        if ch in _CN_DIGIT:
            num = _CN_DIGIT[ch]
        elif ch in "十百千":
            total += (num or 1) * {"十": 10, "百": 100, "千": 1000}[ch]
            num = 0
    return total + num


def head_articles(text: str) -> set[str]:
    """行首「第X条」的条号集合（去重），剔掉跨行断句造成的援引假锚点；表格行已屏蔽。"""
    masked = mask_table_lines(text)
    out: set[str] = set()
    for m in RE_HEAD.finditer(masked):
        if REF_TAIL.search(masked[: m.start()]):
            continue
        out.add(m.group(1))
    return out


def detect_scheme(text: str) -> tuple[str, int]:
    """返回 (clause_scheme, clause_count)。有序判定，先命中者胜；表格行不参与计数。

    「第X条」必须过 MIN_HEAD 这一关才作数。没有门槛时，正文里孤零零一处行首
    「第X条」就能压过几百个「1.1」式条号：北交所、深交所创业板两份上市规则
    各有 1 处这样的行首命中，154 页整篇被当成 1 个切分单元。见 SPEC §3.4。
    """
    masked = mask_table_lines(text)
    head = head_articles(text)
    if len(head) >= MIN_HEAD:
        return "第X条", len(head)
    dun = RE_DUN.findall(masked)
    if len(dun) >= MIN_DUN:
        return "一、二、三", len(dun)
    bare = set(RE_BARE.findall(masked))
    if len(bare) >= MIN_BARE:
        return "X.Y.Z", len(bare)
    return "无", 0


def anchor_spans(text: str, scheme: str) -> list[tuple[str, str, int]]:
    """给切分器用：按出现次序返回 [(clause_id 后缀, 锚点原文, 起始偏移)]。

    与 detect_scheme 同一套正则、同一套去重口径，保证「数的」和「切的」一致。
    偏移指向锚点起点，供调用方切片；表格行已用 mask_table_lines 屏蔽。
    """
    masked = mask_table_lines(text)
    out: list[tuple[str, str, int]] = []
    if scheme == "第X条":
        seen: set[str] = set()
        for m in RE_HEAD.finditer(masked):
            if REF_TAIL.search(masked[: m.start()]):
                continue
            if m.group(1) in seen:      # 去重，与 head_articles 口径一致
                continue
            seen.add(m.group(1))
            out.append((f"A{cn2int(m.group(1))}", m.group(0).strip(), m.start()))
    elif scheme == "一、二、三":
        # 用出现次序编号，与 detect_scheme 的 len(dun) 口径一致
        for i, m in enumerate(RE_DUN.finditer(masked), 1):
            out.append((f"S{i}", m.group(0).strip(), m.start()))
    elif scheme == "X.Y.Z":
        seen = set()
        for m in RE_BARE.finditer(masked):
            if m.group(1) in seen:
                continue
            seen.add(m.group(1))
            out.append((m.group(1), m.group(1), m.start()))
    return out
