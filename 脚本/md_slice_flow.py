"""Markdown 十步切片流程：解析 → 清洗 → 标题树 → 路由 → 组块 → 二次切 → 上下文 → ID → 输出 → 校验。"""
from __future__ import annotations

import json
import os
import re
from collections import Counter
from typing import Any

LONG_CHAR = max(100, int(os.environ.get("MD_LONG_CHAR", "1000")))
GENERAL_CHAR = max(100, int(os.environ.get("MD_GENERAL_CHARS", "500")))
OVERLAP = max(0, min(int(os.environ.get("MD_OVERLAP", "80")), LONG_CHAR - 1))
SHORT_CHAR = max(0, int(os.environ.get("MD_SHORT_CHAR", "30")))

CN = "一二三四五六七八九十百零〇"
RE_HEADING = re.compile(r"^(#{1,6})[ \t]+(.*)$")
RE_CLAUSE = re.compile(rf"^第([{CN}\d]+)条")
RE_DUN = re.compile(rf"^([{CN}\d]+)[、．.]")
RE_CN_BARE = re.compile(rf"^([{CN}]+)$")
RE_BARE = re.compile(r"^(\d+(?:\.\d+)+)(?![.\d])")
RE_PAREN_NUM = re.compile(rf"^[（(]([{CN}\d]+)[）)]")
RE_CHAPTER = re.compile(rf"^第[{CN}\d]+章")
RE_SECTION = re.compile(rf"^第[{CN}\d]+节")
RE_BOLD_CLAUSE = re.compile(rf"^\*\*(第[{CN}\d]+条)\*\*[ \t　]*(.*)$")
RE_BOLD_HEADING = re.compile(r"^\*\*(.+?)\*\*[ \t　]*$")
RE_PART_TITLE = re.compile(rf"^(?:配套制度|附件)\s*[{CN}\d]*[：:]?|^第[{CN}\d]+[编部分]")
RE_APPENDIX = re.compile(rf"^(?:附录|附[{CN}\d]+(?:[：:、\s]|$))")
RE_REFERENCES = re.compile(r"^(?:参考文献|参考资料)$")
RE_HTML_ANCHOR = re.compile(r"^(?:<a\b[^>]*>\s*</a>\s*)+$", re.I)
RE_HTML_A = re.compile(r"<a\b[^>]*>\s*</a>", re.I)
RE_BR = re.compile(r"<br\s*/?>", re.I)
RE_ZERO_WIDTH = re.compile(r"[​-‏‪-‮﻿⁠]")
RE_CAPTION = re.compile(r"^(?:表|附表)\s*[A-Za-z一二三四五六七八九十百零〇\d]+(?:[.．]\d+)*")
RE_LIST = re.compile(r"^(?:[-*+]\s+|\d+[.)、]\s+|[（(][一二三四五六七八九十\d]+[）)]\s*)")
RE_IMAGE = re.compile(r"^!\[[^\]]*\]\([^)]*\)\s*$")
RE_FENCE = re.compile(r"^```")

# 表格与中文数字是 Markdown 侧的纯文本工具。以前从 _kb 借用，连带把
# docx / fitz 拖进了切片进程；Markdown 流水线不该依赖 PDF/DOCX 解析器，
# 所以在这里保留同一份实现（行为必须与 _kb 逐字一致）。
ROW_MARK = "|"
_CN_DIGIT = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8,
             "九": 9, "零": 0, "〇": 0}


def is_table_line(s: str) -> bool:
    """表行判据：去掉行首空白后以 `|` 开头。"""
    return s.lstrip().startswith(ROW_MARK)


def normalize_cell(value: str) -> str:
    """单元格空白规范化；中文换行缝隙不留空格，英文和数字间距保留。"""
    text = " ".join(str(value or "").split())
    return re.sub(r"(?<=[一-鿿])[ \t]+(?=[一-鿿])", "", text)


def table_cells(line: str) -> list[str]:
    if not is_table_line(line):
        return []
    body = line.lstrip()[1:].rstrip()
    if body.endswith(ROW_MARK):
        body = body[:-1]
    return [normalize_cell(c) for c in re.split(r"(?<!\\)\s*\|\s*", body)]


def cn2int(s: str) -> int:
    """中文数字转阿拉伯。条号量级 ≤ 千，够用。"""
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


def is_part_title(text: str) -> bool:
    label = _clean_text(text)
    return label not in {"附件", "配套制度"} and bool(RE_PART_TITLE.match(label))


def is_structural_boundary(block: dict[str, Any]) -> bool:
    if block["type"] != "heading":
        return False
    label = _clean_text(block["text"])
    return (is_part_title(label) or label in {"附件", "配套制度"}
            or bool(RE_APPENDIX.match(label)) or bool(RE_REFERENCES.match(label)))


def _clean_text(value: str) -> str:
    value = RE_ZERO_WIDTH.sub("", value)
    value = RE_HTML_A.sub("", value)
    value = RE_BR.sub("\n", value)
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t　]+", " ", line).strip() for line in value.split("\n")]
    return "\n".join(line for line in lines if line).strip()


def _cell(value: str) -> str:
    return _clean_text(value).replace("|", r"\|")


