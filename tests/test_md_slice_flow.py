from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "脚本"))

import md_slice_flow as F  # noqa: E402


SAMPLE = """# 测试通知

### 一

沪深300指数成分股风险因子由0.3下调至0.27。
"""


def test_ten_steps_for_minimal_clause():
    result = F.run_steps(SAMPLE, "TEST-001", "测试通知")
    steps = result["steps"]

    assert [b["type"] for b in steps["1_parse"]] == ["heading", "heading", "paragraph"]
    assert len(steps["2_clean"]) == 3
    assert steps["3_heading_tree"]["roots"][0]["children"][0]["text"] == "一"
    assert steps["4_route"] == "laws"
    assert len(steps["5_semantic_units"]) == 1
    assert len(steps["6_split"]) == 1
    assert steps["7_context"][0]["embed_text"].startswith("《测试通知》 一\n")
    assert steps["8_ids"][0]["clause_id"] == "TEST-001-S1"
    assert steps["9_chunks"][0]["clause_no"] == "一"
    assert steps["10_validate"]["ok"] is True
    assert result["chunks"][0]["source_line_start"] == 3
    assert result["chunks"][0]["source_line_end"] == 5


def test_clean_removes_anchor_html_and_br():
    text = "# 测试\n\n<a id=\"di-1\"></a>\n**第一条**　正文第一行。<br>正文第二行。"
    blocks = F.clean_blocks(F.parse_markdown(text))
    assert all(block["type"] != "html" for block in blocks)
    assert blocks[1]["text"] == "第一条"
    assert blocks[2]["text"] == "正文第一行。\n正文第二行。"


def test_bold_clause_is_recognized_as_law_anchor():
    text = ("# 测试办法\n\n<a id=\"di-1\"></a>\n"
            "**第一条**　为了规范测试活动，制定本办法。\n\n"
            "**第二条**　测试活动应当公开、公平、公正。")
    result = F.run_steps(text, "TEST-002", "测试办法")
    assert result["report"]["slicer"] == "laws"
    assert [c["clause_id"] for c in result["chunks"]] == ["TEST-002-A1", "TEST-002-A2"]
    assert "为了规范测试活动" in result["chunks"][0]["text"]


def test_chinese_heading_without_dunhao_is_recognized():
    text = "# 通知\n\n### 一\n\n第一项内容。\n\n### 二\n\n第二项内容。"
    chunks = F.chunk_md(text, "TEST-003", "通知")
    assert [c["clause_id"] for c in chunks] == ["TEST-003-S1", "TEST-003-S2"]


def test_dotted_clause_number_keeps_numeric_id():
    text = "# 规则\n\n## 第一章\n\n### 1.1\n\n甲。\n\n### 1.2\n\n乙。"
    chunks = F.chunk_md(text, "TEST-010", "规则")
    assert [c["clause_id"] for c in chunks] == ["TEST-010-1.1", "TEST-010-1.2"]
    assert [c["clause_no"] for c in chunks] == ["1.1", "1.2"]
    assert [c["clause_index"] for c in chunks] == [1, 2]


def test_table_of_contents_is_not_chunked():
    text = ("# 规则\n\n## 目录\n\n- 第一章 总则........1\n"
            "- 第二章 附则........2\n\n## 第一章 总则\n\n### 第一条\n\n正文。")
    result = F.run_steps(text, "TEST-011", "规则")
    assert len(result["steps"]["1_parse"]) > len(result["steps"]["2_clean"])
    assert all("...." not in c["text"] for c in result["chunks"])
    assert [c["clause_id"] for c in result["chunks"]] == ["TEST-011-A1"]


def test_duplicate_clause_numbers_get_stable_suffixes():
    text = ("# 汇编\n\n## 第一编\n\n### 第一条\n\n甲。\n\n"
            "## 第二编\n\n### 第一条\n\n乙。")
    chunks = F.chunk_md(text, "TEST-004", "汇编")
    assert [c["clause_id"] for c in chunks] == ["TEST-004-A1", "TEST-004-A1R2"]
    assert chunks[0]["chapter"] == "第一编"
    assert chunks[1]["chapter"] == "第二编"


