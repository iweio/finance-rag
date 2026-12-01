"""RAG × 知识图谱：互相扶助的检索架构（不含前后端/业务库）。

输出：kg/out/preview/architecture-rag-graph.png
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
GREEN = ("#ecfdf5", "#059669")
GRAY = ("#f1f5f9", "#64748b")


def font(size, bold=False):
    return ImageFont.truetype(FONT_B if bold else FONT, size)


def hexc(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def arrow(d, p1, p2, color, width=2, head=11):
    d.line([p1, p2], fill=color, width=width)
    ang = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
    d.polygon([p2,
               (p2[0] - head * math.cos(ang - 0.45), p2[1] - head * math.sin(ang - 0.45)),
               (p2[0] - head * math.cos(ang + 0.45), p2[1] - head * math.sin(ang + 0.45))],
              fill=color)


def main() -> int:
    W, H, S = 2300, 1200, 2
    img = Image.new("RGB", (W * S, H * S), "#ffffff")
    d = ImageDraw.Draw(img)

    def sc(v):
        return int(v * S)

    def bx(x, y, w, h, title, lines, palette, ts=15, ls=10):
        x, y, w, h = sc(x), sc(y), sc(w), sc(h)
        fill, border = hexc(palette[0]), hexc(palette[1])
        d.rounded_rectangle([x, y, x + w, y + h], radius=12, fill=fill,
                            outline=border, width=3)
        d.text((x + w / 2, y + 22), title, font=font(sc(ts), True), fill=hexc("#0f172a"), anchor="mm")
        if lines:
            d.multiline_text((x + w / 2, y + h / 2 + 14), "\n".join(lines), font=font(sc(ls)),
                             fill=hexc("#334155"), anchor="mm", align="center", spacing=4)

    def ar(p1, p2, color="#475569", width=2):
        arrow(d, (sc(p1[0]), sc(p1[1])), (sc(p2[0]), sc(p2[1])), hexc(color),
              width=width * S, head=11 * S)

    def poly(points, color="#059669", width=2):
        pts = [(sc(x), sc(y)) for x, y in points]
        for a, b in zip(pts, pts[1:]):
            d.line([a, b], fill=hexc(color), width=width * S)
        a, b = pts[-2], pts[-1]
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        h = 11 * S
        d.polygon([b, (b[0] - h * math.cos(ang - 0.45), b[1] - h * math.sin(ang - 0.45)),
                   (b[0] - h * math.cos(ang + 0.45), b[1] - h * math.sin(ang + 0.45))],
                  fill=hexc(color))

    # 标题
    d.text((sc(50), sc(36)), "RAG × 知识图谱：互相扶助的检索架构",
           font=font(sc(36), True), fill=hexc("#0f172a"))
    d.text((sc(50), sc(86)),
           "RAG 负责语义召回；图谱负责消歧、结构定位、多跳扩展与重排；双向箭头是两者交换的信息",
           font=font(sc(14)), fill=hexc("#64748b"))

    # 两条泳道
    d.rounded_rectangle([sc(30), sc(170), sc(2270), sc(560)], radius=sc(16),
                        fill=hexc("#f8fbff"), outline=hexc("#bae6fd"), width=sc(2))
    d.text((sc(50), sc(188)), "RAG 检索链路（语义召回）", font=font(sc(17), True), fill=hexc("#0369a1"))

    d.rounded_rectangle([sc(30), sc(620), sc(2270), sc(1010)], radius=sc(16),
                        fill=hexc("#fbf8ff"), outline=hexc("#ddd6fe"), width=sc(2))
    d.text((sc(50), sc(638)), "知识图谱（结构定位）", font=font(sc(17), True), fill=hexc("#6d28d9"))

    # RAG 框
    y = 300
    bx(50, y, 160, 120, "用户 Query", ["自然语言问题"], ORANGE)
    bx(240, y, 210, 120, "Query 处理", ["QUERY_PREFIX + bge-m3", "法规名/条款号识别"], ORANGE)
    bx(480, y, 240, 120, "混合检索", ["Milvus 向量 top-50", "BM25 关键词 top-50"], BLUE)
    bx(750, y, 160, 120, "RRF 融合", ["k=60", "候选 top-50"], BLUE)
    bx(940, y, 300, 120, "图辅助检索", ["① top-3 种子 → 子图", "② q_graph = Σ wᵢ·zᵢ",
                                      "③ gnn_cos / graph_prox", "④ 1 跳引用扩展"], PURPLE, ts=14, ls=10)
    bx(1270, y, 220, 120, "融合重排", ["base + bge_rerank", "+ gnn_cos + prox", "top-10"], GREEN, ts=14)
    bx(1520, y, 220, 120, "上下文组装", ["top-10 条文", "+ 图谱扩展条文"], ORANGE, ts=14)
    bx(1770, y, 180, 120, "LLM 生成", ["Qwen / DeepSeek"], GRAY, ts=14)
    bx(1980, y, 220, 120, "引用校验", ["clause_id 必须存在", "失败→删句/拒答"], GREEN, ts=14)
    bx(1980, 470, 220, 90, "答案 + 引用", ["逐条 citation"], GREEN, ts=14, ls=10)

    for p1, p2 in (((210, 360), (240, 360)), ((450, 360), (480, 360)),
                   ((720, 360), (750, 360)), ((910, 360), (940, 360)),
                   ((1240, 360), (1270, 360)), ((1490, 360), (1520, 360)),
                   ((1740, 360), (1770, 360)), ((1950, 360), (1980, 360)),
                   ((2090, 420), (2090, 470))):
        ar(p1, p2)

    # 图谱框
    ky = 730
    bx(50, ky, 210, 110, "条文 + 元数据", ["8,669 条 chunk", "159×19 元数据"], PURPLE, ts=14, ls=10)
    bx(290, ky, 210, 110, "规则抽取", ["《X》第N条 引用", "章节/机关/标签"], PURPLE, ts=14, ls=10)
    bx(530, ky, 200, 110, "知识图谱", ["9,661 节点", "33,960 条边"], PURPLE, ts=14, ls=10)
    bx(760, ky, 180, 110, "HGT 训练", ["链接预测", "256 维表示"], PURPLE, ts=14, ls=10)
    bx(970, ky, 240, 110, "图服务", ["adjacency.json", "embeddings.npz"], GREEN, ts=14, ls=10)
    bx(1240, ky, 220, 110, "子图查询", ["1~2 跳邻居", "CITES/IN_CHAPTER"], PURPLE, ts=14, ls=10)
    bx(1490, ky, 240, 110, "反馈更新", ["边置信度 / 缺失边", "来自引用校验"], GREEN, ts=14, ls=10)

    for p1, p2 in (((260, 785), (290, 785)), ((500, 785), (530, 785)),
                   ((730, 785), (760, 785)), ((940, 785), (970, 785)),
                   ((1210, 785), (1240, 785))):
        ar(p1, p2)

    # ① RAG → 图谱：种子定位子图
    ar((1020, 420), (1020, ky), "#ea580c", 3)
    d.text((sc(1030), sc(575)), "① 种子条文定位子图", font=font(sc(12), True), fill=hexc("#c2410c"))

    # ② 图谱 → RAG：邻居 + GNN 向量
    ar((1120, ky), (1120, 420), "#7c3aed", 3)
    d.text((sc(1130), sc(610)), "② 邻居 + GNN 向量", font=font(sc(12), True), fill=hexc("#6d28d9"))

    # ③ 图谱扩展 → 上下文
    ar((1350, ky), (1600, 420), "#7c3aed", 3)
    d.text((sc(1370), sc(560)), "③ 引用条文补上下文", font=font(sc(12), True), fill=hexc("#6d28d9"))

    # ④ 引用校验 → 图谱反馈
    poly([(2090, 560), (2090, 600), (1610, 600), (1610, ky)], "#059669", 2)
    d.text((sc(1850), sc(585)), "④ 校验反馈", font=font(sc(12), True), fill=hexc("#047857"))

    # 反馈 → 子图查询（更新边权重）
    ar((1490, 790), (1460, 790), "#059669", 2)
    d.text((sc(1360), sc(812)), "更新边权重", font=font(sc(10)), fill=hexc("#047857"))

    # 图例
    ly = 1050
    d.line([sc(50), sc(ly), sc(110), sc(ly)], fill=hexc("#0284c7"), width=sc(3))
    d.text((sc(120), sc(ly)), "RAG 检索链路", font=font(sc(12)), fill=hexc("#334155"), anchor="lm")
    d.line([sc(300), sc(ly), sc(360), sc(ly)], fill=hexc("#ea580c"), width=sc(3))
    d.text((sc(370), sc(ly)), "RAG → 图谱", font=font(sc(12)), fill=hexc("#334155"), anchor="lm")
    d.line([sc(530), sc(ly), sc(590), sc(ly)], fill=hexc("#7c3aed"), width=sc(3))
    d.text((sc(600), sc(ly)), "图谱 → RAG", font=font(sc(12)), fill=hexc("#334155"), anchor="lm")
    d.line([sc(760), sc(ly), sc(820), sc(ly)], fill=hexc("#059669"), width=sc(3))
    d.text((sc(830), sc(ly)), "校验反馈", font=font(sc(12)), fill=hexc("#334155"), anchor="lm")

    # 注释
    d.text((sc(50), sc(1090)),
           "融合重排：score = α·bge_rerank + β·gnn_cos + γ·graph_prox + δ·base；graph_prox 按 CITES 1.2 / IN_CHAPTER 0.8 / NEXT 0.6 加权取 1~2 跳",
           font=font(sc(12)), fill=hexc("#475569"))
    d.text((sc(50), sc(1120)),
           "消歧：Query 里的《法规》第 N 条先经图谱落到 doc_id，避免同名条文串档；上下文扩展最多 1 跳、默认 ≤20 条，防止噪声与 token 膨胀",
           font=font(sc(12)), fill=hexc("#475569"))

    os.makedirs(PREVIEW, exist_ok=True)
    path = os.path.join(PREVIEW, "architecture-rag-graph.png")
    img.resize((W, H), Image.LANCZOS).save(path)
    print("wrote", os.path.relpath(path, ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
