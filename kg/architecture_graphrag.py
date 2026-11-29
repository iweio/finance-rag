"""GraphRAG 架构图：知识图谱在检索链路里的位置。

实线 = 当前已实现；红色虚线 = 规划中的图增强重排（尚未接入 rag_core）。
输出：kg/out/preview/architecture-graphrag.png
"""
from __future__ import annotations

import math
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREVIEW = os.path.join(ROOT, "kg", "out", "preview")
FONT = r"C:\Windows\Fonts\msyh.ttc"
FONT_B = r"C:\Windows\Fonts\msyhbd.ttc"

BLUE = ("#e0f2fe", "#0284c7")
ORANGE = ("#fff7ed", "#ea580c")
PURPLE = ("#f3e8ff", "#7c3aed")
GRAY = ("#f1f5f9", "#64748b")
RED = ("#fef2f2", "#dc2626")
GREEN = ("#ecfdf5", "#059669")


def font(size: int, bold: bool = False):
    return ImageFont.truetype(FONT_B if bold else FONT, size)


def hexc(c: str):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def dashed(draw, p1, p2, color, width=2, dash=10, gap=7):
    x1, y1 = p1
    x2, y2 = p2
    length = math.hypot(x2 - x1, y2 - y1)
    if length == 0:
        return
    ux, uy = (x2 - x1) / length, (y2 - y1) / length
    t = 0
    while t < length:
        e = min(t + dash, length)
        draw.line([(x1 + ux * t, y1 + uy * t), (x1 + ux * e, y1 + uy * e)], fill=color, width=width)
        t = e + gap


def arrow(draw, p1, p2, color, width=2, head=10, dash=False):
    if dash:
        dashed(draw, p1, p2, color, width, dash=9, gap=6)
    else:
        draw.line([p1, p2], fill=color, width=width)
    ang = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
    tip = p2
    left = (tip[0] - head * math.cos(ang - 0.45), tip[1] - head * math.sin(ang - 0.45))
    right = (tip[0] - head * math.cos(ang + 0.45), tip[1] - head * math.sin(ang + 0.45))
    draw.polygon([tip, left, right], fill=color)


def box(draw, x, y, w, h, title, lines, palette, dashed_border=False, title_size=15, line_size=11):
    fill, border = hexc(palette[0]), hexc(palette[1])
    if dashed_border:
        # 虚线圆角框：先画 4 条虚线边 + 四角，简化用虚线矩形
        for a, b in (((x, y), (x + w, y)), ((x + w, y), (x + w, y + h)),
                     ((x + w, y + h), (x, y + h)), ((x, y + h), (x, y))):
            dashed(draw, a, b, border, width=3, dash=8, gap=5)
        draw.rectangle([x + 2, y + 2, x + w - 2, y + h - 2], fill=fill)
    else:
        draw.rounded_rectangle([x, y, x + w, y + h], radius=12, fill=fill,
                               outline=border, width=3)
    draw.text((x + w / 2, y + 22), title, font=font(title_size, True),
              fill=hexc("#0f172a"), anchor="mm")
    if lines:
        draw.multiline_text((x + w / 2, y + h / 2 + 12), "\n".join(lines),
                            font=font(line_size), fill=hexc("#334155"),
                            anchor="mm", align="center", spacing=4)