def test_bold_compilation_title_becomes_clause_context():
    text = ("# 汇编通知\n\n## 三\n\n通知正文。\n\n"
            "**配套制度一：甲办法**\n\n## 第一章 总则\n\n### 第一条\n\n甲内容。\n\n"
            "**配套制度二：乙办法**\n\n## 第一章 总则\n\n### 第一条\n\n乙内容。")
    chunks = F.chunk_md(text, "TEST-012", "汇编通知")
    first = next(c for c in chunks if c["clause_no"] == "第一条" and "甲内容" in c["text"])
    second = next(c for c in chunks if c["clause_no"] == "第一条" and "乙内容" in c["text"])
    assert first["part_title"] == "配套制度一：甲办法"
    assert second["part_title"] == "配套制度二：乙办法"
    assert first["chapter"] == second["chapter"] == "第一章 总则"
    assert "配套制度一：甲办法" in first["embed_text"]
    assert "配套制度二：乙办法" in second["embed_text"]
    assert all("配套制度" not in c["text"] for c in chunks if c["clause_no"] != "第一条")


def test_bold_sentence_is_not_dropped_as_heading():
    text = "# 测试\n\n### 第一条\n\n**本法自施行。**"
    chunks = F.chunk_md(text, "TEST-013", "测试")
    assert len(chunks) == 1
    assert "**本法自施行。**" in chunks[0]["text"]


def test_bold_section_does_not_replace_part_title():
    text = ("# 汇编\n\n**配套制度一：甲办法**\n\n"
            "**第二节 特别规定**\n\n### 第一条\n\n正文。")
    chunks = F.chunk_md(text, "TEST-014", "汇编")
    assert chunks[0]["part_title"] == "配套制度一：甲办法"
    assert chunks[0]["chapter"] == "第二节 特别规定"
    assert "配套制度一：甲办法" in chunks[0]["embed_text"]


def test_single_weak_h2_anchor_uses_title_router():
    text = ("# 文档\n\n## 一、概述\n\n概述正文。\n\n"
            "## 第一节 第一条\n\n第一节正文。\n\n"
            "## 第二节 第二条\n\n第二节正文。")
    result = F.run_steps(text, "TEST-015", "文档")
    assert result["report"]["slicer"] == "title"
    assert all(c["clause_no"] == "" for c in result["chunks"])


def test_single_table_line_is_not_split_by_character_window(monkeypatch):
    monkeypatch.setattr(F, "LONG_CHAR", 200)
    row = "| 项目 | " + "值" * 120 + " |"
    text = "# 测试\n\n### 第一条\n\n" + "甲" * 360 + "\n\n" + row
    result = F.run_steps(text, "TEST-016", "测试")
    joined = "\n".join(c["text"] for c in result["chunks"])
    assert row in joined
    assert result["report"]["ok"] is True


def test_preamble_is_not_dropped():
    text = "# 通知\n\n发布说明：本通知自发布之日起施行。\n\n### 一\n\n正文。"
    chunks = F.chunk_md(text, "TEST-005", "通知")
    assert len(chunks) == 2
    assert "发布说明" in chunks[0]["text"]
    assert chunks[1]["clause_id"] == "TEST-005-S1"


def test_table_route_repeats_headers_and_keeps_rows(monkeypatch):
    monkeypatch.setattr(F, "LONG_CHAR", 300)
    rows = [f"| {i} | " + "内容" * 35 + " |" for i in range(1, 7)]
    text = "# 表\n\n| 序号 | 内容 |\n| --- | --- |\n" + "\n".join(rows)
    result = F.run_steps(text, "TEST-006", "表")
    chunks = result["chunks"]
    assert result["report"]["slicer"] == "table"
    assert len(chunks) > 1
    for chunk in chunks:
        assert "| 序号 | 内容 |" in chunk["text"]
        assert "| --- | --- |" in chunk["text"]
    joined = "\n".join(c["text"] for c in chunks)
    for row in rows:
        assert row in joined
    assert result["report"]["ok"] is True


def test_headerless_table_does_not_repeat_first_data_row(monkeypatch):
    monkeypatch.setattr(F, "LONG_CHAR", 120)
    rows = [f"| {i} | " + "甲" * 70 + " |" for i in range(1, 4)]
    text = "# 表\n\n" + "\n".join(rows)
    chunks = F.chunk_md(text, "TEST-030", "表")
    assert len(chunks) == 3
    joined = "\n".join(chunk["text"] for chunk in chunks)
    for row in rows:
        assert joined.count(row) == 1