def _render_table(headers: list[str], rows: list[list[str]]) -> str:
    width = max([len(headers)] + [len(row) for row in rows] + [0])
    if not width:
        return ""
    headers = list(headers) + [""] * (width - len(headers))
    lines = []
    if any(headers):
        lines.append("| " + " | ".join(_cell(x).replace("\n", "<br>") for x in headers) + " |")
        lines.append("| " + " | ".join("---" for _ in headers) + " |")
    for row in rows:
        row = list(row) + [""] * (width - len(row))
        lines.append("| " + " | ".join(_cell(x).replace("\n", "<br>") for x in row) + " |")
    return "\n".join(lines)


def is_table_separator(line: str) -> bool:
    cells = [cell.strip() for cell in table_cells(line) if cell.strip()]
    return bool(cells) and all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells)


def _table_from_lines(lines: list[str]) -> tuple[list[str], list[list[str]]]:
    parsed = [(index, table_cells(line)) for index, line in enumerate(lines)]
    parsed = [(index, row) for index, row in parsed if any(cell.strip() for cell in row)]
    if len(parsed) >= 2 and is_table_separator(lines[parsed[1][0]]):
        return parsed[0][1], [row for _, row in parsed[2:]]
    return [], [row for _, row in parsed]


def _table_source_lines(lines: list[str], start: int) -> list[int]:
    parsed = [(index, table_cells(line)) for index, line in enumerate(lines)]
    parsed = [(index, row) for index, row in parsed if any(cell.strip() for cell in row)]
    return [start + index for index, _ in parsed]


def _cleaned_source_lines(lines: list[str], start: int) -> list[int]:
    sources: list[int] = []
    for index, raw in enumerate(lines):
        value = _clean_text(raw)
        if value:
            sources.extend([start + index] * len(value.split("\n")))
    return sources


def parse_markdown(text: str) -> list[dict[str, Any]]:
    """第 1 步：只识别结构，不决定切片。"""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    blocks: list[dict[str, Any]] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        start = i + 1
        if not line.strip():
            i += 1
            continue
        if RE_FENCE.match(line.lstrip()):
            lang = line.lstrip()[3:].strip()
            i += 1
            code: list[str] = []
            while i < len(lines) and not RE_FENCE.match(lines[i].lstrip()):
                code.append(lines[i])
                i += 1
            if i < len(lines):
                i += 1
            blocks.append({"block_id": f"B{len(blocks) + 1:04d}", "type": "code",
                           "text": "\n".join(code), "language": lang,
                           "source_line_start": start, "source_line_end": i})
            continue
        heading = RE_HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            label = _clean_text(heading.group(2).rstrip("#").strip())
            split = _split_long_anchor_heading(label)
            if split:
                anchor_text, body = split
                blocks.append({"block_id": f"B{len(blocks) + 1:04d}", "type": "heading",
                               "level": level, "text": anchor_text, "synthetic": True,
                               "source_line_start": start, "source_line_end": start})
                blocks.append({"block_id": f"B{len(blocks) + 1:04d}", "type": "paragraph",
                               "text": body, "source_lines": [start] * len(body.split("\n")),
                               "source_line_start": start, "source_line_end": start})
            else:
                blocks.append({"block_id": f"B{len(blocks) + 1:04d}", "type": "heading",
                               "level": level, "text": label,
                               "source_line_start": start, "source_line_end": start})
            i += 1
            continue
        bold = RE_BOLD_CLAUSE.match(line.strip())
        if bold:
            blocks.append({"block_id": f"B{len(blocks) + 1:04d}", "type": "heading",
                           "level": 6, "text": bold.group(1), "synthetic": True,
                           "source_line_start": start, "source_line_end": start})
            if bold.group(2).strip():
                body = bold.group(2).strip()
                blocks.append({"block_id": f"B{len(blocks) + 1:04d}", "type": "paragraph",
                               "text": body,
                               "source_lines": _cleaned_source_lines([body], start),
                               "source_line_start": start, "source_line_end": start})
            i += 1
            continue
        bold_heading = RE_BOLD_HEADING.match(line.strip())
        if bold_heading:
            label = _clean_text(bold_heading.group(1))
            if label and len(label) <= 80 and not any(ch in label for ch in "。；;！？!?"):
                role = "part" if is_part_title(label) else "context"
                blocks.append({"block_id": f"B{len(blocks) + 1:04d}", "type": "heading",
                               "level": 2 if role == "part" else 3, "text": label,
                               "synthetic": True, "heading_role": role,
                               "source_line_start": start, "source_line_end": start})
                i += 1
                continue
        if is_table_line(line):
            table_lines = []
            while i < len(lines) and is_table_line(lines[i]):
                table_lines.append(lines[i])
                i += 1
            headers, rows = _table_from_lines(table_lines)
            block = {"block_id": f"B{len(blocks) + 1:04d}", "type": "table",
                     "headers": headers, "rows": rows,
                     "text": _render_table(headers, rows),
                     "source_lines": _table_source_lines(table_lines, start),
                     "source_line_start": start, "source_line_end": i}
            if blocks and RE_CAPTION.match(blocks[-1]["text"]) and not any(
                    ch in blocks[-1]["text"] for ch in "。；;") and (
                    blocks[-1]["type"] == "paragraph"
                    or (blocks[-1]["type"] == "heading" and blocks[-1].get("synthetic"))):
                caption = blocks.pop()
                block["caption"] = caption["text"]
                block["caption_source_lines"] = caption.get("source_lines") or list(range(
                    caption["source_line_start"], caption["source_line_end"] + 1))
                block["source_line_start"] = caption["source_line_start"]
            blocks.append(block)
            continue
        if RE_HTML_ANCHOR.match(line.strip()):
            blocks.append({"block_id": f"B{len(blocks) + 1:04d}", "type": "html",
                           "text": line.strip(), "source_line_start": start,
                           "source_line_end": start})
            i += 1
            continue
        if line.lstrip().startswith(">"):
            quote = []
            while i < len(lines) and lines[i].lstrip().startswith(">"):
                quote.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            blocks.append({"block_id": f"B{len(blocks) + 1:04d}", "type": "quote",
                           "text": "\n".join(_clean_text(value) for value in quote),
                           "source_lines": _cleaned_source_lines(quote, start),
                           "source_line_start": start, "source_line_end": i})
            continue
        if RE_LIST.match(line.strip()):
            items = []
            while i < len(lines) and RE_LIST.match(lines[i].strip()):
                items.append(lines[i].strip())
                i += 1
            blocks.append({"block_id": f"B{len(blocks) + 1:04d}", "type": "list",
                           "text": "\n".join(items),
                           "source_lines": _cleaned_source_lines(items, start),
                           "source_line_start": start, "source_line_end": i})
            continue
        if RE_IMAGE.match(line.strip()):
            blocks.append({"block_id": f"B{len(blocks) + 1:04d}", "type": "image",
                           "text": line.strip(), "source_line_start": start,
                           "source_line_end": start})
            i += 1
            continue
        para = [line.strip()]
        i += 1
        while i < len(lines):
            nxt = lines[i]
            if (not nxt.strip() or RE_HEADING.match(nxt) or is_table_line(nxt)
                    or RE_BOLD_CLAUSE.match(nxt.strip()) or RE_BOLD_HEADING.match(nxt.strip())
                    or RE_HTML_ANCHOR.match(nxt.strip()) or nxt.lstrip().startswith(">")
                    or RE_LIST.match(nxt.strip())
                    or RE_IMAGE.match(nxt.strip()) or RE_FENCE.match(nxt.lstrip())):
                break
            para.append(nxt.strip())
            i += 1
        blocks.append({"block_id": f"B{len(blocks) + 1:04d}", "type": "paragraph",
                       "text": "\n".join(para),
                       "source_lines": _cleaned_source_lines(para, start),
                       "source_line_start": start, "source_line_end": i})
    for index, block in enumerate(blocks, 1):
        block["block_id"] = f"B{index:04d}"
    return blocks


