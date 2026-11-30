"""层级 + 社区版预览图：上层抽象（机关/标签），下层细节（条文）。

解决两个问题：
1. 159 部法规的引用图用力导向会挤成一团 → 用 **Louvain 社区发现** 分块布局
   （Leiden 的经典近似；NetworkX 自带，不引入 igraph/leidenalg）。
2. 六类节点混在一张平面图里看不出层级 → 四层金字塔：
   机关/标签 → 法规 → 章节(每法规抽2) → 条文(每法规抽2)。

用法：python kg/preview_hierarchy.py
输出：kg/out/preview/hierarchy.png
"""
from __future__ import annotations

import collections
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

try:
    import networkx as nx
except ImportError:  # 兜底：没有 networkx 就按领域分组，不阻断出图
    nx = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "kg", "out")
PREVIEW = os.path.join(OUT, "preview")
FONT = r"C:\Windows\Fonts\msyh.ttc"
FONT_B = r"C:\Windows\Fonts\msyhbd.ttc"

COLORS = {"Clause": "#2563eb", "Chapter": "#7c3aed", "Doc": "#0ea5e9",
          "Agency": "#f59e0b", "TopicTag": "#16a34a", "ExternalLaw": "#94a3b8"}
EDGE_COLORS = {"CITES": "#ef4444", "CITES_DOC": "#0d9488", "IN_DOC": "#7dd3fc",
               "IN_CHAPTER": "#c4b5fd", "ISSUED_BY": "#f59e0b", "HAS_TAG": "#22c55e",
               "NEXT": "#93c5fd"}
LABELS = {"Clause": "条文", "Chapter": "章节", "Doc": "法规",
          "Agency": "机关", "TopicTag": "标签"}


def font(size: int, bold: bool = False):
    return ImageFont.truetype(FONT_B if bold else FONT, size)


def hexc(c: str):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def load():
    nodes = {n["id"]: n for n in
             (json.loads(l) for l in open(os.path.join(OUT, "nodes.jsonl"), encoding="utf-8"))}
    edges = [json.loads(l) for l in open(os.path.join(OUT, "edges.jsonl"), encoding="utf-8")]
    return nodes, edges


def doc_communities(docs: list[str], edges: list[dict]) -> dict[str, int]:
    """对 CITES_DOC 图跑 Louvain；没有 networkx 时退回按领域分组。"""
    if nx is not None:
        g = nx.Graph()
        g.add_nodes_from(docs)
        for e in edges:
            if e["type"] == "CITES_DOC" and e["src"] in g and e["dst"] in g:
                g.add_edge(e["src"], e["dst"])
        comms = list(nx.community.louvain_communities(g, seed=42))
        comms.sort(key=len, reverse=True)
        return {n: i for i, comm in enumerate(comms) for n in comm}
    return {d: 0 for d in docs}


