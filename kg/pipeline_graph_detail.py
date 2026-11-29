"""图谱构建流水线细化图（两行四列，从切片到导出）。

输出：kg/out/preview/pipeline-graph-detail.png
"""
from __future__ import annotations

import math
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREVIEW = os.path.join(ROOT, "kg", "out", "preview")
FONT = r"C:\Windows\Fonts\msyh.ttc"
FONT_B = r"C:\Windows\Fonts\msyhbd.ttc"

PURPLE = ("#f5f3ff", "#7c3aed")
GREEN = ("#ecfdf5", "#059669")
DARK = "#0f172a"


def font(size, bold=False):
    return ImageFont.truetype(FONT_B if bold else FONT, size)


def hexc(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def arrow(d, p1, p2, color, width=2, head=10):
    d.line([p1, p2], fill=color, width=width)
    ang = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
    d.polygon([p2,
               (p2[0] - head * math.cos(ang - 0.45), p2[1] - head * math.sin(ang - 0.45)),
               (p2[0] - head * math.cos(ang + 0.45), p2[1] - head * math.sin(ang + 0.45))],
              fill=color)


def main() -> int:
    W, H, S = 2400, 1240, 2
    img = Image.new("RGB", (W * S, H * S), "#ffffff")
    d = ImageDraw.Draw(img)

    def sc(v):
        return int(v * S)

    def stage(x, y, w, h, no, title, tag, lines, palette):
        x, y, w, h = sc(x), sc(y), sc(w), sc(h)
        fill, border = hexc(palette[0]), hexc(palette[1])
        d.rounded_rectangle([x, y, x + w, y + h], radius=14, fill=fill, outline=border, width=4)
        d.ellipse([x + 16, y + 16, x + 62, y + 62], fill=border)
        d.text((x + 39, y + 39), str(no), font=font(sc(18), True), fill="#ffffff", anchor="mm")
        d.text((x + 76, y + 28), title, font=font(sc(18), True), fill=hexc(DARK), anchor="lm")
        d.text((x + 76, y + 54), tag, font=font(sc(9)), fill=border, anchor="lm")
        d.multiline_text((x + 20, y + 82), "\n".join(lines), font=font(sc(11)),
                         fill=hexc("#334155"), spacing=7)

    # 标题
    d.text((sc(50), sc(32)), "图谱构建流水线（从切片到导出）", font=font(sc(32), True), fill=hexc(DARK))
    d.text((sc(50), sc(80)),
           "每一步对应一个可执行脚本；方框内是脚本、输入、参数、输出与实际产物路径",
           font=font(sc(13)), fill=hexc("#64748b"))

    w, h, step, y1, y2 = 540, 260, 570, 120, 430
    xs = [50 + i * step for i in range(4)]

    stages = [
        (1, "切片", "CHUNKING", [
            "脚本  脚本/pipeline.py",
            "输入  PDF/DOCX 159 份（195 个文件）",
            "参数  长条 >1000 字二次切；重叠 80 字",
            "      超短条 30 字；章节/条款锚点",
            "输出  8,156 条 chunk（159 个 jsonl）",
            "字段  clause_id / doc_id / clause_no",
            "      chapter / text / embed_text",
            "产物  产出/chunks/*.jsonl",
        ], PURPLE),
        (2, "规则抽取", "EXTRACTION", [
            "脚本  kg/build_graph.py",
            "输入  chunks + 产出/语料元数据.xlsx",
            "规则  《X》第N条（含范围/并列引用）",
            "      章节清理、法规别名归一、泛称过滤",
            "输出  211 条引用（136 条可定位到条文）",
            "      6 类节点候选 + 10 类边候选",
            "产物  citation_edges.csv",
            "      spotcheck_sample.csv（100 条待抽检）",
        ], PURPLE),
        (3, "图构建", "GRAPH", [
            "脚本  kg/build_graph.py（同一遍完成）",
            "节点  Clause / Chapter / Doc / Agency",
            "      TopicTag / ExternalLaw",
            "边    NEXT / IN_CHAPTER / IN_DOC / CITES",
            "      MENTIONS_DOC / MENTIONS_EXT / HAS_TAG ...",
            "规模  9,661 节点 / 33,960 边 / 0 孤立点",
            "设计  章节点星型，避免 51,038 条章内边",
            "产物  graph_stats.json / nodes.jsonl / edges.jsonl",
        ], PURPLE),
        (4, "节点特征", "FEATURES", [
            "脚本  kg/features.py",
            "输入  bge-m3 向量 8,156×1024",
            "聚合  Chapter / Doc / ExternalLaw / Agency",
            "      TopicTag：成员条文向量均值 + L2",
            "输出  6 类 .npy（38MB）",
            "质量  零向量行 = 0",
            "产物  features/*.npy",
            "      features/node_index.json",
        ], PURPLE),
        (5, "数据划分", "SPLIT", [
            "脚本  kg/split_lp.py（链接预测）",
            "      kg/split.py（检索口径 + 5 折）",
            "按边  80/10/10：train / val / test",
            "按文档 80/10/10 + 5 折（稀有边）",
            "示例  NEXT 12,796 / 1,599 / 1,599",
            "      CITES 86 / 11 / 11",
            "产物  edges_lp.npz / split_lp.json",
            "      edges.npz / split.json",
        ], PURPLE),
        (6, "HGT 训练", "TRAIN", [
            "脚本  kg/model_hgt.py + kg/train_hgt.py",
            "模型  HGTConv 2 层 / 4 头 / hidden 256",
            "任务  链接预测：正边 + 随机负例，BCE",
            "训练  Adam 1e-3，batch 4096，200 轮",
            "      early stop 30；按 val MRR 选模型",
            "指标  best val MRR 0.9552",
            "产物  model_hgt.pt（22.4MB）",
            "      embeddings.npz（8156×256）/ train_metrics.json",
        ], PURPLE),
        (7, "导出 serving", "EXPORT", [
            "脚本  kg/export_serving.py",
            "输出  nodes.json / adjacency.json",
            "      embeddings.npz（float16 1.54MB）",
            "      manifest.json（has_embeddings=true）",
            "消费  /api/v1/graph/stats|neighbors|subgraph",
            "      前端 /graph 页",
            "产物  kg/out/serving/",
            "下游  Graph Store（图 RAG 尚未接入）",
        ], GREEN),
        (8, "Neo4j / 预览", "DELIVER", [
            "脚本  kg/export_neo4j.py",
            "      kg/preview_graph.py / preview_hierarchy.py",
            "Neo4j  16 个 CSV + schema/load/queries.cypher",
            "启动  docker compose --profile graph up -d neo4j",
            "预览  法规/机关/标签三页 + schema + 2 张子图",
            "      层级图 hierarchy.png + 3 页 PDF",
            "产物  kg/neo4j/import/",
            "      kg/out/preview/",
        ], GREEN),
    ]

    for i, (no, title, tag, lines, palette) in enumerate(stages):
        row, col = divmod(i, 4)
        stage(xs[col], y1 if row == 0 else y2, w, h, no, title, tag, lines, palette)
        if col < 3:
            arrow(d, (sc(xs[col] + w + 2), sc((y1 if row == 0 else y2) + h / 2)),
                  (sc(xs[col] + step), sc((y1 if row == 0 else y2) + h / 2)),
                  hexc("#64748b"), sc(2), sc(10))
    # 行间连接：4 → 5（单条折线，只在终点画箭头）
    x_right = xs[3] + w / 2
    x_left = xs[0] + w / 2
    y_mid = y1 + h + 24
    pts = [(sc(x_right), sc(y1 + h + 2)), (sc(x_right), sc(y_mid)),
           (sc(x_left), sc(y_mid)), (sc(x_left), sc(y2))]
    for a, b in zip(pts, pts[1:]):
        d.line([a, b], fill=hexc("#64748b"), width=sc(2))
    arrow(d, pts[-2], pts[-1], hexc("#64748b"), sc(2), sc(10))

    # 执行顺序
    d.rounded_rectangle([sc(50), sc(730), sc(2350), sc(910)], radius=sc(14), fill=hexc("#0f172a"))
    d.text((sc(70), sc(748)), "执行顺序（仓库根目录）", font=font(sc(16), True), fill="#ffffff")
    left = [
        "python 脚本/pipeline.py --all",
        "python kg/build_graph.py",
        "python kg/features.py",
        "python kg/split_lp.py",
    ]
    right = [
        "py -3.13 kg/train_hgt.py --device cuda --epochs 200",
        "python kg/export_serving.py",
        "python kg/export_neo4j.py",
        "python kg/preview_graph.py",
    ]
    for i, cmd in enumerate(left):
        d.text((sc(70), sc(786 + i * 30)), f"{i + 1}. {cmd}", font=font(sc(13)), fill="#e2e8f0")
    for i, cmd in enumerate(right):
        d.text((sc(1180), sc(786 + i * 30)), f"{i + 5}. {cmd}", font=font(sc(12)), fill="#e2e8f0")

    # 下游
    d.rounded_rectangle([sc(50), sc(940), sc(2350), sc(1130)], radius=sc(14),
                        fill=hexc("#fbf8ff"), outline=hexc("#ddd6fe"), width=sc(2))
    d.text((sc(70), sc(956)), "下游：Graph Store → 图 RAG（当前未接入）",
           font=font(sc(16), True), fill=hexc("#6d28d9"))
    boxes = [
        (70, "Graph Store", ["serving 邻接表", "256 维向量"]),
        (480, "① 种子定位", ["RRF top-3", "doc_id / 子图"]),
        (890, "② 子图扩展", ["1 跳 CITES", "≤20 条"]),
        (1300, "③ 图特征", ["q_graph", "gnn_cos / graph_prox"]),
        (1710, "④ 融合评分", ["base + bge", "+ graph"]),
    ]
    for bx, title, lines in boxes:
        d.rounded_rectangle([sc(bx), sc(1000), sc(bx + 390), sc(1100)], radius=sc(10),
                            fill="#ffffff", outline=hexc("#7c3aed"), width=sc(2))
        d.text((sc(bx + 195), sc(1022)), title, font=font(sc(14), True), fill=hexc("#4c1d95"), anchor="mm")
        d.multiline_text((sc(bx + 195), sc(1060)), "\n".join(lines), font=font(sc(10)),
                         fill=hexc("#5b21b6"), anchor="mm", align="center")

    d.text((sc(70), sc(1150)),
           "图谱流水线消费的 chunks 来自语料流水线；HGT 产物目前只导出到 serving，尚未被 rag_core 的检索/重排读取。",
           font=font(sc(12)), fill=hexc("#64748b"))

    os.makedirs(PREVIEW, exist_ok=True)
    path = os.path.join(PREVIEW, "pipeline-graph-detail.png")
    img.resize((W, H), Image.LANCZOS).save(path)
    print("wrote", os.path.relpath(path, ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
