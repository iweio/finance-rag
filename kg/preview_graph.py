"""用 Pillow 直接画知识图谱预览图（不依赖浏览器/前端）。

为什么不用截图：导出机器的 Edge 无头模式被沙箱拒绝（mojo 通道 0x5），
而 Pillow 只依赖 Python，生成过程可复现、可进包里。

产出（kg/out/preview/）：
    overview.png      法规-机关-标签三层视图（204 节点 / 641 边）
    clause-2hop.png   以 NFRA-016-A26 为中心的 2 跳子图
    schema.png        六类节点 + 十类边的 schema 示意图

用法：
    python kg/preview_graph.py
    python kg/preview_graph.py --center PBC-001-A53 --hops 2
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.graph_service import GraphData  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "kg", "out")
PREVIEW = os.path.join(OUT, "preview")
FONT_PATH = r"C:\Windows\Fonts\msyh.ttc"
FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"

COLORS = {
    "Clause": "#2563eb", "Chapter": "#7c3aed", "Doc": "#0ea5e9",
    "Agency": "#f59e0b", "TopicTag": "#16a34a", "ExternalLaw": "#94a3b8",
}
EDGE_COLORS = {
    "NEXT": "#93c5fd", "IN_CHAPTER": "#c4b5fd", "IN_DOC": "#7dd3fc",
    "CITES": "#ef4444", "MENTIONS_DOC": "#14b8a6", "MENTIONS_EXT": "#cbd5e1",
    "CITES_DOC": "#0d9488", "ISSUED_BY": "#f59e0b", "HAS_TAG": "#22c55e",
}
LABELS = {
    "Clause": "条文", "Chapter": "章节", "Doc": "法规",
    "Agency": "机关", "TopicTag": "标签", "ExternalLaw": "库外法规",
}


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT_BOLD if bold and os.path.isfile(FONT_BOLD) else FONT_PATH
    return ImageFont.truetype(path, size)


def _hex(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _arrow(draw, p1, p2, color, width=1):
    draw.line([p1, p2], fill=color, width=width)


def _force_layout(n: int, edges: list[tuple[int, int]], seed: int = 42,
                  iters: int = 260, k: float = 1.0) -> np.ndarray:
    """简易 Fruchterman-Reingold；204 节点以内够用，不需要 networkx。"""
    rng = np.random.default_rng(seed)
    pos = rng.normal(size=(n, 2))
    pos /= np.linalg.norm(pos, axis=1, keepdims=True)
    for it in range(iters):
        disp = np.zeros_like(pos)
        delta = pos[:, None, :] - pos[None, :, :]
        dist = np.linalg.norm(delta, axis=2) + 1e-6
        np.fill_diagonal(dist, np.inf)
        rep = (k * k) / dist
        disp += (delta / dist[..., None] * rep[..., None]).sum(axis=1)
        for a, b in edges:
            d = pos[a] - pos[b]
            length = np.linalg.norm(d) + 1e-6
            force = (length * length) / k
            unit = d / length
            disp[a] -= unit * force
            disp[b] += unit * force
        temp = 0.12 * (1 - it / iters) + 0.004
        length = np.linalg.norm(disp, axis=1, keepdims=True) + 1e-6
        pos += disp / length * np.minimum(length, temp)
    return pos


def _scale(pos: np.ndarray, w: int, h: int, margin: int) -> np.ndarray:
    lo, hi = pos.min(axis=0), pos.max(axis=0)
    span = np.where(hi - lo == 0, 1, hi - lo)
    out = (pos - lo) / span
    out[:, 0] = margin + out[:, 0] * (w - 2 * margin)
    out[:, 1] = margin + out[:, 1] * (h - 2 * margin)
    return out


def _layer_doc(data: GraphData, path: str, W: int = 1600, H: int = 1100) -> Image.Image:
    """第 1 页：法规层。节点=159 部法规，边=法规互相引用（CITES_DOC）。"""
    S = 2
    ids = sorted(nid for nid, n in data.nodes.items() if n["type"] == "Doc")
    idx = {nid: i for i, nid in enumerate(ids)}
    edges = []
    for nid in ids:
        for e in data.adj.get(nid, []):
            if e["type"] == "CITES_DOC" and e["dst"] in idx and nid < e["dst"]:
                edges.append((idx[nid], idx[e["dst"]]))
    pos = _scale(_force_layout(len(ids), edges), W * S, H * S, 90 * S)
    img = Image.new("RGB", (W * S, H * S), "#ffffff")
    draw = ImageDraw.Draw(img)
    for a, b in edges:
        _arrow(draw, tuple(pos[a]), tuple(pos[b]), _hex(EDGE_COLORS["CITES_DOC"]), S)
    dom_color = {"银行": "#2563eb", "证券": "#0ea5e9", "保险": "#7c3aed",
                 "外汇": "#f59e0b", "综合": "#16a34a"}
    deg = {i: 0 for i in range(len(ids))}
    for a, b in edges:
        deg[a] += 1
        deg[b] += 1
    for i, nid in enumerate(ids):
        d = data.nodes[nid]["props"].get("domain", "综合")
        r = (8 + min(deg[i], 12)) * S
        x, y = pos[i]
        draw.ellipse([x - r, y - r, x + r, y + r], fill=_hex(dom_color.get(d, "#94a3b8")),
                     outline="#ffffff", width=S)
    for i in sorted(range(len(ids)), key=lambda i: -deg[i])[:10]:
        draw.text((pos[i][0], pos[i][1] - (8 + min(deg[i], 12)) * S - 12 * S),
                  data.nodes[ids[i]]["label"][:16], font=font(10 * S), fill="#334155", anchor="mm")
    draw.text((40 * S, 34 * S), "法规层（159 部）", font=font(30 * S, True), fill="#0f172a")
    draw.text((40 * S, 80 * S), f"边 = 法规之间的引用（CITES_DOC，{len(edges)} 条）；节点大小 = 被引/引用次数",
              font=font(15 * S), fill="#64748b")
    lx, ly = 40 * S, H * S - 44 * S
    for d, color in dom_color.items():
        draw.ellipse([lx, ly - 7 * S, lx + 14 * S, ly + 7 * S], fill=_hex(color))
        draw.text((lx + 22 * S, ly), d, font=font(13 * S), fill="#334155", anchor="lm")
        lx += 110 * S
    out = img.resize((W, H), Image.LANCZOS)
    out.save(path)
    print("  wrote", os.path.relpath(path, ROOT))
    return out


def _co_edges(data: GraphData, source_type: str, edge_type: str):
    """把 Doc 的邻居聚成同层共现边：两个机关/标签共同出现在一部法规里。"""
    docs = [nid for nid, n in data.nodes.items() if n["type"] == "Doc"]
    members = {}
    for d in docs:
        peers = [e["dst"] for e in data.adj.get(d, []) if e["type"] == edge_type]
        members[d] = peers
    weight = {}
    for peers in members.values():
        for i, a in enumerate(peers):
            for b in peers[i + 1:]:
                if a == b:
                    continue
                key = tuple(sorted((a, b)))
                weight[key] = weight.get(key, 0) + 1
    return members, weight


def _layer_star(data: GraphData, node_type: str, edge_type: str, path: str,
                title: str, subtitle: str, W: int = 1500, H: int = 1050):
    S = 2
    ids = sorted(nid for nid, n in data.nodes.items() if n["type"] == node_type)
    idx = {nid: i for i, nid in enumerate(ids)}
    members, weight = _co_edges(data, "Doc", edge_type)
    count = {nid: sum(1 for peers in members.values() if nid in peers) for nid in ids}
    # 环形布局：按关联法规数从大到小排，高关联的在 12 点方向顺时针展开
    ids.sort(key=lambda nid: (-count[nid], data.nodes[nid]["label"]))
    idx = {nid: i for i, nid in enumerate(ids)}
    edges = [(idx[a], idx[b], w) for (a, b), w in weight.items() if a in idx and b in idx]

    img = Image.new("RGB", (W * S, H * S), "#ffffff")
    draw = ImageDraw.Draw(img)
    cx, cy = W * S / 2, (H * S) / 2 + 18 * S
    R = 360 * S
    pos = {}
    for i, nid in enumerate(ids):
        angle = -math.pi / 2 + 2 * math.pi * i / max(len(ids), 1)
        pos[i] = (cx + R * math.cos(angle), cy + R * math.sin(angle))

    for a, b, w in edges:
        width = (1 + min(w, 4)) * S
        draw.line([pos[a], pos[b]], fill=_hex("#cbd5e1"), width=width)

    for i, nid in enumerate(ids):
        r = (12 + min(count[nid], 26) * 1.1) * S
        x, y = pos[i]
        draw.ellipse([x - r, y - r, x + r, y + r], fill=_hex(COLORS[node_type]),
                     outline="#ffffff", width=2 * S)
        draw.text((x, y), str(count[nid]), font=font(12 * S, True), fill="#ffffff", anchor="mm")
        angle = -math.pi / 2 + 2 * math.pi * i / max(len(ids), 1)
        lx = cx + (R + r + 22 * S) * math.cos(angle)
        ly = cy + (R + r + 22 * S) * math.sin(angle)
        label = data.nodes[nid]["label"]
        label = label[:12] + ("…" if len(label) > 12 else "")
        anchor = "lm" if math.cos(angle) >= 0 else "rm"
        draw.text((lx, ly), label, font=font(11 * S), fill="#334155", anchor=anchor)

    draw.text((40 * S, 34 * S), title, font=font(30 * S, True), fill="#0f172a")
    draw.text((40 * S, 80 * S), subtitle, font=font(15 * S), fill="#64748b")
    draw.text((40 * S, H * S - 42 * S),
              f"{len(ids)} 个{LABELS[node_type]} · {len(edges)} 条共现边 · 节点数字 = 关联法规数",
              font=font(13 * S), fill="#64748b", anchor="lm")
    out = img.resize((W, H), Image.LANCZOS)
    out.save(path)
    print("  wrote", os.path.relpath(path, ROOT))
    return out


def draw_layers(data: GraphData) -> list[Image.Image]:
    """三页：法规 / 机关 / 标签，各自独立成图，再合成一份 3 页 PDF。"""
    pages = []
    pages.append(_layer_doc(data, os.path.join(PREVIEW, "layer-1-doc.png")))
    pages.append(_layer_star(
        data, "Agency", "ISSUED_BY", os.path.join(PREVIEW, "layer-2-agency.png"),
        "机关层（23 个）", "边 = 联合发文（两个机关共同出现在同一部法规里）；节点数字 = 关联法规数"))
    pages.append(_layer_star(
        data, "TopicTag", "HAS_TAG", os.path.join(PREVIEW, "layer-3-tag.png"),
        "标签层（22 个）", "边 = 标签共现（两个标签出现在同一部法规里）；节点数字 = 关联法规数"))
    pdf = os.path.join(PREVIEW, "layers.pdf")
    pages[0].save(pdf, save_all=True, append_images=pages[1:], resolution=120)
    print("  wrote", os.path.relpath(pdf, ROOT), "(3 页)")
    return pages


def draw_clause_subgraph(data: GraphData, center: str, hops: int, path: str,
                         W: int = 1500, H: int = 1000,
                         edge_types: list[str] | None = None,
                         title: str | None = None) -> None:
    S = 2
    # 预览默认不画 IN_DOC：一部法规有 200+ 条条文，2 跳会把整份法规的条文全拉进来，
    # 变成"一个法规节点射 200 条线"的扇面，看不清结构。结构边/引用边足够说明问题。
    sub = data.subgraph(center, hops=hops, limit=90, edge_types=edge_types or [
        "NEXT", "IN_CHAPTER", "CITES", "MENTIONS_DOC", "MENTIONS_EXT"])
    nodes = sub["nodes"]
    by_id = {n["id"]: n for n in nodes}
    img = Image.new("RGB", (W * S, H * S), "#ffffff")
    draw = ImageDraw.Draw(img)

    cx, cy = W * S / 2, H * S / 2
    rings: dict[int, list[dict]] = {}
    for n in nodes:
        rings.setdefault(int(n["depth"]), []).append(n)
    pos = {}
    for depth, group in sorted(rings.items()):
        if depth == 0:
            pos[group[0]["id"]] = (cx, cy)
            continue
        radius = (150 + depth * 180) * S
        group.sort(key=lambda n: (n["type"], n["label"]))
        for i, n in enumerate(group):
            angle = -math.pi / 2 + 2 * math.pi * i / max(len(group), 1)
            pos[n["id"]] = (cx + radius * math.cos(angle), cy + radius * math.sin(angle))

    for e in sub["edges"]:
        if e["src"] not in pos or e["dst"] not in pos:
            continue
        color = _hex(EDGE_COLORS.get(e["type"], "#cbd5e1"))
        width = (2 if e["type"] == "CITES" else 1) * S
        draw.line([pos[e["src"]], pos[e["dst"]]], fill=color, width=width)

    label_types = {"Clause", "Chapter", "Doc", "Agency"}
    for n in nodes:
        x, y = pos[n["id"]]
        t = n["type"]
        r = (9 if t == "Clause" else 10 if t == "Chapter" else 12 if t == "Doc" else 11) * S
        outline = "#111827" if n["id"] == sub["focus"] else "#ffffff"
        draw.ellipse([x - r, y - r, x + r, y + r], fill=_hex(COLORS[t]), outline=outline,
                     width=(3 if n["id"] == sub["focus"] else 1) * S)
        if n["type"] in label_types:
            label = n["label"][:16] + ("…" if len(n["label"]) > 16 else "")
            draw.text((x, y + r + 13 * S), label, font=font(10 * S), fill="#334155", anchor="mm")

    draw.text((40 * S, 34 * S), title or f"条文 {hops} 跳子图 · {center}",
              font=font(28 * S, True), fill="#0f172a")
    draw.text((40 * S, 76 * S),
              f"{sub['node_count']} 节点 · {sub['edge_count']} 边"
              + ("（已截断）" if sub["truncated"] else ""),
              font=font(15 * S), fill="#64748b")
    lx, ly = 40 * S, H * S - 44 * S
    for t in ("Clause", "Chapter", "Doc"):
        draw.ellipse([lx, ly - 7 * S, lx + 14 * S, ly + 7 * S], fill=_hex(COLORS[t]))
        draw.text((lx + 22 * S, ly), LABELS[t], font=font(13 * S), fill="#334155", anchor="lm")
        lx += 120 * S
    img.resize((W, H), Image.LANCZOS).save(path)
    print("  wrote", os.path.relpath(path, ROOT))


def draw_schema(path: str, W: int = 1500, H: int = 1050) -> None:
    S = 2
    img = Image.new("RGB", (W * S, H * S), "#ffffff")
    draw = ImageDraw.Draw(img)

    # 六个盒子：条文/章节/法规竖排，机关/标签在右，库外法规在左
    boxes = {
        "Clause": (0.50, 0.18),
        "Chapter": (0.50, 0.42),
        "Doc": (0.50, 0.68),
        "Agency": (0.82, 0.58),
        "TopicTag": (0.82, 0.84),
        "ExternalLaw": (0.16, 0.58),
    }
    bw, bh = 180 * S, 62 * S

    def center(name):
        x, y = boxes[name]
        return x * W * S, y * H * S

    def box(name):
        cx, cy = center(name)
        draw.rounded_rectangle(
            [cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2],
            radius=14 * S, fill=_hex(COLORS[name]), outline="#ffffff", width=3 * S,
        )
        draw.text((cx, cy), LABELS[name], font=font(19 * S, True), fill="#ffffff", anchor="mm")

    def label(text, x, y, color="#475569"):
        f = font(12 * S)
        w = draw.textlength(text, font=f)
        draw.rounded_rectangle([x - w / 2 - 6 * S, y - 11 * S, x + w / 2 + 6 * S, y + 11 * S],
                               radius=6 * S, fill="#ffffff")
        draw.text((x, y), text, font=f, fill=color, anchor="mm")

    def line(points, color, width=2):
        draw.line(points, fill=_hex(color), width=width * S, joint="curve")

    def edge(a, b, text, color, offset=(0, 0)):
        ax, ay = center(a)
        bx, by = center(b)
        mx = (ax + bx) / 2 + offset[0] * S
        my = (ay + by) / 2 + offset[1] * S
        line([(ax, ay), (mx, my), (bx, by)], color)
        label(text, mx, my)

    # 层内自环：条文（NEXT/CITES）、法规（CITES_DOC）
    cx, cy = center("Clause")
    line([(cx - 70 * S, cy - bh / 2), (cx - 70 * S, cy - bh / 2 - 44 * S),
          (cx + 70 * S, cy - bh / 2 - 44 * S), (cx + 70 * S, cy - bh / 2)], "#93c5fd")
    label("NEXT / CITES", cx, cy - bh / 2 - 66 * S)

    dx, dy = center("Doc")
    line([(dx - 80 * S, dy - bh / 2), (dx - 80 * S, dy - bh / 2 - 40 * S),
          (dx + 80 * S, dy - bh / 2 - 40 * S), (dx + 80 * S, dy - bh / 2)], "#0d9488")
    label("CITES_DOC", dx, dy - bh / 2 - 62 * S)

    edge("Clause", "Chapter", "IN_CHAPTER", "#c4b5fd")
    edge("Chapter", "Doc", "IN_DOC", "#7dd3fc")
    edge("Doc", "Agency", "ISSUED_BY", "#f59e0b")
    edge("Doc", "TopicTag", "HAS_TAG", "#22c55e")
    edge("Clause", "ExternalLaw", "MENTIONS_EXT", "#cbd5e1", offset=(-30, -90))
    # MENTIONS_DOC 绕开 Chapter：从条文右侧走弧线到法规右侧
    cxx, cyy = center("Clause")
    dxx, dyy = center("Doc")
    line([(cxx + bw / 2, cyy), (cxx + 220 * S, cyy), (cxx + 220 * S, dyy), (dxx + bw / 2, dyy)],
         "#14b8a6")
    label("MENTIONS_DOC", cxx + 220 * S, (cyy + dyy) / 2)

    for name in boxes:
        box(name)

    draw.text((40 * S, 32 * S), "知识图谱 Schema（六类节点 / 十类边）",
              font=font(30 * S, True), fill="#0f172a")
    draw.text((40 * S, 78 * S),
              "层内边只在同层连接；层间边只有 IN_CHAPTER / IN_DOC / ISSUED_BY / HAS_TAG 四种",
              font=font(15 * S), fill="#64748b")
    img.resize((W, H), Image.LANCZOS).save(path)
    print("  wrote", os.path.relpath(path, ROOT))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--center", default="NFRA-016-A26")
    ap.add_argument("--hops", type=int, default=2)
    args = ap.parse_args()
    os.makedirs(PREVIEW, exist_ok=True)
    data = GraphData()
    data.load()
    print("drawing previews ->", os.path.relpath(PREVIEW, ROOT))
    draw_schema(os.path.join(PREVIEW, "schema.png"))
    draw_layers(data)
    draw_clause_subgraph(data, args.center, args.hops,
                         os.path.join(PREVIEW, "clause-2hop.png"))
    draw_clause_subgraph(
        data, "NPC-001-A46", 1, os.path.join(PREVIEW, "citation-hub.png"),
        edge_types=["CITES", "NEXT", "IN_CHAPTER", "MENTIONS_DOC", "MENTIONS_EXT"],
        title="引用中心 · NPC-001-A46（11 条对外引用）",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