def test_captioned_headerless_table_does_not_repeat_first_data_row(monkeypatch):
    monkeypatch.setattr(F, "LONG_CHAR", 120)
    rows = [f"| {i} | " + "甲" * 70 + " |" for i in range(1, 4)]
    text = "# 表\n\n**表A.1 无表头表**\n\n" + "\n".join(rows)
    chunks = F.chunk_md(text, "TEST-035", "表")
    assert len(chunks) == 3
    joined = "\n".join(chunk["text"] for chunk in chunks)
    for row in rows:
        assert joined.count(row) == 1
    assert all(chunk["text"].startswith("表A.1 无表头表") for chunk in chunks)


def test_empty_table_row_does_not_shift_source_lines():
    text = ("# 表\n\n| 序号 | 内容 |\n| --- | --- |\n"
            "|  |  |\n| 1 | 甲 |")
    chunks = F.chunk_md(text, "TEST-031", "表")
    assert len(chunks) == 1
    assert chunks[0]["source_line_start"] == 3
    assert chunks[0]["source_line_end"] == 6


def test_quote_empty_lines_keep_actual_source_range():
    text = ("# 条例\n\n> 文号\n>\n> 正文\n>\n> 落款\n>\n> 日期\n>\n> 索引号"
            "\n\n### 第一条\n\n正文。")
    chunks = F.chunk_md(text, "TEST-036", "条例")
    quote = next(chunk for chunk in chunks if "文号" in chunk["text"])
    assert quote["source_line_start"] == 3
    assert quote["source_line_end"] == 11


def test_table_caption_pop_does_not_duplicate_block_ids():
    text = ("# 规范\n\n**表A.1 示例**\n\n| 序号 | 内容 |\n| --- | --- |\n"
            "| 1 | 甲 |\n\n脚注。")
    blocks = F.parse_markdown(text)
    ids = [block["block_id"] for block in blocks]
    assert len(ids) == len(set(ids))
    result = F.run_steps(text, "TEST-037", "规范")
    assert result["report"]["ok"] is True


def test_mixed_long_clause_does_not_drop_text_or_split_table_row(monkeypatch):
    monkeypatch.setattr(F, "LONG_CHAR", 300)
    row = "| 1 | " + "甲" * 120 + " |"
    text = ("# 测试\n\n### 第一条\n\n" + "乙" * 360 + "\n\n"
            "| 序号 | 内容 |\n| --- | --- |\n" + row + "\n\n尾部说明。")
    result = F.run_steps(text, "TEST-007", "测试")
    joined = "\n".join(c["text"] for c in result["chunks"])
    assert "乙" * 300 in joined
    assert row in joined
    assert "尾部说明" in joined
    assert result["report"]["ok"] is True


def test_long_plain_text_uses_overlap(monkeypatch):
    monkeypatch.setattr(F, "LONG_CHAR", 200)
    monkeypatch.setattr(F, "OVERLAP", 20)
    text = "# 长文\n\n" + "甲乙丙丁" * 100
    result = F.run_steps(text, "TEST-008", "长文")
    pieces = result["steps"]["6_split"]
    assert len(pieces) > 1
    assert pieces[0]["text"][-20:] == pieces[1]["text"][:20]
    assert result["report"]["ok"] is True


def test_long_plain_text_uses_overlap(monkeypatch):
    monkeypatch.setattr(F, "LONG_CHAR", 200)
    monkeypatch.setattr(F, "OVERLAP", 20)
    text = "# 长文\n\n" + "甲乙丙丁" * 100
    result = F.run_steps(text, "TEST-008", "长文")
    pieces = result["steps"]["6_split"]
    assert len(pieces) > 1
    assert pieces[0]["text"][-20:] == pieces[1]["text"][:20]
    assert result["report"]["ok"] is True


def test_long_split_narrows_sources_across_blocks(monkeypatch):
    monkeypatch.setattr(F, "LONG_CHAR", 200)
    monkeypatch.setattr(F, "OVERLAP", 20)
    text = "# 测试\n\n### 第一条\n\n" + "甲" * 230 + "\n\n" + "乙" * 230
    chunks = F.chunk_md(text, "TEST-028", "测试")
    assert len(chunks) > 1
    assert chunks[0]["source_line_end"] == 5
    assert "B0004" not in chunks[0]["source_block_ids"]
    assert chunks[-1]["source_line_start"] == 7
    assert "B0003" not in chunks[-1]["source_block_ids"]
    covered = {bid for chunk in chunks for bid in chunk["source_block_ids"]}
    assert {"B0003", "B0004"} <= covered


