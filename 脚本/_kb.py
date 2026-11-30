"""知识库流水线的公共底座：读文本 + 锚点。

`_meta.py`（生成元数据表）、`_verify.py`（校验）、`pipeline.py`（切分）三方共用这一份。
**不要再各写一份**：分开写的后果是「数出来一个数、切出来另一个数」，而且查不出是哪边错了。
本项目真踩到了：`_verify.py` 读原始文本数出 7830，`pipeline.py` 读清洗后文本切出 7789，
差的 41 个是清洗的硬换行合并规则吃掉的（`SZSE-001` 少 25、`PBC-074` 少 16）。
现在 `pipeline.py` 跑的时候会自己核对，对不上直接中止。

锚点规则对应 SPEC.md §3 / §3.6。
"""
import re

import docx
import fitz
from docx.table import Table as DocxTable
from docx.text.paragraph import Paragraph

# ---------- 表格（SPEC §3.5）----------

CELL_SEP = " | "
ROW_MARK = "|"

# 为什么表行要带行首竖线 —— 不只是「好看/能渲染」：
# 三个锚点正则的行首都写成 `^\s*`，加了竖线就等于**表格里的单元格文字天生不是锚点**，
# 不需要 mask_table_lines 那种「先遮再检」的旁路（它要求检测与切分共用遮蔽后的文本，
# 一改就全盘错位）。目录类文件每一行都以合并单元格重复出来的「一、节能环保产业」开头，
# 不打标记会凭空多出几百个假锚点（实测 PBC-012：不标记 → 锚点从 6 涨到几百）。


def is_table_line(s: str) -> bool:
    """表行判据：去掉行首空白后以 `|` 开头。清洗和切分都靠它给表格让路。"""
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


def looks_like_header(line: str) -> bool:
    cells = [c for c in table_cells(line) if c]
    if len(cells) < 2 or any(len(c) > 30 or re.search(r"[。；;〔]", c) for c in cells):
        return False
    return not re.fullmatch(r"\d+", cells[0])


def is_short_title(line: str) -> bool:
    return bool(line.strip()) and len(line.strip()) <= 60 and not any(c in line for c in "。；;")


def render_row(cells: list[str]) -> str:
    """一行单元格 → 一行文本，保留空列位置；横跨全行的合并标题仍按普通文本输出。"""
    vals = [normalize_cell(c).replace("|", r"\|") for c in cells]
    nonempty = [v for v in vals if v]
    if not nonempty:
        return ""
    if len(nonempty) == 1:
        return nonempty[0]
    return f"{ROW_MARK} {CELL_SEP.join(vals)} {ROW_MARK}"


def _table_rows(tab) -> list[list[str]]:
    """PyMuPDF 的一张表 → 非空行列表；横向重复值留空位，避免列位置左移。"""
    out: list[list[str]] = []
    prev = None
    for row in tab.extract() or []:
        vals = [normalize_cell(c) for c in row]
        cells = ["" if i and v and v == vals[i - 1] else v for i, v in enumerate(vals)]
        if not any(v.strip() for v in cells) or cells == prev:
            continue
        prev = cells
        out.append(cells)
    return out


def _usable_tables(pg) -> list[tuple[fitz.Rect, list[list[str]]]]:
    """只留「真的像表格」的检出结果：≥2 个非空行、且至少有一行 ≥2 列有内容。

    门槛是为误检设的：落款区、单个方框也可能被 find_tables() 报成表，那种「表」不该
    改变文本形态。
    """
    out = []
    for tab in pg.find_tables().tables:
        rows = _table_rows(tab)
        if len(rows) >= 2 and any(sum(1 for c in r if c.strip()) >= 2 for r in rows):
            out.append((fitz.Rect(tab.bbox), rows))
    return out


RE_OVERPRINT_HEADING = re.compile(
    r"^\s*第[一二三四五六七八九十百零〇\d]+[条章节]\s*$")


