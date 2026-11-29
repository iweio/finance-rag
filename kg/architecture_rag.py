"""RAG 主流程架构图（不含 MySQL / Neo4j / Nginx / 图谱）。

输出：kg/out/preview/architecture-rag.png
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
GREEN = ("#ecfdf5", "#059669")
GRAY = ("#f1f5f9", "#64748b")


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


def arrow(d, p1, p2, color, width=2, head=11, dashed_line=False):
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
    W, H, S = 2300, 1150, 2
    img = Image.new("RGB", (W * S, H * S), "#ffffff")
    d = ImageDraw.Draw(img)

    def sc(v):
        return int(v * S)

    def bx(x, y, w, h, title, lines, palette, dashed_border=False, ts=15, ls=11):
        x, y, w, h = sc(x), sc(y), sc(w), sc(h)
        fill, border = hexc(palette[0]), hexc(palette[1])
        if dashed_border:
            for a, b in (((x, y), (x + w, y)), ((x + w, y), (x + w, y + h)),
                         ((x + w, y + h), (x, y + h)), ((x, y + h), (x, y))):
                dashed(d, a, b, border, width=3, dash=8, gap=5)
            d.rectangle([x + 2, y + 2, x + w - 2, y + h - 2], fill=fill)
        else:
            d.rounded_rectangle([x, y, x + w, y + h], radius=12, fill=fill,
                                outline=border, width=3)
        d.text((x + w / 2, y + 22), title, font=font(sc(ts), True), fill=hexc("#0f172a"), anchor="mm")
        if lines:
            d.multiline_text((x + w / 2, y + h / 2 + 14), "\n".join(lines), font=font(sc(ls)),
                             fill=hexc("#334155"), anchor="mm", align="center", spacing=4)

    def ar(p1, p2, color="#475569", width=2, dashed_line=False):
        arrow(d, (sc(p1[0]), sc(p1[1])), (sc(p2[0]), sc(p2[1])), hexc(color),
              width=width * S, head=11 * S, dashed_line=dashed_line)

    def poly_arrow(points, color="#059669", width=2):
        pts = [(sc(x), sc(y)) for x, y in points]
        for a, b in zip(pts, pts[1:]):
            dashed(d, a, b, hexc(color), width=width * S, dash=9 * S, gap=6 * S)
        a, b = pts[-2], pts[-1]
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        h = 11 * S
        d.polygon([b, (b[0] - h * math.cos(ang - 0.45), b[1] - h * math.sin(ang - 0.45)),
                   (b[0] - h * math.cos(ang + 0.45), b[1] - h * math.sin(ang + 0.45))],
                  fill=hexc(color))

    # 标题
    d.text((sc(50), sc(38)), "RAG 检索与生成流程", font=font(sc(36), True), fill=hexc("#0f172a"))
    d.text((sc(50), sc(88)),
           "离线建索引（上）→ 在线混合检索 → 重排 → 上下文组装 → 生成 → 引用校验（当前全部为已实现路径）",
           font=font(sc(14)), fill=hexc("#64748b"))

    # 离线
    d.rounded_rectangle([sc(40), sc(120), sc(2260), sc(300)], radius=sc(16),
                        fill=hexc("#f8fafc"), outline=hexc("#e2e8f0"), width=sc(2))
    d.text((sc(60), sc(138)), "① 离线：建索引", font=font(sc(16), True), fill=hexc("#047857"))
    bx(60, 175, 220, 90, "法规文件", ["PDF / DOCX", "159 份"], GREEN, ts=14, ls=10)
    bx(310, 175, 240, 90, "解析 + 条款切分", ["8,156 条", "条款级 chunk"], GREEN, ts=14, ls=10)
    bx(580, 175, 240, 90, "bge-m3 向量化", ["1024 维", "normalize=True"], GREEN, ts=14, ls=10)
    bx(850, 175, 340, 90, "两类索引", ["Milvus：HNSW COSINE", "BM25：jieba + BM25Okapi"], GREEN, ts=14, ls=10)
    ar((280, 220), (310, 220))
    ar((550, 220), (580, 220))
    ar((820, 220), (850, 220))

    # 在线
    d.rounded_rectangle([sc(40), sc(340), sc(2260), sc(1000)], radius=sc(16),
                        fill=hexc("#fffdf8"), outline=hexc("#fed7aa"), width=sc(2))
    d.text((sc(60), sc(358)), "② 在线：检索与生成", font=font(sc(16), True), fill=hexc("#b45309"))

    bx(60, 460, 180, 110, "用户 Query", ["自然语言问题"], ORANGE)
    bx(280, 460, 220, 110, "Query 处理", ["QUERY_PREFIX + bge-m3", "status/domain/org 过滤"], ORANGE)

    bx(540, 370, 260, 100, "向量检索", ["Milvus HNSW", "COSINE · ef=256", "top-50"], BLUE, ts=14, ls=10)
    bx(540, 590, 260, 100, "BM25 检索", ["jieba 分词", "精确匹配文号/简称", "top-50"], BLUE, ts=14, ls=10)
    ar((500, 515), (540, 420))
    ar((500, 515), (540, 640))

    bx(840, 460, 220, 110, "RRF 融合", ["k=60", "候选 top-50"], ORANGE)
    ar((800, 420), (840, 515))
    ar((800, 640), (840, 515))

    bx(1090, 460, 220, 110, "bge-reranker", ["精排 top-50", "→ top-10"], GREEN)
    bx(1340, 460, 160, 110, "top-k 证据", ["k = 10"], ORANGE)
    ar((1060, 515), (1090, 515))
    ar((1310, 515), (1340, 515))

    bx(1530, 460, 240, 110, "上下文组装", ["系统提示 + top-k 条文", "要求逐条引用"], ORANGE)
    bx(1800, 460, 200, 110, "LLM 生成", ["Qwen / DeepSeek", "OpenAI 兼容"], GRAY)
    ar((1500, 515), (1530, 515))
    ar((1770, 515), (1800, 515))

    bx(2030, 460, 200, 110, "引用校验", ["clause_id 必须存在", "不一致→拒答"], GREEN)
    ar((2000, 515), (2030, 515))

    # 答案 / 拒答
    bx(2030, 680, 200, 90, "答案 + 引用", ["逐条 citation"], GREEN, ts=14, ls=10)
    bx(1740, 680, 230, 90, "拒答", ["无证据 / 校验失败"], GRAY, ts=14, ls=10)
    ar((2130, 570), (2130, 680))
    ar((2030, 725), (1970, 725), "#94a3b8", 2, True)
    d.text((sc(1760), sc(785)), "证据不足或引用失败", font=font(sc(11)), fill=hexc("#64748b"))

    # 离线索引 → 在线检索（从左侧绕行，避免穿过"向量检索"框）
    poly_arrow([(1000, 265), (1000, 330), (515, 330), (515, 420), (540, 420)])
    poly_arrow([(1030, 265), (1030, 342), (525, 342), (525, 640), (540, 640)])
    d.text((sc(1050), sc(320)), "索引只读加载", font=font(sc(11)), fill=hexc("#047857"))

    # 参数注释
    d.text((sc(60), sc(930)),
           "关键参数：bge-m3 1024 维、Milvus HNSW M=16 / efConstruction=200 / search ef=256、BM25 k1=1.5 b=0.75、RRF k=60、reranker top-50→top-10、最终 k=10",
           font=font(sc(12)), fill=hexc("#475569"))
    d.text((sc(60), sc(960)),
           "引用校验：答案里的每个《法规》第 N 条必须能在 Milvus/chunks 中找到；找不到就删该句或整体拒答（不硬编引用）",
           font=font(sc(12)), fill=hexc("#475569"))

    os.makedirs(PREVIEW, exist_ok=True)
    path = os.path.join(PREVIEW, "architecture-rag.png")
    img.resize((W, H), Image.LANCZOS).save(path)
    print("wrote", os.path.relpath(path, ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