def test_table_parts_narrow_source_line_range(monkeypatch):
    monkeypatch.setattr(F, "LONG_CHAR", 120)
    text = ("# 表\n\n| 序号 | 内容 |\n| --- | --- |\n"
            "| 1 | " + "甲" * 50 + " |\n| 2 | " + "乙" * 50 + " |")
    chunks = F.chunk_md(text, "TEST-029", "表")
    assert len(chunks) == 2
    assert chunks[0]["source_line_end"] == 5
    assert chunks[1]["source_line_end"] == 6
    assert chunks[1]["text"].startswith("| 序号 | 内容 |\n| --- | --- |")


def test_general_router_handles_document_without_headings():
    chunks = F.chunk_md("第一段内容。\n\n第二段内容。", "TEST-009", "无标题")
    assert len(chunks) == 1
    assert chunks[0]["slicer"] == "one"
    assert "第一段内容" in chunks[0]["text"]


def test_heading_only_parent_is_merged_into_child_clause():
    text = ("# 办法\n\n## 一、总则\n\n### （一）评估目的\n\n评估正文。\n\n"
            "### （二）适用范围\n\n适用范围正文。")
    result = F.run_steps(text, "TEST-017", "办法")
    chunks = result["chunks"]
    assert [c["clause_id"] for c in chunks] == ["TEST-017-S1", "TEST-017-S2"]
    assert chunks[0]["text"].startswith("一、总则\n（一）评估目的\n")
    assert chunks[0]["heading_path"] == ["办法", "一、总则", "（一）评估目的"]
    assert all(c["text"].strip() != "一、总则" for c in chunks)
    assert result["report"]["ok"] is True


def test_nested_heading_only_parents_are_merged():
    text = ("# 规范\n\n## 6 安全技术要求\n\n### 6.1 生命周期技术要求\n\n"
            "### 6.1.1 收集\n\n收集正文。")
    result = F.run_steps(text, "TEST-018", "规范")
    assert len(result["chunks"]) == 1
    chunk = result["chunks"][0]
    assert chunk["clause_id"] == "TEST-018-6.1.1"
    assert chunk["text"].startswith("6.1 生命周期技术要求\n6.1.1 收集\n")
    assert result["report"]["ok"] is True


def test_parent_with_own_body_remains_a_separate_unit():
    text = ("# 通知\n\n## 一、总则\n\n总则导语。\n\n"
            "### （一）评估目的\n\n评估正文。")
    chunks = F.chunk_md(text, "TEST-019", "通知")
    assert len(chunks) == 2
    assert chunks[0]["text"] == "一、总则\n总则导语。"
    assert chunks[1]["text"].startswith("（一）评估目的\n")
    assert chunks[1]["heading_path"] == ["通知", "一、总则", "（一）评估目的"]


def test_short_table_label_is_attached_to_table():
    text = ("附件3\n\n# 暂缓实施条文\n\n| 序号 | 内容 |\n| --- | --- |\n"
            "| 1 | 正文 |")
    result = F.run_steps(text, "TEST-020", "暂缓实施条文")
    assert result["report"]["slicer"] == "table"
    assert len(result["chunks"]) == 1
    assert result["chunks"][0]["text"].startswith("附件3\n| 序号 | 内容 |")
    assert result["report"]["ok"] is True


def test_mixed_clause_allows_one_overlong_table_row(monkeypatch):
    monkeypatch.setattr(F, "LONG_CHAR", 200)
    row = "| 1 | " + "甲" * 260 + " |"
    text = ("# 测试\n\n### 第一条\n\n" + "乙" * 600 + "\n\n"
            "| 序号 | 内容 |\n| --- | --- |\n" + row)
    result = F.run_steps(text, "TEST-021", "测试")
    assert result["report"]["ok"] is True
    assert any("表格整行超过" in warning for warning in result["report"]["warnings"])
    assert row in "\n".join(c["text"] for c in result["chunks"])


def test_long_sentence_heading_is_split_into_anchor_and_body():
    sentence = "银行应当加强交易背景审核，发现异常行为及时报告，并按规定调整客户风险分级。"
    label = "四、" + sentence * 3
    result = F.run_steps("# 通知\n\n### " + label, "TEST-022", "通知")
    chunk = result["chunks"][0]
    assert chunk["clause_no"] == "四"
    assert chunk["text"].startswith("四、\n银行应当")
    assert chunk["heading_path"] == ["通知", "四、"]
    assert sentence * 3 in chunk["text"]
    assert result["report"]["ok"] is True