def _drop_overprinted_lines(lines: list[tuple[str, fitz.Rect, tuple[float, ...]]]) -> list[str]:
    """去掉同坐标叠印的 PDF 文本行；纯标题与标题正文同时出现时保留正文。"""
    out: list[str] = []
    kept: list[tuple[str, fitz.Rect, tuple[float, ...]]] = []
    for txt, rect, sizes in lines:
        norm = re.sub(r"\s+", "", txt)
        matched = False
        for i in range(len(kept) - 1, -1, -1):
            prev, prev_rect, prev_sizes = kept[i]
            if abs(rect.y0 - prev_rect.y0) > 2 or abs(rect.x0 - prev_rect.x0) > 2:
                continue
            if sizes != prev_sizes or not prev_rect.get_area():
                continue
            inter = rect & prev_rect
            if inter.is_empty or inter.get_area() / min(rect.get_area(), prev_rect.get_area()) < 0.75:
                continue
            prev_norm = re.sub(r"\s+", "", prev)
            if norm == prev_norm:
                matched = True
                break
            short, long = sorted((norm, prev_norm), key=len)
            if not (RE_OVERPRINT_HEADING.match(txt) or RE_OVERPRINT_HEADING.match(prev)):
                continue
            if not long.startswith(short):
                continue
            if len(norm) > len(prev_norm):
                out[i] = txt
                kept[i] = (txt, rect, sizes)
            matched = True
            break
        if not matched:
            out.append(txt)
            kept.append((txt, rect, sizes))
    return out


def _plain_page_lines(pg) -> list[tuple[str, fitz.Rect, tuple[float, ...]]]:
    out = []
    for blk in pg.get_text("dict")["blocks"]:
        if blk.get("type") != 0:
            continue
        for ln in blk["lines"]:
            txt = "".join(s["text"] for s in ln["spans"])
            if txt.strip():
                sizes = tuple(sorted({round(s["size"], 1) for s in ln["spans"]}))
                out.append((txt, fitz.Rect(ln["bbox"]), sizes))
    return out


def page_text(pg) -> str:
    """一页文本：表格按行渲染，表格外文字去掉同坐标叠印。

    叠印必须按版面位置判断，不能按相邻文本去重：同一条款的真实续行也可能重复同一句话。
    """
    plain = _plain_page_lines(pg)
    try:
        tables = _usable_tables(pg)
    except Exception:                     # find_tables 在畸形表上会抛，退回纯文本
        tables = []
    if not tables:
        return "\n".join(_drop_overprinted_lines(plain))

    out: list[str] = []
    pending: list[tuple[str, fitz.Rect, tuple[float, ...]]] = []
    done: set[int] = set()

    def flush() -> None:
        out.extend(_drop_overprinted_lines(pending))
        pending.clear()

    for txt, r, sizes in plain:
        mid = fitz.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
        hit = next((i for i, (rect, _) in enumerate(tables) if rect.contains(mid)), None)
        if hit is None:
            pending.append((txt, r, sizes))
            continue
        flush()
        if hit not in done:
            done.add(hit)                 # 整张表在它第一行出现的位置输出一次
            out.extend(render_row(row) for row in tables[hit][1])
    flush()
    for i, (_, rows) in enumerate(tables):    # 一行都没落进表框里（罕见）也要保住内容
        if i not in done:
            out.extend(render_row(row) for row in rows)
    return "\n".join(x for x in out if x)


# ---------- 读文本（SPEC §3.5）----------


def join_wrap(left: str, right: str) -> str:
    """PDF 行尾接下行；英文或数字之间补空格，中文和已有连字符不补。"""
    if left and right and left[-1].isascii() and left[-1].isalnum() \
            and right[0].isascii() and right[0].isalnum():
        return left + " " + right
    return left + right


def _page_number_line(line: str) -> bool:
    return bool(re.fullmatch(r"\s*[-—－]?\s*\d{1,4}(?:\s*/\s*\d{1,4})?\s*[-—－]?\s*", line))


