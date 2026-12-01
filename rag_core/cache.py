"""语义缓存：把「问题 → 答案」缓存起来，命中即跳过检索与生成。

两档命中（都要求筛选条件完全一致，不同筛选视角不串味）：
1. 精确命中：规范化后的问题逐字相同；
2. 语义命中：问题向量余弦相似度 ≥ CACHE_SIM_THRESHOLD（默认 0.92）。

存储是**进程内**的 LRU + TTL（OrderedDict）。单实例部署足够；多副本各存一份、
不做跨实例共享——那要 Redis，超出本项目依赖范围。

开关与参数全部走环境变量，默认值见下（与 .env.example / docker-compose 同名同值）：
    CACHE_ENABLED=1 CACHE_SEMANTIC=1 CACHE_TTL=3600 CACHE_MAX_SIZE=512 CACHE_SIM_THRESHOLD=0.92
"""
from __future__ import annotations

import os
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field

import numpy as np

TRUTHY = ("1", "true", "yes", "on")

# 规范化时剔除的标点（中英文常见标点）；只影响精确命中的键，不影响语义向量。
_PUNCT = re.compile(r"[\s，。！？、,.!?;；:：\"'“”‘’()（）\[\]【】《》<>—\-_/\\]+")


def _flag(name: str, default: str) -> bool:
    return os.environ.get(name, default).strip().lower() in TRUTHY


def normalize_question(question: str) -> str:
    """去空白、去标点、转小写——让“资本充足率是多少？”与“资本充足率是多少”精确命中。"""
    return _PUNCT.sub("", (question or "").strip().lower())


@dataclass
class CacheEntry:
    question: str
    filters_key: str
    vec: np.ndarray | None
    answer: str
    sources: list[dict] = field(default_factory=list)
    score: float = 0.0
    created: float = 0.0
    hits: int = 0


class SemanticCache:
    def __init__(self) -> None:
        self.enabled = _flag("CACHE_ENABLED", "1")
        self.semantic = _flag("CACHE_SEMANTIC", "1")
        self.ttl = float(os.environ.get("CACHE_TTL", "3600"))
        self.max_size = max(0, int(os.environ.get("CACHE_MAX_SIZE", "512")))
        self.sim_threshold = float(os.environ.get("CACHE_SIM_THRESHOLD", "0.92"))
        self._entries: "OrderedDict[str, CacheEntry]" = OrderedDict()
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    # ---- 内部 ----
    @staticmethod
    def _filters_key(filters) -> str:
        if filters is None:
            return ""
        return f"{filters.domain or ''}|{filters.status or ''}|{filters.org or ''}"

    @staticmethod
    def _key(question: str, filters_key: str) -> str:
        return f"{filters_key}\x00{normalize_question(question)}"

    def _alive(self, entry: CacheEntry, now: float) -> bool:
        return (now - entry.created) <= self.ttl

    def _purge(self, now: float) -> None:
        dead = [k for k, e in self._entries.items() if not self._alive(e, now)]
        for k in dead:
            self._entries.pop(k, None)

    @staticmethod
    def _cosine(a: np.ndarray, b: np.ndarray) -> float:
        va = np.asarray(a, dtype=np.float32).reshape(-1)
        vb = np.asarray(b, dtype=np.float32).reshape(-1)
        if va.shape != vb.shape:
            return 0.0
        denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
        return float(np.dot(va, vb) / denom) if denom else 0.0

    # ---- 对外 ----
    def get(self, question: str, filters=None, query_vec=None) -> CacheEntry | None:
        if not self.enabled or self.max_size == 0:
            return None
        fk = self._filters_key(filters)
        key = self._key(question, fk)
        now = time.time()
        with self._lock:
            self._purge(now)
            entry = self._entries.get(key)
            if entry is not None and self._alive(entry, now):
                self._entries.move_to_end(key)
                entry.hits += 1
                self.hits += 1
                return entry

            if self.semantic and query_vec is not None:
                best: CacheEntry | None = None
                best_sim = 0.0
                for cand in self._entries.values():
                    if cand.filters_key != fk or cand.vec is None or not self._alive(cand, now):
                        continue
                    sim = self._cosine(query_vec, cand.vec)
                    if sim > best_sim:
                        best_sim, best = sim, cand
                if best is not None and best_sim >= self.sim_threshold:
                    best.hits += 1
                    self.hits += 1
                    self._entries.move_to_end(self._key(best.question, fk))
                    return best

            self.misses += 1
            return None

    def put(self, question: str, filters, query_vec, answer: str,
            sources: list[dict], score: float) -> None:
        if not self.enabled or self.max_size == 0 or not answer:
            return
        fk = self._filters_key(filters)
        key = self._key(question, fk)
        vec = None if query_vec is None else np.asarray(query_vec, dtype=np.float32).reshape(-1).copy()
        now = time.time()
        with self._lock:
            self._purge(now)
            self._entries[key] = CacheEntry(
                question=question, filters_key=fk, vec=vec, answer=answer,
                sources=sources, score=score, created=now,
            )
            self._entries.move_to_end(key)
            while len(self._entries) > self.max_size:
                self._entries.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self.hits = 0
            self.misses = 0

    def stats(self) -> dict:
        with self._lock:
            self._purge(time.time())
            total = self.hits + self.misses
            return {
                "enabled": self.enabled,
                "semantic": self.semantic,
                "ttl": int(self.ttl),
                "max_size": self.max_size,
                "sim_threshold": self.sim_threshold,
                "size": len(self._entries),
                "hits": self.hits,
                "misses": self.misses,
                "hit_rate": round(self.hits / total, 4) if total else 0.0,
            }