def main() -> int:
    W, H, S = 2200, 1400, 2
    img = Image.new("RGB", (W * S, H * S), "#ffffff")
    d = ImageDraw.Draw(img)

    def sc(v):
        return int(v * S)

    def bx(x, y, w, h, title, lines, palette, **kw):
        box(d, sc(x), sc(y), sc(w), sc(h), title, lines, palette,
            title_size=sc(kw.pop("title_size", 15)), line_size=sc(kw.pop("line_size", 11)), **kw)

    def ar(p1, p2, color="#475569", width=2, **kw):
        arrow(d, (sc(p1[0]), sc(p1[1])), (sc(p2[0]), sc(p2[1])),
              hexc(color), width=width * S, head=10 * S, **kw)

    # ---------------- 标题 / 图例 ----------------
    d.text((sc(50), sc(40)), "知识图谱如何参与 RAG 检索（GraphRAG 架构）",
           font=font(sc(32), True), fill=hexc("#0f172a"))
    d.text((sc(50), sc(84)),
           "实线 = 当前已实现；红色虚线 = 图增强重排，尚未接入 rag_core",
           font=font(sc(14)), fill=hexc("#64748b"))
    d.line([sc(1590), sc(58), sc(1640), sc(58)], fill=hexc("#475569"), width=sc(3))
    d.text((sc(1650), sc(58)), "已实现", font=font(sc(12)), fill=hexc("#334155"), anchor="lm")
    dashed(d, (sc(1780), sc(58)), (sc(1830), sc(58)), hexc("#dc2626"), width=sc(3))
    d.text((sc(1840), sc(58)), "待接入", font=font(sc(12)), fill=hexc("#b91c1c"), anchor="lm")
    d.line([sc(1590), sc(88), sc(1640), sc(88)], fill=hexc("#059669"), width=sc(3))
    d.text((sc(1650), sc(88)), "当前重排", font=font(sc(12)), fill=hexc("#047857"), anchor="lm")

    # ---------------- 离线构建 ----------------
    d.rounded_rectangle([sc(40), sc(120), sc(2160), sc(440)], radius=sc(16),
                        fill=hexc("#f8fafc"), outline=hexc("#e2e8f0"), width=sc(2))
    d.text((sc(58), sc(140)), "离线构建（已完成）", font=font(sc(16), True), fill=hexc("#0369a1"))

    tops = [
        (60, 220, 210, "法规文件", ["PDF / DOCX", "159 份"], BLUE),
        (295, 220, 230, "解析 + 条款切分", ["8,156 条", "条款级 chunk"], BLUE),
        (550, 220, 250, "规则抽取", ["《X》第N条 引用", "章节 / 机关 / 标签"], BLUE),
        (825, 220, 250, "知识图谱", ["9,661 节点", "33,960 条边"], PURPLE),
        (1100, 220, 220, "HGT 训练", ["链接预测 200 轮", "val MRR 0.955"], PURPLE),
        (1345, 220, 220, "条文表示", ["8,156 × 256", "float16 导出"], PURPLE),
        (1590, 220, 220, "serving", ["nodes / adjacency", "embeddings.npz"], GREEN),
        (1835, 220, 250, "Neo4j", ["16 个 CSV", "Analytics 用"], GRAY),
    ]
    for x, y, w, title, lines, pal in tops:
        bx(x, y, w, 105, title, lines, pal)
    for (x1, y1, w1, *_), (x2, y2, *_ ) in zip(tops, tops[1:]):
        ar((x1 + w1, y1 + 52), (x2, y2 + 52))

    # ---------------- 在线检索 ----------------
    d.rounded_rectangle([sc(40), sc(470), sc(2160), sc(1130)], radius=sc(16),
                        fill=hexc("#fffdf8"), outline=hexc("#fed7aa"), width=sc(2))
    d.text((sc(58), sc(492)), "在线检索（实线已实现 / 红虚线待接入）",
           font=font(sc(16), True), fill=hexc("#b45309"))

    # serving → 图特征（直角虚线，画在色块之后，避免被底色盖住）
    def poly_arrow(points, color="#dc2626", width=2):
        pts = [(sc(x), sc(y)) for x, y in points]
        for a, b in zip(pts, pts[1:-1]):
            dashed(d, a, b, hexc(color), width=width * S, dash=9 * S, gap=6 * S)
        a, b = pts[-2], pts[-1]
        dashed(d, a, b, hexc(color), width=width * S, dash=9 * S, gap=6 * S)
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        h = 10 * S
        d.polygon([b, (b[0] - h * math.cos(ang - 0.45), b[1] - h * math.sin(ang - 0.45)),
                   (b[0] - h * math.cos(ang + 0.45), b[1] - h * math.sin(ang + 0.45))],
                  fill=hexc(color))

    poly_arrow([(1700, 325), (1700, 450), (1120, 450), (1120, 556)])
    poly_arrow([(1770, 325), (1770, 464), (1190, 464), (1190, 556)])
    d.rectangle([sc(1350), sc(420), sc(1690), sc(440)], fill="#ffffff")
    d.text((sc(1352), sc(430)), "serving：embeddings.npz / adjacency.json",
           font=font(sc(10)), fill=hexc("#b91c1c"), anchor="lm")

    y = 560
    online = [
        (60, y, 170, "用户 Query", ["自然语言问题"], ORANGE),
        (260, y, 210, "Query Analyzer", ["筛选条件（部分）", "意图/注入：规划"], ORANGE),
        (500, y, 210, "混合检索", ["bge-m3 向量", "BM25 关键词"], ORANGE),
        (740, y, 185, "RRF 融合", ["k=60", "候选 top-50"], ORANGE),
        (955, y, 300, "图特征构建器", ["q_graph = Σ wᵢ·zᵢ（种子）", "gnn_cos = cos(q_graph, z_c)",
                                      "graph_prox = 1/2 跳加权", "degree / status"], RED, True),
        (1285, y, 210, "图重排 Ranker", ["logistic / 线性", "base_score + 图特征"], RED, True),
        (1525, y, 160, "top-k 证据", ["k = 10"], ORANGE),
        (1715, y, 180, "LLM 生成", ["Qwen / DeepSeek"], ORANGE),
        (1925, y, 190, "答案 + 引用", ["逐条 citation", "引用校验 / 拒答"], ORANGE),
    ]
    for x, yy, w, title, lines, pal, *rest in online:
        bx(x, yy, w, 120, title, lines, pal, dashed_border=bool(rest and rest[0]))

    for (x1, y1, w1, *_), (x2, y2, *_ ) in zip(online, online[1:]):
        planned = (x1 + w1) in (1255, 1495)  # 进入图特征 / 进入图重排
        ar((x1 + w1, y1 + 60), (x2, y2 + 60), "#dc2626" if planned else "#475569",
           width=3 if planned else 2, dash=planned)

    # 向量库 / BM25
    bx(500, 790, 200, 90, "Milvus", ["HNSW COSINE", "8,156 行"], BLUE, title_size=14, line_size=10)
    bx(720, 790, 150, 90, "BM25", ["倒排索引"], BLUE, title_size=14, line_size=10)
    ar((600, 790), (600, 690))
    ar((795, 790), (640, 690))

    # 当前重排（bge-reranker）
    bx(955, 800, 300, 90, "bge-reranker（当前路径）", ["不含图特征", "top-50 → top-10"], GREEN,
       title_size=14, line_size=10)
    ar((830, 690), (1000, 800), "#059669", width=2)
    ar((1255, 845), (1580, 690), "#059669", width=2, dash=True)
    d.text((sc(1300), sc(880)), "当前：RRF → bge-reranker → top-k", font=font(sc(11)),
           fill=hexc("#047857"))

    # 种子说明 + 待接入提示（放到色块下方空白处，避免压住绿色箭头）
    d.text((sc(955), sc(985)),
           "红色虚线 = 图增强重排，当前 rag_core 尚未接入",
           font=font(sc(12), True), fill=hexc("#b91c1c"))
    d.text((sc(955), sc(1018)),
           "种子 = RRF top-3；q_graph 为 256 维 GNN 向量的加权平均，与候选 z_c 同空间；"
           "graph_prox 按 CITES/IN_CHAPTER/NEXT 加权取 1~2 跳",
           font=font(sc(11)), fill=hexc("#7c3aed"))

    # ---------------- 存储 / 展示 ----------------
    d.rounded_rectangle([sc(40), sc(1160), sc(2160), sc(1330)], radius=sc(16),
                        fill=hexc("#f8fafc"), outline=hexc("#e2e8f0"), width=sc(2))
    d.text((sc(58), sc(1180)), "存储与展示（不参与请求主链路）", font=font(sc(15), True),
           fill=hexc("#475569"))
    bx(60, 1210, 250, 85, "serving 产物", ["JSON + npz"], GREEN, title_size=14, line_size=10)
    bx(340, 1210, 230, 85, "/api/v1/graph/*", ["stats / neighbors", "subgraph"], GRAY, title_size=14, line_size=10)
    bx(600, 1210, 200, 85, "前端 /graph", ["子图 + 过滤"], GRAY, title_size=14, line_size=10)
    bx(830, 1210, 230, 85, "Neo4j Browser", ["Cypher 分析"], GRAY, title_size=14, line_size=10)
    bx(1090, 1210, 240, 85, "预览图 / PDF", ["层级图 + 分层页"], GRAY, title_size=14, line_size=10)
    bx(1360, 1210, 330, 85, "MySQL 8.0 · rag_finance",
       ["user / session / qa_history", "favorite / knowledge_point"], GRAY, title_size=14, line_size=10)
    d.text((sc(1370), sc(1305)), "业务库：问答后写历史、收藏；不参与检索",
           font=font(sc(9)), fill=hexc("#64748b"))
    ar((310, 1252), (340, 1252), "#94a3b8")
    ar((570, 1252), (600, 1252), "#94a3b8")

    # ---------------- 脚注 ----------------
    d.text((sc(50), sc(1352)),
           "注意：当前 rag_core 未引用 graph；红色虚线部分为设计，接入后需用 50 题评 top-1 / MRR（基线 top-5 已 47/47，不能看召回率）",
           font=font(sc(12)), fill=hexc("#b91c1c"))

    os.makedirs(PREVIEW, exist_ok=True)
    path = os.path.join(PREVIEW, "architecture-graphrag.png")
    img.resize((W, H), Image.LANCZOS).save(path)
    print("wrote", os.path.relpath(path, ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