def stitch_table_pages(pages: list[str]) -> list[str]:
    """接跨页表格：重复表头后的单格续文回填，重叠续文去重。"""
    out = [p.split("\n") for p in pages]
    for pi in range(len(out) - 1):
        prev, nxt = out[pi], out[pi + 1]
        prev_rows = [i for i, line in enumerate(prev) if is_table_line(line)]
        if not prev_rows:
            continue
        tail = prev_rows[-1]
        if len(prev) - tail - 1 > 3 or any(len(x) > 120 for x in prev[tail + 1:]):
            continue
        start = 0
        while start < len(nxt) and (not nxt[start].strip() or _page_number_line(nxt[start])):
            start += 1
        if start >= len(nxt) or not is_table_line(nxt[start]):
            continue
        headers = 0
        while start + headers < len(nxt) and looks_like_header(nxt[start + headers]):
            headers += 1
        data_at = start + headers
        plain = []
        while data_at < len(nxt) and not is_table_line(nxt[data_at]):
            if nxt[data_at].strip() and not _page_number_line(nxt[data_at]):
                plain.append(nxt[data_at])
            data_at += 1
        if plain and headers:
            segment = prev[max(0, tail - 200):tail + 1]
            rightmost = max((j for i in segment for j, c in enumerate(table_cells(i)) if c),
                            default=-1)
            if rightmost >= 0:
                for row_at in range(tail, max(-1, tail - 201), -1):
                    cells = table_cells(prev[row_at])
                    if rightmost < len(cells) and cells[rightmost]:
                        cells[rightmost] = join_wrap(cells[rightmost], "".join(plain))
                        prev[row_at] = render_row(cells)
                        del nxt[start + headers:data_at]
                        data_at = start + headers
                        break
        if data_at >= len(nxt) or not is_table_line(nxt[data_at]):
            continue
        left_cells, right_cells = table_cells(prev[tail]), table_cells(nxt[data_at])
        candidates = []
        for col in range(min(len(left_cells), len(right_cells))):
            a, b = left_cells[col], right_cells[col]
            if len(b) < 6 or not re.search(r"[一-鿿]", b):
                continue
            size = 0
            for k in range(min(len(a), len(b)), 5, -1):
                if a.endswith(b[:k]):
                    size = k
                    break
            if size:
                candidates.append((size, col, a, b))
        if len(candidates) == 1:
            overlap, col, a, b = candidates[0]
            right_cells[col] = a + b[overlap:]
            nxt[data_at] = render_row(right_cells)
    return ["\n".join(lines) for lines in out]


def read_pages(p: str) -> list[str]:
    """按页读。PDF 一页一项；DOCX 无页概念，整篇算一页。

    清洗第 1 条「去页眉页脚」要按页统计重复行，所以这里保留页边界。
    PDF 的表格走 `page_text()`；DOCX 没有页，表格按 `w:tbl` 的行列渲染。

    **DOCX 的表格单元格必须去重。** python-docx 对合并单元格会在每个被合并的位置
    重复返回同一段文本：SSE-001 的表头「十一、承诺」横跨 18 行，被读成 18 个连续
    锚点、18 条 5 字"条文"。实测该文件 1321 次单元格读取里只有 235 次是真的，
    82% 是重复。

    （早前把这个坑记成「只读 paragraphs 会漏掉表格内容」——**是错的**。SSE-001
    实测：只读段落 162 个锚点，段落+表格朴素读 365 个，段落+表格去重 173 个。
    173 才是对的，365 是重复读撑出来的。表格确实要读，但不能朴素读。）
    """
    if p.lower().endswith(".pdf"):
        with fitz.open(p) as d:
            return stitch_table_pages([page_text(pg) for pg in d])
    d = docx.Document(p)
    parts: list[str] = []
    for child in d.element.body.iterchildren():
        if child.tag.endswith("}p"):
            parts.append(Paragraph(child, d).text)
            continue
        if not child.tag.endswith("}tbl"):
            continue
        tb = DocxTable(child, d)
        prev = None
        for row in tb.rows:
            vals = [normalize_cell(c.text) for c in row.cells]
            cells = ["" if i and v and v == vals[i - 1] else v for i, v in enumerate(vals)]
            if cells == prev:
                continue
            prev = cells
            line = render_row(cells)
            if line:
                parts.append(line)
    return ["\n".join(parts)]


