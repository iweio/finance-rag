"""离线流水线单独成图：① 语料流水线 ② 图谱流水线（从全项目架构图抽出放大）。

输出：kg/out/preview/pipeline-corpus-graph.png
"""
from __future__ import annotations

import math
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREVIEW = os.path.join(ROOT, "kg", "out", "preview")
FONT = r"C:\Windows\Fonts\msyh.ttc"
FONT_B = r"C:\Windows\Fonts\msyhbd.ttc"

GREEN = ("#ecfdf5", "#059669")
PURPLE = ("#f5f3ff", "#7c3aed")
GRAY = ("#f1f5f9", "#64748b")
DARK = "#0f172a"


def font(size, bold=False):
    return ImageFont.truetype(FONT_B if bold else FONT, size)


def hexc(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def dashed(d, p1, p2, color, width=2, dash=8, gap=6):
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


def arrow(d, p1, p2, color, width=2, head=10, dashed_line=False):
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
    W, H, S = 2200, 1080, 2
    img = Image.new("RGB", (W * S, H * S), "#ffffff")
    d = ImageDraw.Draw(img)

    def sc(v):
        return int(v * S)

    def box(x, y, w, h, title, lines, palette, ts=15, ls=10):
        x, y, w, h = sc(x), sc(y), sc(w), sc(h)
        fill, border = hexc(palette[0]), hexc(palette[1])
        d.rounded_rectangle([x, y, x + w, y + h], radius=12, fill=fill,
                            outline=border, width=3)
        d.text((x + w / 2, y + 25), title, font=font(sc(ts), True), fill=hexc(DARK), anchor="mm")
        if lines:
            d.multiline_text((x + w / 2, y + h / 2 + 14), "\n".join(lines), font=font(sc(ls)),
                             fill=hexc("#334155"), anchor="mm", align="center", spacing=4)

    def ar(p1, p2, color="#475569", width=2, dashed_line=False):
        arrow(d, (sc(p1[0]), sc(p1[1])), (sc(p2[0]), sc(p2[1])), hexc(color),
              width=width * S, head=10 * S, dashed_line=dashed_line)

    def lane(top, bottom, label, color, sub):
        d.rounded_rectangle([sc(40), sc(top), sc(2160), sc(bottom)], radius=sc(16),
                            fill=hexc("#fbfdff"), outline=hexc(color), width=sc(2))
        d.text((sc(62), sc(top + 18)), label, font=font(sc(18), True), fill=hexc(color))
        d.text((sc(62), sc(top + 48)), sub, font=font(sc(11)), fill=hexc("#64748b"))

    # 标题
    d.text((sc(50), sc(36)), "离线流水线：语料构建 → 知识图谱构建", font=font(sc(32), True), fill=hexc(DARK))
    d.text((sc(50), sc(82)), "从 195 个源文件到 8,669 条可检索切片，再到 9,760 节点 / 35,073 边的图谱与 256 维表示",
           font=font(sc(13)), fill=hexc("#64748b"))

    # ① 语料
    lane(120, 470, "① 语料流水线", "#059669", "输入：PDF/DOCX 195 个文件、159 份法规；输出：Milvus 8,669 行 + MySQL 种子")
    box(60, 190, 220, 120, "输入", ["数据源 195 文件", "159 份法规", "元数据 159×19"], GRAY, ts=14)
    steps1 = [
        ("解析 + 清洗", ["PDF/DOCX → 文本", "去页脚/页码", "章节/条款锚点"]),
        ("条款切分", ["8,669 条", "超长条 >1000 字", "滑窗重叠 80 字"]),
        ("bge-m3 向量化", ["1024 维", "normalize=True", "9 个分片 .npy"]),
        ("入 Milvus", ["finance_clause", "8,669×1024", "HNSW COSINE"]),
        ("MySQL 种子", ["chunks / 元数据", "knowledge_point", "seed_mysql.py"]),
    ]
    x0, step, w, y, h = 320, 330, 300, 190, 120
    for i, (title, lines) in enumerate(steps1):
        box(x0 + i * step, y, w, h, title, lines, GREEN, ts=14, ls=10)
        if i:
            ar((x0 + (i - 1) * step + w, y + h / 2), (x0 + i * step, y + h / 2))

    # ② 图谱
    lane(520, 930, "② 图谱流水线", "#7c3aed", "输入：chunks + 元数据；输出：serving 向量/邻接表 + Neo4j 导入包")
    box(60, 600, 220, 130, "输入", ["chunks 8,669 条", "元数据 159×19", "引用/章节/机关/标签"], GRAY, ts=14)
    steps2 = [
        ("规则抽取", ["《X》第N条 引用", "泛称过滤 / 别名归一", "机关/标签拆分"]),
        ("图构建", ["6 类节点 / 10 类边", "9,661 节点", "33,960 条边"]),
        ("特征 + 划分", ["bge-m3 聚合 1024 维", "按边 80/10/10", "按文档 5 折"]),
        ("HGT 训练", ["2 层 / 4 头 / 256", "链接预测 200 轮", "val MRR 0.955"]),
        ("导出", ["serving JSON + npz", "Clause 8352×256", "Neo4j 16 CSV"]),
    ]
    y = 600
    for i, (title, lines) in enumerate(steps2):
        box(x0 + i * step, y, w, 130, title, lines, PURPLE, ts=14, ls=10)
        if i:
            ar((x0 + (i - 1) * step + w, y + 65), (x0 + i * step, y + 65))

    # 语料 → 图谱 依赖：切分后的 chunks 是图谱输入（从左侧绕行，避开文字）
    ar((470, 310), (470, 420), "#7c3aed", 2, True)
    ar((470, 420), (25, 420), "#7c3aed", 2, True)
    ar((25, 420), (25, 665), "#7c3aed", 2, True)
    ar((25, 665), (60, 665), "#7c3aed", 2, True)
    d.text((sc(500), sc(412)), "chunks + 元数据 → 图谱流水线", font=font(sc(11)),
           fill=hexc("#6d28d9"))

    # 阶段产物注记
    d.text((sc(320), sc(447)),
           "阶段产物：产出/chunks/*.jsonl（159 个文件）· 产出/embeddings/*.npy（9 个分片）· Milvus finance_clause 8,156 行",
           font=font(sc(10)), fill=hexc("#047857"))
    d.text((sc(320), sc(790)),
           "阶段产物：kg/out/nodes.jsonl · edges.jsonl · split/edges_lp.npz · model_hgt.pt · serving/{nodes,adjacency,embeddings} · neo4j/import",
           font=font(sc(11)), fill=hexc("#6d28d9"))

    # 底部产物条
    d.rounded_rectangle([sc(60), sc(960), sc(2140), sc(1020)], radius=sc(10),
                        fill=hexc("#f8fafc"), outline=hexc("#e2e8f0"), width=sc(2))
    d.text((sc(80), sc(990)),
           "产物：产出/chunks（8,156）· 产出/embeddings（8156×1024）· Milvus finance_clause（8,156 行）· kg/out/serving（邻接表 + 256 维）· kg/neo4j/import（16 CSV）",
           font=font(sc(12)), fill=hexc("#334155"), anchor="lm")
    d.text((sc(60), sc(1045)),
           "线上检索只读 Milvus / BM25 / serving，不重跑流水线；图谱与向量均由离线批处理生成。",
           font=font(sc(11)), fill=hexc("#64748b"))

    os.makedirs(PREVIEW, exist_ok=True)
    path = os.path.join(PREVIEW, "pipeline-corpus-graph.png")
    img.resize((W, H), Image.LANCZOS).save(path)
    print("wrote", os.path.relpath(path, ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