def test_long_anchor_heading_splits_on_chinese_colon():
    body = "跨境资金结算业务规范" * 12
    result = F.run_steps("# 通知\n\n### 三、" + body + "：", "TEST-032", "通知")
    chunk = result["chunks"][0]
    assert chunk["text"].startswith("三、\n" + body)
    assert chunk["heading_path"] == ["通知", "三、"]


def test_multiple_table_captions_are_retained_with_correct_sources(monkeypatch):
    monkeypatch.setattr(F, "LONG_CHAR", 120)
    text = ("# 规范\n\n### 第一条\n\n甲。\n\n## 附录A 示例\n\n"
            "**表A.1 第一张表**\n\n| 序号 | 内容 |\n| --- | --- |\n| 1 | "
            + "甲" * 50 + " |\n\n**表A.2 第二张表**\n\n| 序号 | 内容 |\n| --- | --- |\n| 2 | "
            + "乙" * 50 + " |")
    result = F.run_steps(text, "TEST-033", "规范")
    unit = next(unit for unit in result["steps"]["5_semantic_units"]
                if "表A.1" in unit["text"])
    header = "| 序号 | 内容 |"
    first = unit["text"].index(header)
    second = unit["text"].index(header, first + 1)
    first_span = next(span for span in unit["source_map"]
                      if span["start"] <= first < span["end"])
    second_span = next(span for span in unit["source_map"]
                       if span["start"] <= second < span["end"])
    assert first_span["line_start"] == 11
    assert second_span["line_start"] == 17
    chunks = result["chunks"]
    assert {chunk["caption"] for chunk in chunks} >= {"表A.1 第一张表", "表A.2 第二张表"}
    for caption in ("表A.1 第一张表", "表A.2 第二张表"):
        assert any(chunk["caption"] == caption and caption in chunk["text"]
                   and header in chunk["text"][chunk["text"].index(caption) + len(caption):]
                   for chunk in chunks)
    assert result["report"]["ok"] is True


def test_prose_between_tables_does_not_inherit_caption(monkeypatch):
    monkeypatch.setattr(F, "LONG_CHAR", 200)
    prose = "附录说明" * 60
    text = ("# 规范\n\n### 第一条\n\n甲。\n\n## 附录A 示例\n\n"
            "**表A.1 第一张表**\n\n| 序号 | 内容 |\n| --- | --- |\n| 1 | 甲 |\n\n"
            + prose + "\n\n**表A.2 第二张表**\n\n| 序号 | 内容 |\n| --- | --- |\n| 2 | 乙 |")
    chunks = F.chunk_md(text, "TEST-034", "规范")
    prose_chunks = [chunk for chunk in chunks if "附录说明" in chunk["text"]]
    assert len(prose_chunks) >= 2
    assert all(chunk["caption"] is None and chunk["clause_no"] == ""
               and chunk["chunk_type"] == "clause" for chunk in prose_chunks)


def test_table_dominant_document_beats_weak_chinese_anchors():
    text = ("# 项目目录表\n\n## 附件：项目目录\n\n### 一\n\n### 二\n\n"
            "| 领域 | 项目 | 说明 |\n| --- | --- | --- |\n"
            "| 节能环保 | " + "项目" * 80 + " | 详细说明 |")
    result = F.run_steps(text, "TEST-023", "项目目录表")
    assert result["report"]["slicer"] == "table"
    assert len(result["chunks"]) == 1
    assert result["chunks"][0]["part_title"] == "附件：项目目录"
    assert result["chunks"][0]["clause_no"] == ""
    assert result["report"]["ok"] is True


def test_attachment_heading_starts_independent_appendix_unit():
    text = ("# 通知\n\n### 一、\n\n" + "甲" * 600 + "\n\n"
            "## 附件1：附表\n\n| 序号 | 内容 |\n| --- | --- |\n| 1 | 附件正文 |")
    result = F.run_steps(text, "TEST-024", "通知")
    assert result["report"]["slicer"] == "laws"
    assert [c["clause_id"] for c in result["chunks"]] == ["TEST-024-S1", "TEST-024-AP1"]
    clause, appendix = result["chunks"]
    assert "附件1" not in clause["text"]
    assert appendix["part_title"] == "附件1：附表"
    assert appendix["chapter"] is None
    assert appendix["text"].startswith("附件1：附表\n| 序号 | 内容 |")
    assert result["report"]["ok"] is True