def read_text(p: str) -> str:
    """PDF / DOCX 全文。

    PDF 分页必须 "\\n".join，用 "" 会把跨页两行粘成一行、吃掉行首锚点。
    """
    return "\n".join(read_pages(p))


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


# 下面三组守卫治的是「闸门看不见」的锚点病灶：两道闸门都只**比个数**，所以只要个数
# 对得上，锚点本身是假的还是重复的它永远发现不了。2026-11-22 全库体检，三条规则合起来
# 只动 3 份文件，其余 156 份一个锚点都不变。

# 一、二、三 体例：同一条行文本、间距小于 DUP_GAP 的紧邻重复 —— PDF 表格/合并单元格
# 被重复读出来。实测全库仅 PBC-012（绿色债券支持项目目录）命中，18 对，间距 7~11 字：
# 「一、节能环保产业」连着出现 4 次。阈值给到 200 仍然安全，反例是 SSE-001，
# 「一、基本情况」在两份附件里各出现一次、间距 3000+ 字，那是真的重新起头编号。
DUP_GAP = 200

# X.Y.Z 体例：编号后面紧跟「条/款/项」再接「规定/所称/所述/所列」= 援引别的条款，
# 不是本节标题。实测全库仅 BSE-001 命中 1 处：`12.1 条规定的上市公司的关联法人…`
# 夹在 7.1.14 与 7.1.15 中间，是 PDF 把句中引用断到了行首。
REF_NUM = re.compile(r"^\d+(?:\.\d+)+[\s　]*[条款项][\s　]*(?:规定|所称|所述|所列)")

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


def line_at(text: str, pos: int) -> str:
    """锚点开头那一小段：编号 + 紧随的标题文字，遇到句末标点或换行就收。

    只用于比较「两个相邻锚点是不是同一行文字被重复读出来」。截到句末标点为止是因为
    正文里两句独立的话不该算重复。
    """
    nl = text.find("\n", pos)
    seg = text[pos:] if nl < 0 else text[pos:nl]
    for ch in "。；：:":
        i = seg.find(ch)
        if i >= 0:
            seg = seg[:i]
    return seg.strip()


def drop_spikes(vals: list[int]) -> list[int]:
    """剔掉「跳高、紧接着又落回旧序列」的下标，返回保留的下标。

    法定的「第X条」是连续整数，一个号跳上去、下一个号却落回 (前一个, 它) 之间，说明
    跳上去那个不是本文条款。实测全库仅 NFRA-002（个人贷款管理办法）命中 1 处：
    第二十一条正文援引《个人贷款管理办法》「第十九条至第二十一条、／第二十三条至
    第二十五条…相关规定执行」，PDF 把引用断在行首造出假的第二十三条。

    **回落值必须严格大于前一个号。** 写成 `<=` 会误杀真条款，实测有两份：
    PBC-057 与 CSRC-024 都是「第二十五条…／第二十四条规定的情形之一的…」这种
    **回引上一条**的断行（24→25→24），回落值正好等于前一个号，那是正文的续句，
    25 是真的；NFRA-002 的回落值 22 是个还没出现过的号，23 才是假的。
    """
    keep: list[int] = []
    n = len(vals)
    for i, val in enumerate(vals):
        if keep:
            prev = vals[keep[-1]]
            nxt = vals[i + 1] if i + 1 < n else None
            if val > prev and nxt is not None and prev < nxt < val:
                continue
        keep.append(i)
    return keep