def main() -> int:
    W, H, S = 1800, 1400, 2
    img = Image.new("RGB", (W * S, H * S), "#ffffff")
    draw = ImageDraw.Draw(img)
    layer = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)

    nodes, edges = load()
    by_type = collections.defaultdict(list)
    for n in nodes.values():
        by_type[n["type"]].append(n)
    docs = by_type["Doc"]
    doc_ids = [d["id"] for d in docs]
    comm = doc_communities(doc_ids, edges)
    # 社区太多（当前 47 个）会把画布挤爆：只保留前 10 大，其余归为"其他"，并重新编号 1..10
    sizes = collections.Counter(comm.values())
    top = [c for c, _ in sizes.most_common(10)]
    remap = {c: i for i, c in enumerate(top)}
    other_id = len(top)
    comm = {d: remap.get(c, other_id) for d, c in comm.items()}
    comm_size = collections.Counter(comm.values())
    order = sorted(doc_ids, key=lambda d: (comm[d], comm_size[comm[d]] * -1, d))
    n_comm = max(comm.values(), default=0) + 1

    margin, usable = 200 * S, (W - 280) * S
    yA, yD, yC, yCl = 210 * S, 540 * S, 880 * S, 1200 * S

    # ---- 法规层：按社区分块，块内网格 ----
    pos: dict[str, tuple[float, float]] = {}
    by_comm = collections.defaultdict(list)
    for d in order:
        by_comm[comm[d]].append(d)
    cursor = margin
    comm_boxes = []
    gap = 14 * S
    budget = usable - gap * max(n_comm - 1, 0)
    for c in sorted(by_comm):
        members = by_comm[c]
        span = max(budget * len(members) / len(doc_ids), 70 * S)
        cols = min(6, max(1, int(math.ceil(math.sqrt(len(members))))))
        rows = int(math.ceil(len(members) / cols))
        for i, d in enumerate(members):
            r, col = divmod(i, cols)
            x = cursor + (col + 0.5) * span / cols
            y = yD + (r - (rows - 1) / 2) * 34 * S
            pos[d] = (x, y)
        comm_boxes.append((cursor, c, span, len(members)))
        cursor += span + gap

    # 章节/条文位置也依赖法规 x，先全部排完再把整体横向缩放到画布内
    # （小社区有最小宽度，累计会超出右边界；这里统一缩放，避免"其他"被裁掉）

    # ---- 机关/标签层：按所连法规的平均 x 排，减少交叉 ----
    def barycenter(node_id: str) -> float:
        xs = [pos[e["dst"]][0] for e in edges
              if e["src"] == node_id and e["dst"] in pos]
        xs += [pos[e["src"]][0] for e in edges
               if e["dst"] == node_id and e["src"] in pos]
        return float(np.mean(xs)) if xs else margin

    agencies = sorted(by_type["Agency"], key=lambda n: barycenter(n["id"]))
    tags = sorted(by_type["TopicTag"], key=lambda n: barycenter(n["id"]))
    for i, n in enumerate(agencies):
        pos[n["id"]] = (margin + (i + 0.5) * usable / max(len(agencies), 1), yA - 28 * S)
    for i, n in enumerate(tags):
        pos[n["id"]] = (margin + (i + 0.5) * usable / max(len(tags), 1), yA + 34 * S)

    # ---- 章节/条文层：每部法规抽 2 个，按父法规 x 排 ----
    chapter_by_doc = collections.defaultdict(list)
    for e in edges:
        if e["type"] == "IN_CHAPTER":
            doc = nodes[e["dst"]]["props"].get("doc_id")
            if doc:
                chapter_by_doc[doc].append(e["dst"])
    sampled_ch: list[str] = []
    for d in doc_ids:
        raw = d.split(":", 1)[1] if ":" in d else d
        chs = sorted(set(chapter_by_doc.get(raw, [])),
                     key=lambda ch: -nodes[ch]["props"].get("size", 0))[:2]
        sampled_ch += chs
    for i, ch in enumerate(sampled_ch):
        parent = nodes[ch]["props"].get("doc_id")
        px = pos.get("D:" + str(parent), (margin, yD))[0]
        pos[ch] = (px + ((i % 3) - 1) * 14 * S, yC + ((i // 3) % 2 - 0.5) * 24 * S)

    clause_by_doc = collections.defaultdict(list)
    for e in edges:
        if e["type"] == "IN_DOC" and e["src"].startswith("C:"):
            clause_by_doc[e["dst"]].append(e["src"])
    sampled_cl: list[str] = []
    for d in doc_ids:
        cls = sorted(clause_by_doc.get(d, []), key=lambda c: int(nodes[c]["props"].get("clause_index") or 0))
        pick = []
        if cls:
            pick.append(cls[0])
        if len(cls) > 2:
            pick.append(cls[len(cls) // 2])
        sampled_cl += pick
    for i, cl in enumerate(sampled_cl):
        parent = nodes[cl]["props"].get("doc_id")
        px = pos.get("D:" + str(parent), (margin, yD))[0]
        pos[cl] = (px + ((i % 4) - 1.5) * 8 * S, yCl + ((i // 4) % 2 - 0.5) * 16 * S)

    # ---- 横向缩放，保证所有社区都在画布内 ----
    all_x = [x for x, _ in pos.values()]
    bx0 = min([b[0] for b in comm_boxes] + all_x)
    bx1 = max([b[0] + b[2] for b in comm_boxes] + all_x)
    target0, target1 = margin, W * S - 160 * S
    if bx1 > bx0:
        k = (target1 - target0) / (bx1 - bx0)
        pos = {nid: (target0 + (x - bx0) * k, y) for nid, (x, y) in pos.items()}
        comm_boxes = [(target0 + (x - bx0) * k, c, span * k, size)
                      for x, c, span, size in comm_boxes]

    # ---- 社区背景与标签 ----
    for x0, c, span, size in comm_boxes:
        ld.rounded_rectangle([x0, yD - 95 * S, x0 + span - 8 * S, yD + 95 * S],
                             radius=16 * S, fill=(14, 165, 233, 16),
                             outline=(14, 165, 233, 70), width=S)
        title = "其他" if c == other_id else f"社区 {c + 1}"
        if span >= 110 * S or c == other_id:
            if c == other_id:
                ld.text((x0 + 12 * S, yD - 110 * S), f"{title} · {size} 部",
                        font=font(10 * S), fill="#0369a1", anchor="lm")
            else:
                ld.text((x0 + span / 2, yD - 110 * S), f"{title} · {size} 部",
                        font=font(10 * S), fill="#0369a1", anchor="mm")

    # ---- 层间 / 层内边（只画被采样到的点） ----
    drawn = 0
    for e in edges:
        if e["src"] not in pos or e["dst"] not in pos:
            continue
        if e["type"] not in EDGE_COLORS:
            continue
        p1, p2 = pos[e["src"]], pos[e["dst"]]
        if abs(p1[1] - p2[1]) < 30 * S and e["type"] in ("NEXT", "CITES"):
            continue  # 同层密集边跳过
        alpha = 40 if e["type"] in ("ISSUED_BY", "HAS_TAG") else 70
        ld.line([p1, p2], fill=hexc(EDGE_COLORS[e["type"]]) + (alpha,), width=S)
        drawn += 1
    img = Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")
    draw = ImageDraw.Draw(img)

    # ---- 节点 ----
    radii = {"Agency": 15, "TopicTag": 13, "Doc": 8, "Chapter": 5, "Clause": 4}
    for nid, (x, y) in pos.items():
        n = nodes[nid]
        r = radii.get(n["type"], 5) * S
        draw.ellipse([x - r, y - r, x + r, y + r], fill=hexc(COLORS[n["type"]]),
                     outline="#ffffff", width=S)

    # ---- 层级底纹，强化"抽象→细节"的层次 ----
    for top, bottom, color in ((yA - 80 * S, yA + 80 * S, (245, 158, 11, 12)),
                               (yC - 34 * S, yC + 34 * S, (124, 58, 237, 10)),
                               (yCl - 28 * S, yCl + 28 * S, (37, 99, 235, 10))):
        ImageDraw.Draw(img).rectangle([0, top, W * S, bottom], fill=None)
        band = Image.new("RGBA", (W * S, int(bottom - top)), color)
        img.paste(band, (0, int(top)), band)

    # ---- 标签 ----
    for i, n in enumerate(agencies):
        x, y = pos[n["id"]]
        label = n["label"][:6] + ("…" if len(n["label"]) > 6 else "")
        draw.text((x, y + (-24 if i % 2 == 0 else -36) * S), label,
                  font=font(8 * S), fill="#92400e", anchor="mm")
    for i, n in enumerate(tags):
        x, y = pos[n["id"]]
        label = n["label"][:6] + ("…" if len(n["label"]) > 6 else "")
        draw.text((x, y + (20 if i % 2 == 0 else 32) * S), label,
                  font=font(8 * S), fill="#166534", anchor="mm")
    top_docs = sorted(docs, key=lambda n: -sum(1 for e in edges if n["id"] in (e["src"], e["dst"])))[:6]
    for n in top_docs:
        x, y = pos[n["id"]]
        label = n["label"][:14]
        w = draw.textlength(label, font=font(9 * S))
        draw.rectangle([x - w / 2 - 3 * S, y + 11 * S, x + w / 2 + 3 * S, y + 23 * S],
                       fill="#ffffff")
        draw.text((x, y + 17 * S), label, font=font(9 * S), fill="#0c4a6e", anchor="mm")

    # ---- 层级标注（放左侧，避开标题） ----
    for y, text, sub in ((yA, "第 1 层 · 抽象", "机关 23 · 标签 22"),
                         (yD, "第 2 层 · 法规", f"159 部 · {n_comm} 个社区"),
                         (yC, "第 3 层 · 章节", f"抽样 {len(sampled_ch)} / 848"),
                         (yCl, "第 4 层 · 条文", f"抽样 {len(sampled_cl)} / 8,156")):
        draw.text((30 * S, y - 10 * S), text, font=font(14 * S, True), fill="#0f172a", anchor="lm")
        draw.text((30 * S, y + 12 * S), sub, font=font(9 * S), fill="#64748b", anchor="lm")

    draw.text((40 * S, 46 * S), "知识图谱层级视图（上抽象 / 下细节）",
              font=font(32 * S, True), fill="#0f172a")
    draw.text((40 * S, 92 * S),
              f"法规层按 Louvain 社区分块（前 10 大 + 其他）；章节/条文各抽样展示；共画 {len(pos)} 个节点、{drawn} 条边",
              font=font(14 * S), fill="#64748b")
    lx, ly = 40 * S, H * S - 38 * S
    for t in ("Agency", "TopicTag", "Doc", "Chapter", "Clause"):
        draw.ellipse([lx, ly - 6 * S, lx + 12 * S, ly + 6 * S], fill=hexc(COLORS[t]))
        draw.text((lx + 18 * S, ly), LABELS[t], font=font(12 * S), fill="#334155", anchor="lm")
        lx += 100 * S

    os.makedirs(PREVIEW, exist_ok=True)
    path = os.path.join(PREVIEW, "hierarchy.png")
    img.resize((W, H), Image.LANCZOS).save(path)
    print("wrote", os.path.relpath(path, ROOT), "| nodes", len(pos), "| edges", drawn)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