def clean_blocks(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """第 2 步：只清洗块内文本，不修改源 Markdown。"""
    out: list[dict[str, Any]] = []
    toc_level: int | None = None
    for source in blocks:
        block = dict(source)
        if block["type"] == "heading":
            label = re.sub(r"\s+", "", block["text"]).lower()
            if toc_level is not None and (
                    block["level"] <= toc_level or title_anchor(block["text"])
                    or RE_CHAPTER.match(block["text"]) or RE_SECTION.match(block["text"])):
                toc_level = None
            elif label in {"目录", "contents"}:
                toc_level = block["level"]
                continue
        if toc_level is not None:
            continue
        if block["type"] == "html" and RE_HTML_ANCHOR.match(block["text"].strip()):
            continue
        block["text"] = _clean_text(block.get("text", ""))
        if block["type"] == "table":
            old_header_count = 2 if any(block.get("headers", [])) else 0
            source_lines = block.get("source_lines", [])
            row_sources = source_lines[old_header_count:]
            block["headers"] = [_clean_text(x) for x in block.get("headers", [])]
            block["rows"] = [[_clean_text(x) for x in row] for row in block.get("rows", [])]
            kept_rows = [(row, line) for row, line in zip(block["rows"], row_sources)
                         if any(row)]
            block["rows"] = [row for row, _ in kept_rows]
            new_header_count = 2 if any(block["headers"]) else 0
            if source_lines:
                block["source_lines"] = (source_lines[:new_header_count]
                                         + [line for _, line in kept_rows])
            block["text"] = _render_table(block["headers"], block["rows"])
        if not block.get("text") and block["type"] != "table":
            continue
        out.append(block)
    return out


def build_heading_tree(blocks: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """第 3 步：建立标题树，并给每个块附标题路径与章节上下文。"""
    roots: list[dict[str, Any]] = []
    nodes: dict[str, dict[str, Any]] = {}
    stack: list[dict[str, Any]] = []
    chapter = section = part_title = None
    attachment_pending = False
    annotated: list[dict[str, Any]] = []
    for source in blocks:
        block = dict(source)
        if block["type"] == "heading":
            level = block["level"]
            while stack and stack[-1]["level"] >= level:
                stack.pop()
            node = {"block_id": block["block_id"], "text": block["text"],
                    "level": level, "children": []}
            nodes[block["block_id"]] = node
            if stack:
                stack[-1]["children"].append(node)
            else:
                roots.append(node)
            stack.append(node)
            anchor = title_anchor(block["text"])
            label = block["text"]
            promote_attachment = (attachment_pending and level > 2 and not anchor
                                  and not is_structural_boundary(block))
            if attachment_pending and not promote_attachment:
                attachment_pending = False
            if label in {"附件", "配套制度"}:
                attachment_pending = True
                part_title = None
                chapter, section = None, None
            elif promote_attachment:
                part_title = label
                chapter, section = None, None
                attachment_pending = False
            elif (block.get("heading_role") == "part"
                  or (level <= 2 and label.startswith(("附件", "配套制度"))
                      and is_part_title(label))):
                part_title = label
                chapter, section = None, None
            elif RE_CHAPTER.match(label):
                chapter, section = label, None
            elif RE_SECTION.match(label):
                section = label
            elif level == 2 and not anchor and not block.get("synthetic"):
                chapter, section = label, None
            elif level > 2 and not anchor and block.get("heading_role") != "part":
                section = label
        block["heading_path"] = [node["text"] for node in stack]
        block["chapter"] = " ".join(x for x in (chapter, section) if x) or None
        block["part_title"] = part_title
        annotated.append(block)
    numeric_headings: dict[str, str] = {}
    for block in annotated:
        if block["type"] != "heading":
            continue
        block["has_children"] = bool(nodes[block["block_id"]]["children"])
        anchor = title_anchor(block["text"])
        if anchor and anchor[0] == "bare":
            numeric_headings[anchor[1]] = block["text"]
    numeric_parents = {".".join(number.split(".")[:i])
                       for number in numeric_headings
                       for i in range(1, len(number.split(".")))}
    for block in annotated:
        if block["type"] != "heading":
            continue
        anchor = title_anchor(block["text"])
        if not anchor or anchor[0] != "bare":
            continue
        number = anchor[1]
        parts = number.split(".")
        block["has_children"] = block["has_children"] or number in numeric_parents
        ancestors = [numeric_headings[".".join(parts[:i])]
                     for i in range(1, len(parts))
                     if ".".join(parts[:i]) in numeric_headings]
        if ancestors:
            block["heading_path"] = block["heading_path"][:-1] + ancestors + [block["text"]]
    return annotated, {"roots": roots}


def _anchor_match(text: str) -> tuple[str, re.Match[str]] | None:
    text = _clean_text(text).strip("* ")
    for kind, pattern in (("head", RE_CLAUSE), ("bare", RE_BARE),
                          ("dun", RE_DUN), ("paren", RE_PAREN_NUM),
                          ("dun", RE_CN_BARE)):
        match = pattern.match(text)
        if match:
            return kind, match
    return None


def title_anchor(text: str) -> tuple[str, str] | None:
    found = _anchor_match(text)
    return (found[0], found[1].group(1)) if found else None


def _split_long_anchor_heading(text: str) -> tuple[str, str] | None:
    if len(text) <= 80 or not any(ch in text for ch in "。；;！？!?：:"):
        return None
    found = _anchor_match(text)
    if not found:
        return None
    match = found[1]
    body = _clean_text(text[match.end():])
    return (_clean_text(text[:match.end()]), body) if body else None


def choose_slicer(blocks: list[dict[str, Any]]) -> str:
    """第 4 步：Laws / Table / Title / One / General 自动路由。"""
    anchors = [(b, title_anchor(b["text"])) for b in blocks
               if b["type"] == "heading" and title_anchor(b["text"])]
    strong_anchor = any(info[0] in {"head", "bare"} for _, info in anchors)
    tables = [b for b in blocks if b["type"] == "table"]
    total = sum(len(b.get("text", "")) for b in blocks)
    table_chars = sum(len(b.get("text", "")) for b in tables)
    if tables and total and table_chars * 2 >= total and not strong_anchor:
        return "table"
    if len(anchors) >= 2 or strong_anchor:
        return "laws"
    if len(anchors) == 1 and anchors[0][0]["level"] >= 3:
        return "laws"
    if any(b["type"] == "heading" and b["level"] > 1 for b in blocks):
        return "title"
    if total <= GENERAL_CHAR:
        return "one"
    return "general"


def _block_text(block: dict[str, Any]) -> str:
    if block["type"] == "heading":
        return block["text"]
    if block["type"] == "table" and block.get("caption"):
        return f"{block['caption']}\n{block.get('text', '')}"
    return block.get("text", "")


def _append_source_map(source_map: list[dict[str, Any]], block: dict[str, Any],
                       text: str, offset: int) -> None:
    line_aligned = block["type"] in {"heading", "paragraph", "list", "quote", "table"}
    if not line_aligned:
        source_map.append({"start": offset, "end": offset + len(text),
                           "block_id": block["block_id"],
                           "line_start": block["source_line_start"],
                           "line_end": block["source_line_end"]})
        return

    def append_lines(value: str, sources: list[int], start: int) -> int:
        line_offset = start
        for index, line in enumerate(value.split("\n")):
            fallback = sources[min(index, len(sources) - 1)] if sources else 0
            source_line = sources[index] if index < len(sources) else fallback
            source_map.append({"start": line_offset, "end": line_offset + len(line),
                               "block_id": block["block_id"],
                               "line_start": source_line, "line_end": source_line})
            line_offset += len(line) + 1
        return line_offset

    caption = block.get("caption") if block["type"] == "table" else None
    if caption and text.startswith(f"{caption}\n"):
        caption_sources = block.get("caption_source_lines") or [block["source_line_start"]]
        offset = append_lines(caption, caption_sources, offset)
        text = text[len(caption) + 1:]
    if block["type"] == "table":
        sources = block.get("source_lines") or []
        if not sources:
            sources = list(range(block["source_line_start"] + int(bool(caption)),
                                 block["source_line_end"] + 1))
        append_lines(text, sources, offset)
        return
    sources = block.get("source_lines") or list(range(
        block["source_line_start"], block["source_line_end"] + 1))
    append_lines(text, sources, offset)


def _make_unit(blocks: list[dict[str, Any]], kind: str, unit_no: int,
               anchor: dict[str, Any] | None = None, suffix: str | None = None,
               table: dict[str, Any] | None = None) -> dict[str, Any]:
    content = [b for b in blocks if b.get("text")]
    last = content[-1] if content else {}
    text_parts = [_block_text(b) for b in content]
    joined = "\n".join(text_parts)
    leading = len(joined) - len(joined.lstrip())
    text = joined.strip()
    table_chars = sum(len(b.get("text", "")) for b in content if b["type"] == "table")
    first_table = table or next((b for b in content if b["type"] == "table"), None)
    if table is None and table_chars and table_chars * 2 >= len(text):
        table = first_table
    caption = (first_table or {}).get("caption")
    captions = list(dict.fromkeys(
        block["caption"] for block in content
        if block["type"] == "table" and block.get("caption")))
    source_map: list[dict[str, Any]] = []
    offset = leading
    for block, part in zip(content, text_parts):
        _append_source_map(source_map, block, part, offset)
        offset += len(part) + 1
    return {
        "unit_no": unit_no,
        "kind": kind,
        "suffix": suffix or f"G{unit_no}",
        "text": text,
        "anchor": anchor,
        "clause_no": _clause_no(anchor) if anchor else (caption or ""),
        "clause_index": _clause_index(anchor, unit_no),
        "chapter": (anchor or {}).get("chapter") or last.get("chapter"),
        "part_title": (anchor or {}).get("part_title") or last.get("part_title"),
        "heading_path": (anchor or {}).get("heading_path") or last.get("heading_path", []),
        "caption": caption,
        "captions": captions,
        "table": table,
        "heading_only": bool(content) and all(b["type"] == "heading" for b in content),
        "source_map": source_map,
        "source_block_ids": [b["block_id"] for b in content],
        "source_line_start": min((b["source_line_start"] for b in content), default=0),
        "source_line_end": max((b["source_line_end"] for b in content), default=0),
    }


def _clause_no(anchor: dict[str, Any] | None) -> str:
    if not anchor:
        return ""
    kind, num = anchor["kind"], anchor["number"]
    return f"第{num}条" if kind == "head" else num


def _clause_index(anchor: dict[str, Any] | None, fallback: int) -> int:
    if not anchor:
        return fallback
    if anchor["kind"] == "bare":
        return fallback
    try:
        return cn2int(anchor["number"])
    except (TypeError, ValueError):
        return fallback


def _pack_general(blocks: list[dict[str, Any]], start_no: int) -> list[dict[str, Any]]:
    units: list[dict[str, Any]] = []
    buf: list[dict[str, Any]] = []
    size = 0
    for block in blocks:
        if block["type"] == "heading":
            continue
        text = _block_text(block)
        if not text:
            continue
        if buf and size + len(text) + 1 > GENERAL_CHAR:
            units.append(_make_unit(buf, "general", start_no + len(units)))
            buf, size = [], 0
        buf.append(block)
        size += len(text) + 1
    if buf:
        units.append(_make_unit(buf, "general", start_no + len(units)))
    return units


def _merge_parent_headings(units: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    for source in units:
        unit = dict(source)
        if merged:
            parent = merged[-1]
            anchor = parent.get("anchor") or {}
            if (parent.get("heading_only") and anchor.get("has_children")
                    and unit["kind"] == "clause"
                    and anchor.get("heading") in unit.get("heading_path", [])):
                merged.pop()
                unit["text"] = f"{parent['text']}\n{unit['text']}".strip()
                unit["source_block_ids"] = (parent["source_block_ids"]
                                            + unit["source_block_ids"])
                shift = len(parent["text"]) + 1
                unit["source_map"] = parent.get("source_map", []) + [
                    {**span, "start": span["start"] + shift,
                     "end": span["end"] + shift}
                    for span in unit.get("source_map", [])]
                unit["source_line_start"] = min(parent["source_line_start"],
                                                unit["source_line_start"])
                unit["source_line_end"] = max(parent["source_line_end"],
                                              unit["source_line_end"])
                unit["heading_only"] = parent["heading_only"] and unit["heading_only"]
        merged.append(unit)
    return merged


def make_semantic_units(blocks: list[dict[str, Any]], slicer: str) -> list[dict[str, Any]]:
    """第 5 步：按语义单元组块，不按 Markdown 行切。"""
    if slicer == "laws":
        anchors = [(i, b, title_anchor(b["text"])) for i, b in enumerate(blocks)
                   if b["type"] == "heading" and title_anchor(b["text"])]
        if not anchors:
            return _pack_general(blocks, 1)
        units = _pack_general(blocks[:anchors[0][0]], 1)
        for offset, (pos, block, anchor) in enumerate(anchors, 1):
            end = anchors[offset][0] if offset < len(anchors) else len(blocks)
            clause_selected = [block]
            section_selected: list[dict[str, Any]] | None = None
            segments: list[tuple[str, list[dict[str, Any]]]] = []
            for candidate in blocks[pos + 1:end]:
                if is_structural_boundary(candidate):
                    if clause_selected:
                        segments.append(("clause", clause_selected))
                    clause_selected = []
                    if section_selected and any(b["type"] != "heading" for b in section_selected):
                        segments.append(("appendix", section_selected))
                    section_selected = [candidate]
                elif section_selected is not None:
                    section_selected.append(candidate)
                elif candidate["type"] == "heading" and not title_anchor(candidate["text"]) and (
                        candidate.get("heading_role") == "part" or candidate["level"] <= 2
                        or RE_CHAPTER.match(candidate["text"])
                        or RE_SECTION.match(candidate["text"])):
                    continue
                else:
                    clause_selected.append(candidate)
            if clause_selected:
                segments.append(("clause", clause_selected))
            if section_selected and any(b["type"] != "heading" for b in section_selected):
                segments.append(("appendix", section_selected))
            kind, num = anchor
            if kind == "head":
                suffix = f"A{cn2int(num)}"
            elif kind == "bare":
                suffix = num
            else:
                suffix = f"S{cn2int(num)}"
            for segment_kind, selected in segments:
                if segment_kind == "clause":
                    units.append(_make_unit(
                        selected, "clause", len(units) + 1,
                        anchor={"kind": kind, "number": num,
                                "heading": block["text"],
                                "has_children": block.get("has_children", False),
                                "chapter": block.get("chapter"),
                                "part_title": block.get("part_title"),
                                "heading_path": block.get("heading_path", [])},
                        suffix=suffix))
                else:
                    appendix_no = sum(u["suffix"].startswith("AP") for u in units) + 1
                    units.append(_make_unit(selected, "appendix", len(units) + 1,
                                            suffix=f"AP{appendix_no}"))
        return _merge_parent_headings(units)
    if slicer == "table":
        units: list[dict[str, Any]] = []
        pending: list[dict[str, Any]] = []
        for block in blocks:
            if block["type"] == "table":
                caption = "\n".join(b.get("text", "") for b in pending
                                    if b["type"] != "heading").strip()
                attach_caption = (caption and len(caption) <= 80
                                  and not any(ch in caption for ch in "。；;！？!?"))
                content = pending + [block] if attach_caption else [block]
                if pending and not attach_caption:
                    units.extend(_pack_general(pending, len(units) + 1))
                pending = []
                units.append(_make_unit(content, "table", len(units) + 1,
                                        suffix=f"T{sum(u['kind'] == 'table' for u in units) + 1}",
                                        table=block))
            elif block["type"] != "heading" or block["level"] > 1:
                pending.append(block)
        if pending:
            units.extend(_pack_general(pending, len(units) + 1))
        return units
    if slicer == "title":
        heads = [i for i, b in enumerate(blocks)
                 if b["type"] == "heading" and b["level"] > 1]
        if not heads:
            return [_make_unit(blocks, "document", 1, suffix="O1")]
        units = _pack_general(blocks[:heads[0]], 1)
        for offset, pos in enumerate(heads):
            end = heads[offset + 1] if offset + 1 < len(heads) else len(blocks)
            units.append(_make_unit(blocks[pos:end], "section", len(units) + 1,
                                    suffix=f"H{offset + 1}"))
        return units
    if slicer == "one":
        return [_make_unit(blocks, "document", 1, suffix="O1")]
    return _pack_general(blocks, 1)


def _caption_matches(lines: list[str], captions: list[str]) -> list[tuple[int, int, str]]:
    matches: list[tuple[int, int, str]] = []
    for index in range(len(lines)):
        for caption in captions:
            parts = caption.split("\n")
            end = index + len(parts)
            if (lines[index:end] == parts and end < len(lines)
                    and is_table_line(lines[end])):
                matches.append((index, len(parts), caption))
    return matches


def _pack_lines(text: str, captions: list[str]) -> list[tuple[str, int, int]]:
    pieces: list[tuple[str, int, int]] = []
    buf: list[tuple[str, int, int]] = []
    header: list[tuple[str, int, int]] = []
    caption_header: list[tuple[str, int, int]] = []
    in_table = False
    at_header = False
    header_ready = False
    size = 0

    def emit(items: list[tuple[str, int, int]]) -> None:
        if items:
            pieces.append(("\n".join(line for line, _, _ in items),
                           items[0][1], items[-1][2]))

    lines = text.split("\n")
    spans: list[tuple[str, int, int]] = []
    offset = 0
    for line in lines:
        spans.append((line, offset, offset + len(line)))
        offset += len(line) + 1
    caption_lengths: dict[int, int] = {}
    for index, length, _ in _caption_matches(lines, captions):
        caption_lengths[index] = max(caption_lengths.get(index, 0), length)

    index = 0
    while index < len(lines):
        if index in caption_lengths:
            length = caption_lengths[index]
            caption_spans = spans[index:index + length]
            caption_size = sum(len(line) + 1 for line, _, _ in caption_spans)
            if buf and size + caption_size > LONG_CHAR:
                emit(buf)
                buf, size = [], 0
            buf.extend(caption_spans)
            size += caption_size
            header = list(caption_spans)
            caption_header = list(caption_spans)
            in_table, at_header, header_ready = False, True, False
            index += length
            continue

        line = lines[index]
        line_span = spans[index]
        index += 1
        table_line = is_table_line(line)
        if not table_line and len(line) > LONG_CHAR:
            emit(buf)
            step = LONG_CHAR - OVERLAP
            for start in range(0, len(line), step):
                pieces.append((line[start:start + LONG_CHAR],
                               line_span[1] + start,
                               line_span[1] + min(start + LONG_CHAR, len(line))))
                if start + LONG_CHAR >= len(line):
                    break
            buf, size, header, caption_header = [], 0, [], []
            in_table, at_header, header_ready = False, False, False
            continue
        new_table = table_line and not in_table
        if new_table:
            caption_prefix = at_header and bool(caption_header)
            header = header + [line_span] if caption_prefix else [line_span]
            if not caption_prefix:
                caption_header = []
            at_header, header_ready = True, False
        elif table_line and at_header:
            if not header_ready and is_table_separator(line):
                header.append(line_span)
                header_ready, at_header = True, False
            else:
                at_header = False
                if not header_ready:
                    header = list(caption_header)
        elif not table_line:
            at_header = False
        in_table = table_line
        if buf and size + len(line) + 1 > LONG_CHAR:
            trailing_caption: list[tuple[str, int, int]] = []
            if (table_line and caption_header and len(buf) >= len(caption_header)
                    and buf[-len(caption_header):] == caption_header):
                trailing_caption = buf[-len(caption_header):]
                del buf[-len(caption_header):]
            emit(buf)
            prefix = list(header) if table_line else []
            if (trailing_caption and prefix[:len(trailing_caption)]
                    != trailing_caption):
                prefix = trailing_caption + prefix
            if prefix and prefix[-1][1] == line_span[1]:
                prefix.pop()
            if sum(len(x) + 1 for x, _, _ in prefix) + len(line) + 1 > LONG_CHAR:
                prefix = []
            buf = prefix
            size = sum(len(x) + 1 for x, _, _ in buf)
        buf.append(line_span)
        size += len(line) + 1
    emit(buf)
    return pieces


def _source_bounds(unit: dict[str, Any], start: int, end: int) -> tuple[list[str], int, int]:
    spans = [span for span in unit.get("source_map", [])
             if span["start"] < end and span["end"] > start]
    if not spans:
        return (unit["source_block_ids"], unit["source_line_start"], unit["source_line_end"])
    return (list(dict.fromkeys(span["block_id"] for span in spans)),
            min(span["line_start"] for span in spans),
            max(span["line_end"] for span in spans))


def split_long_units(units: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """第 6 步：超长文字滑窗；表格按整行装箱并重复表头。"""
    pieces: list[dict[str, Any]] = []
    for unit in units:
        has_table = unit.get("table") is not None or any(
            is_table_line(line) for line in unit["text"].split("\n"))
        if len(unit["text"]) <= LONG_CHAR:
            parts = [(unit["text"], 0, len(unit["text"]))]
        elif has_table:
            parts = _pack_lines(unit["text"], unit.get("captions", []))
        else:
            step = LONG_CHAR - OVERLAP
            parts = []
            for start in range(0, len(unit["text"]), step):
                raw = unit["text"][start:start + LONG_CHAR]
                text = raw.strip()
                if text:
                    left = len(raw) - len(raw.lstrip())
                    parts.append((text, start + left, start + len(raw.rstrip())))
                if start + LONG_CHAR >= len(unit["text"]):
                    break
        for part_no, (text, start, end) in enumerate(parts, 1):
            piece = dict(unit)
            piece["text"] = text
            piece["part_no"] = part_no
            piece["part_count"] = len(parts)
            lines = text.split("\n")
            captions = list(dict.fromkeys(
                caption for _, _, caption in _caption_matches(
                    lines, unit.get("captions", []))))
            piece["captions"] = captions
            if captions:
                piece["caption"] = captions[0]
                if not piece.get("anchor"):
                    piece["clause_no"] = captions[0]
            elif piece.get("caption"):
                piece["caption"] = None
                if not piece.get("anchor") and piece.get("clause_no") == unit.get("caption"):
                    piece["clause_no"] = ""
            if not any(is_table_line(line) for line in text.split("\n")):
                piece["table"] = None
            (piece["source_block_ids"], piece["source_line_start"],
             piece["source_line_end"]) = _source_bounds(unit, start, end)
            piece.pop("source_map", None)
            pieces.append(piece)
    return pieces


def add_context(pieces: list[dict[str, Any]], doc_title: str) -> list[dict[str, Any]]:
    """第 7 步：正文不变，另生成带文档/章节/条款上下文的 embed_text。"""
    out: list[dict[str, Any]] = []
    for source in pieces:
        piece = dict(source)
        path = [x for x in piece.get("heading_path", []) if x != doc_title]
        if piece.get("clause_no") and piece["clause_no"] in path:
            path = path[:-1]
        captions = piece.get("captions") or ([piece["caption"]] if piece.get("caption") else [])
        head = [f"《{doc_title}》", piece.get("part_title"), piece.get("chapter"),
                piece.get("clause_no")]
        head.extend(caption for caption in captions if caption != piece.get("clause_no"))
        if not piece.get("clause_no") and not captions:
            head.extend(path[-2:])
        head_text = " ".join(x for x in head if x)
        piece["embed_text"] = f"{head_text}\n{piece['text']}" if head_text else piece["text"]
        piece["chunk_type"] = "table" if piece.get("table") else "clause"
        piece["is_short"] = len(piece["text"]) < SHORT_CHAR
        out.append(piece)
    return out


def assign_ids(pieces: list[dict[str, Any]], doc_id: str) -> list[dict[str, Any]]:
    """第 8 步：同一单元共享基础 ID；重复条号加 R2/R3；二次切加 -1/-2。"""
    unit_bases: dict[int, str] = {}
    base_counts: Counter[str] = Counter()
    out: list[dict[str, Any]] = []
    for source in pieces:
        piece = dict(source)
        unit_no = piece["unit_no"]
        if unit_no not in unit_bases:
            base = f"{doc_id}-{piece['suffix']}"
            base_counts[base] += 1
            if base_counts[base] > 1:
                base += f"R{base_counts[base]}"
            unit_bases[unit_no] = base
        base = unit_bases[unit_no]
        piece["clause_id"] = (f"{base}-{piece['part_no']}"
                              if piece["part_count"] > 1 else base)
        piece["doc_id"] = doc_id
        out.append(piece)
    return out


def build_chunks(pieces: list[dict[str, Any]], doc_title: str) -> list[dict[str, Any]]:
    """第 9 步：输出统一、可 JSON 序列化的 chunk 字段。"""
    fields = ("clause_id", "doc_id", "doc_title", "clause_no", "clause_index",
              "chapter", "part_title", "caption", "captions", "text", "embed_text",
              "chunk_type", "is_short", "slicer", "heading_path", "source_line_start",
              "source_line_end", "source_block_ids")
    chunks = []
    for piece in pieces:
        chunk = {field: piece.get(field) for field in fields}
        chunk["doc_title"] = doc_title
        chunks.append(chunk)
    return chunks


def validate_chunks(chunks: list[dict[str, Any]], blocks: list[dict[str, Any]],
                    slicer: str) -> dict[str, Any]:
    """第 10 步：硬错误抛出，超长原子表格行等只告警。"""
    errors: list[str] = []
    warnings: list[str] = []
    if not chunks:
        errors.append("没有生成 chunk")
    block_ids = [block.get("block_id", "") for block in blocks]
    duplicate_blocks = [key for key, count in Counter(block_ids).items() if count > 1]
    if duplicate_blocks:
        errors.append(f"block_id 重复：{duplicate_blocks[:5]}")
    ids = [c.get("clause_id", "") for c in chunks]
    duplicates = [key for key, count in Counter(ids).items() if count > 1]
    if duplicates:
        errors.append(f"clause_id 重复：{duplicates[:5]}")
    for chunk in chunks:
        cid = chunk.get("clause_id", "")
        if not chunk.get("text", "").strip():
            errors.append(f"{cid}: text 为空")
        if not chunk.get("embed_text", "").strip():
            errors.append(f"{cid}: embed_text 为空")
        if len(chunk.get("text", "")) > LONG_CHAR:
            long_table_row = any(is_table_line(line) and len(line) > LONG_CHAR
                                 for line in chunk.get("text", "").split("\n"))
            if chunk.get("chunk_type") == "table" or long_table_row:
                warnings.append(f"{cid}: 表格整行超过 {LONG_CHAR} 字，保持行完整")
            else:
                errors.append(f"{cid}: 非表格文本超过 {LONG_CHAR} 字")
    expected = {b["block_id"] for b in blocks
                if b["type"] != "heading" or (slicer == "laws" and title_anchor(b["text"]))}
    valid_blocks = set(block_ids)
    referenced = {bid for chunk in chunks for bid in chunk.get("source_block_ids", [])}
    unknown = sorted(referenced - valid_blocks)
    if unknown:
        errors.append(f"非法 source_block_id：{unknown[:10]}")
    covered = referenced & valid_blocks
    missing = sorted(expected - covered)
    if missing:
        errors.append(f"正文块未覆盖：{missing[:10]}")
    short = sum(bool(c.get("is_short")) for c in chunks)
    if short:
        warnings.append(f"{short} 个短 chunk")
    return {"ok": not errors, "slicer": slicer, "chunk_count": len(chunks),
            "errors": errors, "warnings": warnings,
            "covered_blocks": len(covered), "expected_blocks": len(expected)}


def run_steps(text: str, doc_id: str, doc_title: str) -> dict[str, Any]:
    blocks = parse_markdown(text)
    cleaned = clean_blocks(blocks)
    annotated, tree = build_heading_tree(cleaned)
    slicer = choose_slicer(annotated)
    units = make_semantic_units(annotated, slicer)
    for unit in units:
        unit["slicer"] = slicer
    pieces = split_long_units(units)
    contextual = add_context(pieces, doc_title)
    identified = assign_ids(contextual, doc_id)
    chunks = build_chunks(identified, doc_title)
    report = validate_chunks(chunks, annotated, slicer)
    return {"steps": {
        "1_parse": blocks,
        "2_clean": cleaned,
        "3_heading_tree": tree,
        "4_route": slicer,
        "5_semantic_units": units,
        "6_split": pieces,
        "7_context": contextual,
        "8_ids": identified,
        "9_chunks": chunks,
        "10_validate": report,
    }, "chunks": chunks, "report": report}


def chunk_md(text: str, doc_id: str, title: str) -> list[dict[str, Any]]:
    result = run_steps(text, doc_id, title)
    if not result["report"]["ok"]:
        raise ValueError("；".join(result["report"]["errors"]))
    return result["chunks"]


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)
