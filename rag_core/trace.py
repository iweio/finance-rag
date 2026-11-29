"""trace：全链路耗时 / token / 成本追踪。

用法：
    trace = Trace(query)
    with trace.stage("retrieval"):
        ...
    trace.add_tokens(prompt_tokens=1200, completion_tokens=300,
                     price_in_per_m=0.5, price_out_per_m=1.5)
    payload = trace.finish()   # dict，可直接写 qa_history / JSONL
"""
from __future__ import annotations

import json
import os
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field


@dataclass
class StageRecord:
    name: str
    ms: float
    meta: dict = field(default_factory=dict)


class Trace:
    def __init__(self, query: str, trace_id: str | None = None, metadata: dict | None = None):
        self.query = query
        self.trace_id = trace_id or uuid.uuid4().hex[:16]
        self.metadata = metadata or {}
        self.started = time.perf_counter()
        self.stages: list[StageRecord] = []
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.cost = 0.0
        self._finished_at: float | None = None

    @contextmanager
    def stage(self, name: str, **meta):
        t0 = time.perf_counter()
        try:
            yield
        finally:
            self.stages.append(StageRecord(name, round((time.perf_counter() - t0) * 1000, 2), meta))

    def add_tokens(self, prompt_tokens: int, completion_tokens: int,
                   price_in_per_m: float = 0.0, price_out_per_m: float = 0.0) -> float:
        self.prompt_tokens += int(prompt_tokens)
        self.completion_tokens += int(completion_tokens)
        self.cost += (self.prompt_tokens / 1_000_000) * price_in_per_m \
            + (self.completion_tokens / 1_000_000) * price_out_per_m
        return self.cost

    def finish(self) -> dict:
        self._finished_at = time.perf_counter()
        return self.to_dict()

    def to_dict(self) -> dict:
        total_ms = round(((self._finished_at or time.perf_counter()) - self.started) * 1000, 2)
        return {
            "trace_id": self.trace_id,
            "query": self.query,
            "total_ms": total_ms,
            "stages": [{"name": s.name, "ms": s.ms, **({"meta": s.meta} if s.meta else {})}
                       for s in self.stages],
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "cost": round(self.cost, 8),
            "metadata": self.metadata,
        }

    def save_jsonl(self, path: str) -> None:
        payload = self.to_dict()
        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(payload, ensure_ascii=False) + "\n")