def head_items(text: str) -> list[tuple[str, int, int]]:
    """行首「第X条」→ [(锚点原文, 条号, 偏移)]，剔援引假锚点、跳号与重复条号。

    **先剔跳号、后按条号去重**，顺序不能反：NFRA-002 造出假第二十三条的那个位置在
    真第二十三条之前，先去重的话「首次出现」会把假的留下、真的当重复扔掉，
    跳号规则再把假的剔掉 —— 结果整条第二十二条之后的条文编号错位。
    """
    raw: list[tuple[str, int, int]] = []
    for m in RE_HEAD.finditer(text):
        if REF_TAIL.search(text[: m.start()]):
            continue
        raw.append((m.group(0).strip(), cn2int(m.group(1)), m.start()))
    out: list[tuple[str, int, int]] = []
    seen: set[int] = set()
    for i in drop_spikes([r[1] for r in raw]):
        item = raw[i]
        if item[1] in seen:
            continue
        seen.add(item[1])
        out.append(item)
    return out


def dun_items(text: str) -> list[tuple[str, int, int]]:
    """行首「一、」→ [(锚点原文, 序号, 偏移)]，只剔紧邻的同文本重复。

    空标题（「二、」独占一行、正文在下一行）不参与比较：公告类文件里这种独占一行的
    编号是真的起头，比不得。
    """
    out: list[tuple[str, int, int]] = []
    for m in RE_DUN.finditer(text):
        seg = line_at(text, m.start())
        if out and seg and m.start() - out[-1][2] < DUP_GAP \
                and seg == line_at(text, out[-1][2]):
            continue
        out.append((m.group(0).strip(), cn2int(m.group(1)), m.start()))
    return out


def bare_items(text: str) -> list[tuple[str, tuple[int, ...], int]]:
    """行首「X.Y.Z」→ [(编号, 编号元组, 偏移)]，同编号留首次出现，剔援引他条的行首编号。"""
    out: list[tuple[str, tuple[int, ...], int]] = []
    seen: set[str] = set()
    for m in RE_BARE.finditer(text):
        if m.group(1) in seen:
            continue
        if REF_NUM.match(line_at(text, m.start())):
            continue
        seen.add(m.group(1))
        out.append((m.group(1), tuple(int(x) for x in m.group(1).split(".")), m.start()))
    return out


def detect_scheme(text: str) -> tuple[str, int]:
    """返回 (clause_scheme, clause_count)。有序判定，先命中者胜。

    条数直接数锚点列表 —— 和 anchor_spans 走同一份逻辑，「数的」和「切的」不可能不一致。

    「第X条」必须过 MIN_HEAD 这一关才作数。没有门槛时，正文里孤零零一处行首
    「第X条」就能压过几百个「1.1」式条号：北交所、深交所创业板两份上市规则
    各有 1 处这样的行首命中，154 页整篇被当成 1 个切分单元。见 SPEC §3.4。
    """
    head = head_items(text)
    if len(head) >= MIN_HEAD:
        return "第X条", len(head)
    dun = dun_items(text)
    if len(dun) >= MIN_DUN:
        return "一、二、三", len(dun)
    bare = bare_items(text)
    if len(bare) >= MIN_BARE:
        return "X.Y.Z", len(bare)
    return "无", 0


def anchor_spans(text: str, scheme: str) -> list[tuple[str, str, int]]:
    """给切分器用：按出现次序返回 [(clause_id 后缀, 锚点原文, 起始偏移)]。

    偏移指向锚点起点，供调用方切片。「一、二、三」的后缀按出现次序记为 S1、S2…，
    因为同一份文件里「一、」会真的重复出现（SSE-001 两份附件各起一遍）。
    """
    if scheme == "第X条":
        return [(f"A{num}", raw, off) for raw, num, off in head_items(text)]
    if scheme == "一、二、三":
        return [(f"S{i}", raw, off)
                for i, (raw, _, off) in enumerate(dun_items(text), 1)]
    if scheme == "X.Y.Z":
        return [(num, num, off) for num, _, off in bare_items(text)]
    return []
