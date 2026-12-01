"""四段式当前架构：INGESTION / GRAPH BUILD / INDEXING / QUERY。

在上版三段图基础上，把紫色"图谱构建流水线"嵌到 INGESTION 与 INDEXING 之间，
并在 QUERY 重排阶段标注 GraphRAG（已接入，α=0.05）。

输出：kg/out/preview/architecture-current-3band.png
"""
from __future__ import annotations

import math
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREVIEW = os.path.join(ROOT, "kg", "out", "preview")
FONT = r"C:\Windows\Fonts\msyh.ttc"
FONT_B = r"C:\Windows\Fonts\msyhbd.ttc"

BLUE = "#2563eb"
PURPLE = "#7c3aed"
GREEN = "#16a34a"
ORANGE = "#f59e0b"
GRAY = "#94a3b8"
DARK = "#0f172a"


def font(size, bold=False):
    return ImageFont.truetype(FONT_B if bold else FONT, size)


def hexc(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def dashed(d, p1, p2, color, width=2, dash=9, gap=6):
    x1, y1 = p1
    x2, y2 = p2
    length = math.hypot(x2 - x1, y2 - y1)
    if not length:
        return
    ux, uy = (x2 - x1) / length, (y2 - y1) / length
    t = 0
    while t < length:
        e = min(t + dash, length)
        d.line([(x1 + ux * t, y1 + uy * t), (x1 + ux * e, y1 + uy * e)], fill=color, width=width)
        t = e + gap


def arrow(d, p1, p2, color, width=2, head=9, dashed_line=False):
    if dashed_line:
        dashed(d, p1, p2, color, width)
    else:
        d.line([p1, p2], fill=color, width=width)
    ang = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
    d.polygon([p2,
               (p2[0] - head * math.cos(ang - 0.45), p2[1] - head * math.sin(ang - 0.45)),
               (p2[0] - head * math.cos(ang + 0.45), p2[1] - head * math.sin(ang + 0.45))],
              fill=color)


def main() -> int:
    W, H, S = 2000, 1640, 2
    img = Image.new("RGB", (W * S, H * S), "#ffffff")
    d = ImageDraw.Draw(img)

    def sc(v):
        return int(v * S)

    def box(x, y, w, h, title, lines, color, text="#ffffff", ts=15, ls=10):
        d.rounded_rectangle([sc(x), sc(y), sc(x + w), sc(y + h)], radius=sc(10),
                            fill=hexc(color), outline=hexc("#ffffff"), width=sc(2))
        d.text((sc(x + w / 2), sc(y + 24)), title, font=font(sc(ts), True),
               fill=hexc(text), anchor="mm")
        if lines:
            d.multiline_text((sc(x + w / 2), sc(y + h / 2 + 14)), "\n".join(lines),
                             font=font(sc(ls)), fill=hexc(text), anchor="mm",
                             align="center", spacing=4)

    def lbox(x, y, w, h, title, lines):
        x0, y0, x1, y1 = sc(x), sc(y), sc(x + w), sc(y + h)
        for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)),
                     ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
            dashed(d, a, b, hexc(PURPLE), width=2 * S, dash=7 * S, gap=5 * S)
        d.rectangle([x0 + 2, y0 + 2, x1 - 2, y1 - 2], fill=hexc("#f5f3ff"))
        d.text((sc(x + w / 2), sc(y + 22)), title, font=font(sc(14), True),
               fill=hexc("#4c1d95"), anchor="mm")
        d.multiline_text((sc(x + w / 2), sc(y + h / 2 + 13)), "\n".join(lines),
                         font=font(sc(10)), fill=hexc("#5b21b6"), anchor="mm",
                         align="center", spacing=4)

    def ar(p1, p2, color="#475569", width=2, dashed_line=False):
        arrow(d, (sc(p1[0]), sc(p1[1])), (sc(p2[0]), sc(p2[1])), hexc(color),
              width=width * S, head=9 * S, dashed_line=dashed_line)

    def poly(points, color=PURPLE, width=2):
        pts = [(sc(a), sc(b)) for a, b in points]
        for a, b in zip(pts, pts[1:]):
            dashed(d, a, b, hexc(color), width=width * S, dash=8 * S, gap=5 * S)
        a, b = pts[-2], pts[-1]
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        h = 9 * S
        d.polygon([b, (b[0] - h * math.cos(ang - 0.45), b[1] - h * math.sin(ang - 0.45)),
                   (b[0] - h * math.cos(ang + 0.45), b[1] - h * math.sin(ang + 0.45))],
                  fill=hexc(color))

    def vlabel(text, x, y, color="#94a3b8"):
        tmp = Image.new("RGBA", (sc(220), sc(30)), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        td.text((0, 0), text, font=font(sc(13), True), fill=hexc(color))
        rot = tmp.rotate(90, expand=True)
        img.paste(rot, (sc(x), sc(y)), rot)

    # 标题
    d.text((sc(W / 2), sc(36)), "系统架构 — Ingestion / Graph Build / Indexing / Query（当前真实状态）",
           font=font(sc(29), True), fill=hexc(DARK), anchor="mm")
    d.text((sc(W / 2), sc(80)),
           "绿色 = 已跑通；橙色 = 部分实现；灰色 = 未实现 / 未接入；紫色 = 图谱构建与图谱模块（已接入重排）",
           font=font(sc(13)), fill=hexc("#64748b"), anchor="mm")

    # 四条泳道
    for top, bottom, label, ly in ((120, 340, "INGESTION", 165),
                                   (370, 610, "GRAPH BUILD", 425),
                                   (650, 890, "INDEXING", 705),
                                   (930, 1150, "QUERY", 1060)):
        d.rounded_rectangle([sc(40), sc(top), sc(1960), sc(bottom)], radius=sc(14),
                            fill=hexc("#fbfdff" if label != "GRAPH BUILD" else "#fbf8ff"),
                            outline=hexc("#e2e8f0" if label != "GRAPH BUILD" else "#ddd6fe"),
                            width=sc(2))
        vlabel(label, 62, ly)

    # ---------------- INGESTION ----------------
    ing = [
        ("PDF / DOCX", ["159 份", "195 个文件"], BLUE),
        ("Parser", ["自研解析 + 清洗", "非 Docling"], PURPLE),
        ("Vision LLM", ["未使用", "纯文本法规"], GRAY),
        ("Layout", ["章节/条款规则", "无版面模型"], GRAY),
        ("PII Redact", ["未使用", "公开法规"], GRAY),
        ("Chunker", ["条款级", "8,669 条"], PURPLE),
        ("Embedder", ["bge-m3", "1024 维"], PURPLE),
    ]
    x, step, w, y, h = 80, 260, 228, 190, 110
    for i, (title, lines, color) in enumerate(ing):
        box(x + i * step, y, w, h, title, lines, color)
        if i:
            ar((x + (i - 1) * step + w, y + h / 2), (x + i * step, y + h / 2),
               "#94a3b8" if color == GRAY else "#475569", 2)

    # ---------------- GRAPH BUILD ----------------
    d.text((sc(80), sc(388)), "图谱构建（已跑通）：从 chunks 到 serving / Neo4j",
           font=font(sc(15), True), fill=hexc("#6d28d9"))
    box(60, 440, 220, 120, "输入", ["chunks 8,669", "元数据 159×19", "引用/章节/机关/标签"], GRAY, ts=14)
    gsteps = [
        ("规则抽取", ["《X》第N条 引用", "泛称过滤 / 别名归一", "机关/标签拆分"]),
        ("图构建", ["6 类节点 / 9 类边", "9,760 节点", "35,073 条边"]),
        ("特征 + 划分", ["bge-m3 聚合 1024 维", "按边 80/10/10", "按文档 5 折"]),
        ("HGT 训练", ["2 层 / 4 头 / 256", "链接预测 200 轮", "val MRR 0.955"]),
        ("导出", ["serving JSON + npz", "Clause 8,352×256", "Neo4j 16 CSV"]),
    ]
    gx0, gstep, gw, gy, gh = 320, 330, 300, 440, 120
    for i, (title, lines) in enumerate(gsteps):
        box(gx0 + i * gstep, gy, gw, gh, title, lines, PURPLE, ts=14)
        if i:
            ar((gx0 + (i - 1) * gstep + gw, gy + gh / 2), (gx0 + i * gstep, gy + gh / 2))
    # Chunker -> 图谱输入
    poly([(1494, 300), (1494, 355), (170, 355), (170, 440)])
    d.text((sc(760), sc(345)), "chunks + 元数据", font=font(sc(11)), fill=hexc("#6d28d9"))

    # ---------------- INDEXING ----------------
    idx = [
        ("Vector Store", ["Milvus 2.5.27", "HNSW COSINE", "8,669×1024"], GREEN),
        ("BM25 Index", ["rank_bm25", "jieba 分词"], GREEN),
        ("Graph Store", ["9,760 节点", "35,073 边", "256 维向量"], PURPLE),
        ("Version Mgr", ["version_service.py", "159 份有效性审计"], GREEN),
        ("Audit Log", ["audit_log 旁路", "/stats 聚合"], GREEN),
        ("Drift Detect", ["未实现"], GRAY),
        ("MySQL", ["业务库", "不参与检索"], GRAY),
    ]
    x, step, w, y, h = 70, 265, 240, 720, 120
    for title, lines, color in idx:
        box(x, y, w, h, title, lines, color)
        x += step
    ar((70 + w, y + h / 2), (70 + step, y + h / 2), "#16a34a", 2)
    # 导出 -> Graph Store
    poly([(1790, 560), (1790, 620), (720, 620), (720, 720)])

    # ---------------- QUERY ----------------
    q = [
        ("User Query", ["自然语言问题"], BLUE),
        ("Q. Analyzer", ["筛选 + QUERY_PREFIX", "无意图/注入"], ORANGE),
        ("Hybrid Retriever", ["Milvus + BM25", "RRF k=60 / top-50"], GREEN),
        ("Reranker", ["bge-reranker", "+ GraphRAG α=0.05", "top-50 → 10"], GREEN),
        ("Generator", ["LLM API", "逐块流式下发"], GREEN),
        ("Guardrails", ["引用校验/拒答", "无数值/PII"], ORANGE),
        ("Answer + Citations", ["SSE 流式 / citation", "trace: token·成本"], GREEN),
    ]
    x, step, w, y, h = 70, 265, 240, 1020, 110
    for i, (title, lines, color) in enumerate(q):
        box(x + i * step, y, w, h, title, lines, color)
        if i:
            ar((x + (i - 1) * step + w, y + h / 2), (x + i * step, y + h / 2), "#475569", 2)

    # Semantic Cache bypass
    ar((180, 1020), (180, 960), "#94a3b8", 2, True)
    ar((180, 960), (1810, 960), "#94a3b8", 2, True)
    ar((1810, 960), (1810, 1020), "#94a3b8", 2, True)
    d.text((sc(1000), sc(950)), "Semantic Cache bypass（已实现：命中即回放）", font=font(sc(12)),
           fill=hexc("#15803d"), anchor="mm")

    # 离线流水线（替换原图 RAG 行）
    d.rounded_rectangle([sc(40), sc(1170), sc(1960), sc(1570)], radius=sc(14),
                        fill=hexc("#fbfdff"), outline=hexc("#e2e8f0"), width=sc(2))
    d.text((sc(70), sc(1186)), "离线流水线细化（对应上方 INGESTION / GRAPH BUILD 的逐步展开）",
           font=font(sc(15), True), fill=hexc("#0f172a"))

    def pipeline_row(y, label, color, input_lines, steps, palette):
        d.text((sc(70), sc(y - 26)), label, font=font(sc(13), True), fill=hexc(color))
        box(60, y, 220, 120, "输入", input_lines, GRAY, ts=14)
        x = 310
        for title, lines in steps:
            box(x, y, 300, 120, title, lines, palette, ts=14)
            ar((x - 30, y + 60), (x, y + 60), "#475569", 2)
            x += 330
        return x

    steps1 = [
        ("解析 + 清洗", ["脚本 pipeline.py", "PDF/DOCX → 文本", "去页脚/页码", "章节/条款锚点"]),
        ("条款切分", ["脚本 pipeline.py", "8,669 条", "长条 >1000 字", "重叠 80 字"]),
        ("bge-m3 向量化", ["脚本 embed.py", "1024 维", "normalize=True", "18 个分片 .npy"]),
        ("入 Milvus", ["脚本 ingest.py", "finance_clause", "8669×1024", "HNSW COSINE"]),
        ("MySQL 种子", ["脚本 seed_mysql.py", "chunks / 元数据", "knowledge_point", "业务库"]),
    ]
    steps2 = [
        ("规则抽取", ["脚本 kg/build_graph.py", "《X》第N条 引用", "章节/机关/标签", "泛称/别名归一"]),
        ("图构建", ["脚本 kg/build_graph.py", "6 类节点 / 9 类边", "9,760 节点", "35,073 条边"]),
        ("特征 + 划分", ["脚本 kg/features.py", "kg/split_lp.py", "按边 80/10/10", "按文档 5 折"]),
        ("HGT 训练", ["脚本 kg/train_hgt.py", "2 层 / 4 头 / 256", "200 轮", "val MRR 0.955"]),
        ("导出", ["脚本 kg/export_serving.py", "serving JSON + npz", "Clause 8,352×256", "Neo4j 16 CSV"]),
    ]
    pipeline_row(1240, "① 语料流水线", "#059669",
                 ["数据源 195 文件", "159 份法规", "元数据 159×19"], steps1, GREEN)
    pipeline_row(1440, "② 图谱流水线", "#7c3aed",
                 ["chunks 8,669", "元数据 159×19", "引用/章节/机关/标签"], steps2, PURPLE)
    # 语料 → 图谱
    poly([(790, 1360), (790, 1392), (170, 1392), (170, 1440)])
    d.text((sc(800), sc(1382)), "chunks + 元数据", font=font(sc(11)), fill=hexc("#6d28d9"))

    # 图例
    ly = 1588
    for lx, color, label in ((70, GREEN, "已跑通"), (205, ORANGE, "部分实现"),
                             (355, GRAY, "未实现 / 未接入"), (545, PURPLE, "图谱模块")):
        d.rectangle([sc(lx), sc(ly), sc(lx + 30), sc(ly + 20)], fill=hexc(color))
        d.text((sc(lx + 40), sc(ly + 10)), label, font=font(sc(12)), fill=hexc("#334155"), anchor="lm")
    d.line([sc(690), sc(ly + 10), sc(740), sc(ly + 10)], fill=hexc("#94a3b8"), width=sc(3))
    d.text((sc(750), sc(ly + 10)), "规划中", font=font(sc(12)), fill=hexc("#334155"), anchor="lm")

    d.text((sc(70), sc(1618)),
           "已接入主链路：Semantic Cache（命中回放）、Audit Log（audit_log 旁路写）、Version Mgr（159 份有效性审计 + /version /stats）；未接入：Drift、Vision/Layout/PII；GraphRAG 已接入重排（α=0.05）",
           font=font(sc(12)), fill=hexc("#15803d"))

    os.makedirs(PREVIEW, exist_ok=True)
    path = os.path.join(PREVIEW, "architecture-current-3band.png")
    img.resize((W, H), Image.LANCZOS).save(path)
    print("wrote", os.path.relpath(path, ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