def test_appendix_table_does_not_inherit_previous_clause():
    text = ("# 规范\n\n### 7.5 安全事件处置\n\n" + "甲" * 600 + "\n\n"
            "## 附录A（资料性附录）示例\n\n附录说明。\n\n"
            "| 类型 | 说明 |\n| --- | --- |\n| 甲 | 乙 |")
    result = F.run_steps(text, "TEST-025", "规范")
    appendix = next(c for c in result["chunks"] if c["clause_id"] == "TEST-025-AP1")
    assert appendix["clause_no"] == ""
    assert appendix["chapter"] == "附录A（资料性附录）示例"
    assert "7.5" not in appendix["chapter"]
    assert result["report"]["ok"] is True


def test_bold_table_caption_becomes_metadata():
    text = ("# 规范\n\n### 第一条\n\n" + "甲" * 600 + "\n\n"
            "**表A.1 示例表**\n\n| 类型 | 说明 |\n| --- | --- |\n| 甲 | 乙 |")
    result = F.run_steps(text, "TEST-026", "规范")
    tables = [b for b in result["steps"]["2_clean"] if b["type"] == "table"]
    assert len(tables) == 1
    assert tables[0]["caption"] == "表A.1 示例表"
    assert result["chunks"][0]["caption"] == "表A.1 示例表"
    assert result["report"]["ok"] is True


def test_generic_attachment_heading_uses_next_bold_title():
    text = ("# 公告\n\n## 附件\n\n**甲办法**\n\n## 第一章 总则\n\n"
            "### 第一条\n\n正文。")
    chunks = F.chunk_md(text, "TEST-027", "公告")
    assert chunks[0]["part_title"] == "甲办法"
    assert "甲办法" in chunks[0]["embed_text"]


def test_entire_markdown_corpus_has_nonempty_unique_chunks():
    docs = sorted((ROOT / "产出" / "完整Markdown").glob("*.md"))
    assert len(docs) == 159
    for path in docs:
        doc_id = path.name.split("-", 2)[0] + "-" + path.name.split("-", 2)[1]
        title = path.stem.split("-", 2)[2]
        chunks = F.chunk_md(path.read_text(encoding="utf-8"), doc_id, title)
        assert chunks, path.name
        assert len({c["clause_id"] for c in chunks}) == len(chunks), path.name
        assert all(c["text"].strip() and c["embed_text"].strip() for c in chunks), path.name


def test_single_dash_row_is_data_not_table_separator(monkeypatch):
    monkeypatch.setattr(F, "LONG_CHAR", 120)
    rows = ["| 1 | " + "甲" * 70 + " |", "| - | - |", "| 3 | " + "乙" * 70 + " |"]
    chunks = F.chunk_md("# 表\n\n" + "\n".join(rows), "TEST-038", "表")
    joined = "\n".join(chunk["text"] for chunk in chunks)
    assert all(joined.count(row) == 1 for row in rows)


def test_blank_table_row_before_separator_keeps_header_and_sources():
    text = ("# 表\n\n| 序号 | 内容 |\n|  |  |\n| --- | --- |\n"
            "| 1 | 甲 |")
    table = next(block for block in F.parse_markdown(text) if block["type"] == "table")
    assert table["headers"] == ["序号", "内容"]
    assert table["rows"] == [["1", "甲"]]
    assert table["source_lines"] == [3, 5, 6]
    chunk = F.chunk_md(text, "TEST-039", "表")[0]
    assert chunk["text"].startswith("| 序号 | 内容 |\n| --- | --- |")
    assert (chunk["source_line_start"], chunk["source_line_end"]) == (3, 6)


def test_chunk_keeps_all_table_captions_in_metadata_and_context():
    text = ("# 规范\n\n### 第一条\n\n"
            "**表A.1 第一张表**\n\n| 序号 | 内容 |\n| --- | --- |\n| 1 | 甲 |\n\n"
            "**表A.2 第二张表**\n\n| 序号 | 内容 |\n| --- | --- |\n| 2 | 乙 |")
    chunk = F.chunk_md(text, "TEST-040", "规范")[0]
    assert chunk["captions"] == ["表A.1 第一张表", "表A.2 第二张表"]
    assert chunk["caption"] == "表A.1 第一张表"
    assert all(caption in chunk["embed_text"] for caption in chunk["captions"])


