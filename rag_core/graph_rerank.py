"""GraphRAG rerank：用 HGT 向量 + 图邻近度给现有候选重排。

只读 `kg/out/serving/`，不依赖 torch/PyG/Milvus：

    embeddings.npz   Clause: (8352, 256)，HGT 输出
    node_ids.json    Clause 行序（export_serving.py 生成）
    adjacency.json   {node_id: [{type, dst}]}，双向展开
    manifest.json    计数/维度

打分（保守融合，默认 alpha=0.05）：
    query_vec = 前 seed_k 个候选 HGT 向量的加权平均
    gnn_cos   = cos(query_vec, clause_vec)，截到 [0,1]
    graph_prox= max(1/(1+hop))，seed 自身 1、1 跳 0.5、2 跳 0.33
    graph_score = 0.7*gnn_cos + 0.3*graph_prox
    final = base_rerank_score + alpha*graph_score

**默认开启**（ENABLE_GRAPH_RERANK=1）：8,669 的 50 题实测
alpha=0.02~0.10 时 top-1 80.9%、MRR 0.894（baseline 78.7% / 0.883）；
alpha=0.15 反而回落到 78.7% / 0.879。当前默认 alpha=0.05。
图扩展候选（ENABLE_GRAPH_EXPAND=1）实测无额外收益，默认关闭。
服务端缺文件时自动降级为原顺序。
"""
from __future__ import annotations

import json
import logging
import os
import threading

import numpy as np

logger = logging.getLogger(__name__)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DIR = os.path.join(ROOT, "kg", "out", "serving")
_LOCK = threading.Lock()
_RANKER: "GraphRanker | None" = None
_TRIED = False


def _enabled() -> bool:
    # 50题实测 alpha=0.05 有增益（top1 80.9 / MRR 0.894），默认开启
    return os.environ.get("ENABLE_GRAPH_RERANK", "1").lower() not in ("0", "false", "no", "off")


def _strip(node_id: str) -> str:
    return node_id[2:] if node_id.startswith("C:") else node_id


