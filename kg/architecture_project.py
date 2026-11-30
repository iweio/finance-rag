"""全项目架构图：客户端 → Nginx → FastAPI/RagEngine → 存储，以及两条离线流水线。

输出：kg/out/preview/architecture-project.png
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
RED = ("#fef2f2", "#dc2626")


def font(size, bold=False):
    return ImageFont.truetype(FONT_B if bold else FONT, size)


def hexc(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def dashed(d, p1, p2, color, width=2, dash=10, gap=7):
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


def arrow(d, p1, p2, color, width=2, head=11, dash=False):
    if dash:
        dashed(d, p1, p2, color, width, 9, 6)
    else:
        d.line([p1, p2], fill=color, width=width)
    ang = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
    tip = p2
    d.polygon([tip,
               (tip[0] - head * math.cos(ang - 0.45), tip[1] - head * math.sin(ang - 0.45)),
               (tip[0] - head * math.cos(ang + 0.45), tip[1] - head * math.sin(ang + 0.45))],
              fill=color)


def main() -> int:
    W, H, S = 2400, 1600, 2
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
            d.multiline_text((x + w / 2, y + h / 2 + 12), "\n".join(lines), font=font(sc(ls)),
                             fill=hexc("#334155"), anchor="mm", align="center", spacing=4)

    def ar(p1, p2, color="#475569", width=2, dash=False):
        arrow(d, (sc(p1[0]), sc(p1[1])), (sc(p2[0]), sc(p2[1])),
              hexc(color), width=width * S, head=11 * S, dash=dash)

    # 标题 / 图例
    d.text((sc(50), sc(40)), "金融制度知识库 RAG — 全项目架构", font=font(sc(36), True), fill=hexc("#0f172a"))
    d.text((sc(50), sc(92)),
           "客户端 / 接入 / 应用 / 检索 / 存储 / 离线流水线；实线=已实现，红虚线=待接入，灰虚线=可选",
           font=font(sc(14)), fill=hexc("#64748b"))
    d.line([sc(1640), sc(58), sc(1690), sc(58)], fill=hexc("#475569"), width=sc(3))
    d.text((sc(1700), sc(58)), "已实现", font=font(sc(12)), fill=hexc("#334155"), anchor="lm")
    dashed(d, (sc(1820), sc(58)), (sc(1870), sc(58)), hexc("#dc2626"), width=sc(3))
    d.text((sc(1880), sc(58)), "待接入", font=font(sc(12)), fill=hexc("#b91c1c"), anchor="lm")
    dashed(d, (sc(2000), sc(58)), (sc(2050), sc(58)), hexc("#94a3b8"), width=sc(3))
    d.text((sc(2060), sc(58)), "可选", font=font(sc(12)), fill=hexc("#64748b"), anchor="lm")

    # 客户端
    bx(80, 140, 430, 90, "浏览器（Vue3 SPA）",
       ["Vue3 + Vite + Element Plus + Pinia", "问答/检索/条文/图谱/历史/收藏/登录"], ORANGE)
    bx(550, 140, 260, 90, "Postman / curl", ["接口联调"], GRAY)
    bx(850, 140, 300, 90, "离线静态预览", ["文档/预览/index.html"], GRAY)
    ar((295, 230), (295, 270))

    # 接入层
    bx(80, 270, 500, 90, "Nginx :80",
       ["静态资源 + /api 反向代理", "SSE：proxy_buffering off"], BLUE)
    bx(620, 270, 420, 90, "Docker network", ["backend / mysql / milvus / neo4j", "同一 bridge 网络"], GRAY)
    ar((300, 360), (300, 420))

    # 应用层
    d.rounded_rectangle([sc(60), sc(420), sc(1140), sc(760)], radius=sc(16),
                        fill=hexc("#f8fafc"), outline=hexc("#cbd5e1"), width=sc(2))
    d.text((sc(80), sc(440)), "FastAPI backend :8000", font=font(sc(19), True), fill=hexc("#0f172a"))
    bx(90, 490, 220, 80, "认证 / JWT", ["bcrypt + HS256"], BLUE)
    bx(330, 490, 320, 80, "13 个 HTTP 接口", ["chat / search / clause / history", "favorite / meta / health / graph"], BLUE)
    bx(670, 490, 210, 80, "GraphService", ["stats / neighbors", "subgraph"], BLUE)
    bx(900, 490, 210, 80, "MetaService", ["xlsx 筛选字典"], BLUE)
    bx(90, 600, 300, 80, "SQLAlchemy ORM", ["user / session / qa_history", "favorite / knowledge_point"], BLUE)
    bx(410, 600, 260, 80, "统一响应 / 错误码", ["40001…50301"], BLUE)
    bx(690, 600, 200, 80, "SSE 事件", ["delta / done / error"], BLUE)

    # RAG core
    d.rounded_rectangle([sc(1170), sc(420), sc(2340), sc(760)], radius=sc(16),
                        fill=hexc("#fffdf8"), outline=hexc("#fed7aa"), width=sc(2))
    d.text((sc(1190), sc(440)), "RagEngine（rag_core）", font=font(sc(19), True), fill=hexc("#b45309"))
    bx(1190, 490, 230, 80, "bge-m3 编码", ["1024 维 + QUERY_PREFIX"], ORANGE)
    bx(1440, 490, 270, 80, "混合检索", ["Milvus 向量 + BM25"], ORANGE)
    bx(1730, 490, 180, 80, "RRF 融合", ["k=60 → top-50"], ORANGE)
    bx(1930, 490, 250, 80, "bge-reranker", ["top-50 → top-10"], GREEN)
    bx(1190, 600, 230, 80, "Generator", ["LLM API（Qwen/DeepSeek）"], ORANGE)
    bx(1440, 600, 270, 80, "引用校验 / 拒答", ["clause_id + 引用一致性"], ORANGE)
    bx(1730, 600, 250, 80, "图特征 + 图重排", ["gnn_cos / graph_prox"], RED, True)
    bx(2000, 600, 180, 80, "top-k 答案", ["k = 10"], ORANGE)
    ar((1120, 585), (1170, 585))
    ar((1420, 530), (1440, 530))
    ar((1710, 530), (1730, 530))
    ar((1910, 530), (1930, 530))
    ar((1910, 530), (1840, 600), "#dc2626", 2, True)  # RRF → 图特征（规划）

    # 存储层
    bx(70, 800, 360, 120, "MySQL 8.0 · rag_finance",
       ["user / session / qa_history", "favorite / knowledge_point", "业务库，不参与检索"], BLUE)
    bx(460, 800, 380, 120, "本地文件产物",
       ["产出/chunks 8,156 条", "产出/embeddings（32MB）", "kg/out：图 + serving"], BLUE)
    bx(870, 800, 360, 120, "Milvus 2.5.27",
       ["etcd + MinIO", "finance_clause 8,156×1024", "HNSW COSINE"], BLUE)
    bx(1260, 800, 260, 120, "Neo4j（可选）", ["16 个 CSV", "profile=graph"], GRAY, True)
    bx(1550, 800, 330, 120, "LLM API", ["Qwen / DeepSeek", "OpenAI 兼容"], ORANGE)
    bx(1910, 800, 380, 120, "模型缓存（model_cache）", ["bge-m3 / bge-reranker", "HuggingFace 权重"], GRAY)

    ar((250, 760), (250, 800))                       # ORM → MySQL
    ar((800, 760), (650, 800), dash=True)            # GraphService → 文件
    ar((1550, 760), (1050, 800))                     # 混合检索 → Milvus
    ar((1300, 760), (700, 800))                      # BM25 → chunks/embedding
    ar((1310, 760), (1720, 800))                     # Generator → LLM
    ar((2190, 760), (2100, 800), dash=True)          # bge → 模型缓存
    ar((1090, 760), (1390, 800), "#94a3b8", 2, True) # GraphService → Neo4j（可选）

    # 离线流水线
    d.rounded_rectangle([sc(60), sc(990), sc(2340), sc(1520)], radius=sc(16),
                        fill=hexc("#f8fafc"), outline=hexc("#e2e8f0"), width=sc(2))
    d.text((sc(80), sc(1008)), "离线流水线（两条，均已实跑）", font=font(sc(18), True), fill=hexc("#065f46"))

    # 语料线
    d.text((sc(80), sc(1050)), "① 语料流水线", font=font(sc(14), True), fill=hexc("#047857"))
    seq1 = [
        (80, "法规文件", ["PDF / DOCX", "159 份"]),
        (350, "解析 + 清洗", ["去页脚/页码", "统一标题"]),
        (620, "条款切分", ["8,156 条", "条款级 chunk"]),
        (890, "向量化", ["bge-m3", "1024 维"]),
        (1160, "入库", ["Milvus / MySQL", "ingest.py"]),
    ]
    for x, title, lines in seq1:
        bx(x, 1080, 240, 90, title, lines, GREEN, ts=14, ls=10)
    for (x1, *_), (x2, *_ ) in zip(seq1, seq1[1:]):
        ar((x1 + 240, 1125), (x2, 1125))

    # 图谱线
    d.text((sc(80), sc(1218)), "② 图谱流水线", font=font(sc(14), True), fill=hexc("#6d28d9"))
    seq2 = [
        (80, "chunks + 元数据", ["8,156 条", "159×19"]),
        (350, "规则抽取", ["引用/章节", "机关/标签"]),
        (620, "图构建", ["9,661 节点", "33,960 条边"]),
        (890, "HGT 训练", ["链接预测", "val MRR 0.955"]),
        (1160, "导出", ["serving JSON/npz", "Neo4j CSV"]),
    ]
    for x, title, lines in seq2:
        bx(x, 1250, 240, 90, title, lines, PURPLE, ts=14, ls=10)
    for (x1, *_), (x2, *_ ) in zip(seq2, seq2[1:]):
        ar((x1 + 240, 1295), (x2, 1295))

    # 流水线 → 存储（虚线）
    ar((1280, 1080), (1050, 920), "#059669", 2, True)   # 语料 → Milvus
    ar((1280, 1250), (650, 920), "#7c3aed", 2, True)    # 图谱 → serving/文件
    d.text((sc(1300), sc(1150)), "离线产物写入存储；线上只读", font=font(sc(12)), fill=hexc("#475569"))

    # 脚注
    d.text((sc(60), sc(1542)),
           "部署：docker compose 8 个服务（7 默认 + neo4j profile）；已验证：数据/图/服务层自检；未验证：docker build、npm build、pytest、真实 Milvus 检索",
           font=font(sc(12)), fill=hexc("#b91c1c"))

    os.makedirs(PREVIEW, exist_ok=True)
    path = os.path.join(PREVIEW, "architecture-project.png")
    img.resize((W, H), Image.LANCZOS).save(path)
    print("wrote", os.path.relpath(path, ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