def test_br_expanded_lines_repeat_their_physical_source_line():
    text = "# 测试\n\n### 第一条\n\n甲<br>乙<br>丙\n\n丁"
    result = F.run_steps(text, "TEST-041", "测试")
    unit = result["steps"]["5_semantic_units"][0]
    for token, line in (("甲", 5), ("乙", 5), ("丙", 5), ("丁", 7)):
        position = unit["text"].index(token)
        span = next(span for span in unit["source_map"]
                    if span["start"] <= position < span["end"])
        assert (span["line_start"], span["line_end"]) == (line, line)
    assert result["chunks"][0]["source_line_start"] == 3
    assert result["chunks"][0]["source_line_end"] == 7


def test_quote_and_list_br_lines_repeat_physical_source_lines():
    quote = F.parse_markdown("# 条例\n\n> A<br>B\n> C")[1]
    assert quote["source_lines"] == [3, 3, 4]
    items = F.parse_markdown("# 清单\n\n- A<br>B\n- C")[1]
    assert items["source_lines"] == [3, 3, 4]


def test_validation_rejects_unknown_source_block_ids():
    result = F.run_steps(SAMPLE, "TEST-042", "测试通知")
    chunks = [dict(result["chunks"][0])]
    chunks[0]["source_block_ids"] = chunks[0]["source_block_ids"] + ["GHOST"]
    report = F.validate_chunks(chunks, result["steps"]["2_clean"], result["report"]["slicer"])
    assert report["ok"] is False
    assert any("非法 source_block_id" in error for error in report["errors"])
    assert report["covered_blocks"] == 2


def test_header_br_stays_on_one_table_line_and_repeats(monkeypatch):
    monkeypatch.setattr(F, "LONG_CHAR", 120)
    header = "| 项目<br>说明 | 内容 |"
    rows = [f"| {index} | " + "甲" * 70 + " |" for index in range(1, 4)]
    text = "# 表\n\n" + header + "\n| --- | --- |\n" + "\n".join(rows)
    table = next(block for block in F.parse_markdown(text) if block["type"] == "table")
    assert table["text"].splitlines()[0] == header
    chunks = F.chunk_md(text, "TEST-043", "表")
    assert len(chunks) > 1
    assert all(chunk["text"].startswith(header + "\n| --- | --- |") for chunk in chunks)
    joined = "\n".join(chunk["text"] for chunk in chunks)
    assert all(joined.count(row) == 1 for row in rows)


def test_separator_like_data_row_is_not_repeated_as_header(monkeypatch):
    monkeypatch.setattr(F, "LONG_CHAR", 120)
    data_separator = "| -- | -- |"
    rows = ["| 1 | " + "甲" * 70 + " |", data_separator,
            "| 3 | " + "乙" * 70 + " |", "| 4 | " + "丙" * 70 + " |"]
    text = "# 表\n\n| 序号 | 内容 |\n| --- | --- |\n" + "\n".join(rows)
    chunks = F.chunk_md(text, "TEST-044", "表")
    assert len(chunks) > 1
    joined = "\n".join(chunk["text"] for chunk in chunks)
    assert joined.count(data_separator) == 1
    assert all("| 序号 | 内容 |\n| --- | --- |" in chunk["text"] for chunk in chunks)


def test_multiline_table_caption_is_retained_on_every_part(monkeypatch):
    monkeypatch.setattr(F, "LONG_CHAR", 120)
    caption = "表A.1\n示例表"
    rows = [f"| {index} | " + "甲" * 70 + " |" for index in range(1, 4)]
    text = ("# 规范\n\n### 第一条\n\n**表A.1<br>示例表**\n\n"
            "| 序号 | 内容 |\n| --- | --- |\n" + "\n".join(rows))
    chunks = F.chunk_md(text, "TEST-045", "规范")
    assert len(chunks) > 1
    assert all(chunk["captions"] == [caption] for chunk in chunks)
    assert all(caption + "\n| 序号 | 内容 |" in chunk["text"] for chunk in chunks)
    assert all(chunk["text"].startswith(caption + "\n| 序号 | 内容 |")
               for chunk in chunks[1:])
    assert all(caption in chunk["embed_text"] for chunk in chunks)
    joined = "\n".join(chunk["text"] for chunk in chunks)
    assert all(joined.count(row) == 1 for row in rows)