class GraphRanker:
    def __init__(self, serving_dir: str | None = None):
        self.dir = serving_dir or os.environ.get("KG_SERVING_DIR") or DEFAULT_DIR
        self.ids: list[str] = []
        self.pos: dict[str, int] = {}
        self.vec: np.ndarray | None = None
        self.adj: dict[str, list[str]] = {}
        self.alpha = float(os.environ.get("GRAPH_RERANK_ALPHA", "0.05"))
        self.seed_k = int(os.environ.get("GRAPH_RERANK_SEEDS", "5"))
        self._load()

    def _load(self) -> None:
        manifest = json.load(open(os.path.join(self.dir, "manifest.json"), encoding="utf-8"))
        if not manifest.get("has_embeddings"):
            raise RuntimeError("serving 没有 HGT embeddings")
        node_ids_path = os.path.join(self.dir, "node_ids.json")
        if os.path.isfile(node_ids_path):
            ids = json.load(open(node_ids_path, encoding="utf-8"))["Clause"]
        else:
            # 兼容旧 serving：nodes.json 按 id 排序，features 的 Clause 也按 id 排序
            nodes = json.load(open(os.path.join(self.dir, "nodes.json"), encoding="utf-8"))
            ids = sorted(n["id"] for n in nodes if n.get("type") == "Clause")
        with np.load(os.path.join(self.dir, "embeddings.npz")) as z:
            vec = z["Clause"].astype(np.float32)
        if len(ids) != vec.shape[0]:
            raise RuntimeError(f"Clause 行数不一致：ids={len(ids)} vec={vec.shape[0]}")
        norm = np.linalg.norm(vec, axis=1, keepdims=True)
        norm[norm == 0] = 1.0
        self.ids = ids
        self.pos = {_strip(cid): i for i, cid in enumerate(ids)}
        self.vec = vec / norm
        raw = json.load(open(os.path.join(self.dir, "adjacency.json"), encoding="utf-8"))
        for src, nbrs in raw.items():
            if not src.startswith("C:"):
                continue
            s = _strip(src)
            out = []
            for e in nbrs:
                dst = e.get("dst", "")
                if dst.startswith("C:"):
                    out.append(_strip(dst))
            if out:
                self.adj[s] = out
        logger.info("GraphRAG 就绪：Clause=%d dim=%d alpha=%.2f", len(ids), vec.shape[1], self.alpha)

    def _distances(self, seeds: list[str], max_hops: int = 2) -> dict[str, int]:
        dist = {s: 0 for s in seeds}
        frontier = list(seeds)
        for hop in range(1, max_hops + 1):
            nxt: list[str] = []
            for s in frontier:
                for t in self.adj.get(s, ()):
                    if t not in dist:
                        dist[t] = hop
                        nxt.append(t)
            frontier = nxt
            if not frontier:
                break
        return dist

    def expand(self, hits: list[dict], max_extra: int = 10, seed_k: int = 5) -> list[str]:
        """从 top seed 的 Clause 邻居里取未在 hits 中的候选（只返回 id）。"""
        seeds = []
        seen = {h.get("clause_id") for h in hits}
        for h in sorted(hits, key=lambda x: -float(x.get("score") or 0.0)):
            cid = h.get("clause_id")
            if cid in self.pos:
                seeds.append(cid)
                if len(seeds) >= seed_k:
                    break
        out: list[str] = []
        for s in seeds:
            for n in self.adj.get(s, ()):
                if n not in seen and n in self.pos:
                    seen.add(n)
                    out.append(n)
                    if len(out) >= max_extra:
                        return out
        return out

    def rerank(self, hits: list[dict], top_n: int, alpha: float | None = None) -> list[dict]:
        if not hits or top_n <= 0 or self.vec is None:
            return hits[:top_n]
        a = self.alpha if alpha is None else alpha
        base = sorted(hits, key=lambda h: -float(h.get("score") or 0.0))
        seed_hits = []
        for h in base:
            if h.get("clause_id") in self.pos:
                seed_hits.append(h)
                if len(seed_hits) >= self.seed_k:
                    break
        if not seed_hits:
            return base[:top_n]
        seeds = [h["clause_id"] for h in seed_hits]

        w = np.array([max(float(h.get("score") or 0.0), 0.0) for h in seed_hits],
                     dtype=np.float32)
        if w.sum() <= 0:
            w = np.ones(len(seeds), dtype=np.float32)
        rows = [self.pos[s] for s in seeds]
        q = (self.vec[rows] * (w / w.sum())[:, None]).sum(axis=0)
        qn = np.linalg.norm(q)
        q = q / qn if qn else q
        dist = self._distances(seeds)

        out = []
        for h in base:
            cid = h.get("clause_id", "")
            i = self.pos.get(cid)
            cos = float(np.dot(self.vec[i], q)) if i is not None else 0.0
            cos01 = max(0.0, min(1.0, cos))
            d = dist.get(cid)
            prox = 1.0 / (1.0 + d) if d is not None else 0.0
            g = 0.7 * cos01 + 0.3 * prox
            h["graph"] = {"cos": round(cos01, 4), "prox": round(prox, 4),
                          "score": round(g, 4)}
            h["score"] = float(h.get("score") or 0.0) + a * g
            out.append(h)
        out.sort(key=lambda x: -float(x.get("score") or 0.0))
        return out[:top_n]


def get_ranker() -> GraphRanker | None:
    """惰性单例；缺产物/未训练时返回 None，不影响主检索。"""
    global _RANKER, _TRIED
    if not _enabled():
        return None
    if _RANKER is not None:
        return _RANKER
    if _TRIED:
        return None
    with _LOCK:
        if _RANKER is not None:
            return _RANKER
        if _TRIED:
            return None
        _TRIED = True
        try:
            _RANKER = GraphRanker()
        except Exception as exc:  # noqa: BLE001
            logger.warning("GraphRAG 降级（未启用）：%s", exc)
            return None
    return _RANKER
