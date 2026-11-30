"""按**边**随机划分（链接预测协议），与 split.py 的按文档划分并存。

为什么需要两套：
- **检索重排**要按文档划分，避免测试文档的条文在训练图里出现（泄漏）；
- **链接预测**如果也按文档划分，验证/测试文档的所有节点在消息传递图里是孤立的，
  模型只能用特征打分，指标会低于随机（已实测），不能反映 GNN 能力。
  链接预测用按边随机划分：目标边被隐藏，但两端节点仍有其他边可传播。

输出（kg/out/split/）：
    edges_lp.npz   每个三元组：{key}_src / _dst / _split（0=train,1=val,2=test）
    split_lp.json  各三元组三部分边数

用法：python kg/split_lp.py
"""
from __future__ import annotations

import json
import os
import random
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kg import schema as S  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "kg", "out")
SPLIT_DIR = os.path.join(OUT, "split")
SEED = 42


def main() -> int:
    nodes = [json.loads(l) for l in open(os.path.join(OUT, "nodes.jsonl"), encoding="utf-8")]
    edges = [json.loads(l) for l in open(os.path.join(OUT, "edges.jsonl"), encoding="utf-8")]
    index = json.load(open(os.path.join(OUT, "features", "node_index.json"), encoding="utf-8"))
    pos = {t: {nid: i for i, nid in enumerate(ids)} for t, ids in index.items()}

    grouped: dict[str, set[tuple[int, int]]] = {}
    for e in edges:
        stype = S.split_id(e["src"])[0]
        dtype = S.split_id(e["dst"])[0]
        si = pos[stype].get(e["src"])
        di = pos[dtype].get(e["dst"])
        if si is None or di is None:
            continue
        key = f"{stype}|{e['type']}|{dtype}"
        grouped.setdefault(key, set()).add((si, di))

    arrays: dict[str, np.ndarray] = {}
    report: dict = {"protocol": "edge", "seed": SEED, "edge_types": {}}
    for key, pairs in sorted(grouped.items()):
        items = sorted(pairs)
        random.Random(f"{SEED}|{key}").shuffle(items)
        n = len(items)
        n_test = max(1, int(round(n * 0.1))) if n >= 10 else 0
        n_val = max(1, int(round(n * 0.1))) if n >= 10 else 0
        if n - n_test - n_val < 1:          # 极小边集：保训练
            n_val = n_test = 0
        src = np.asarray([p[0] for p in items], dtype=np.int64)
        dst = np.asarray([p[1] for p in items], dtype=np.int64)
        split = np.zeros(n, dtype=np.int8)
        split[:n_test] = 2
        split[n_test:n_test + n_val] = 1
        arrays[f"{key}_src"] = src
        arrays[f"{key}_dst"] = dst
        arrays[f"{key}_split"] = split
        report["edge_types"][key] = {
            "total": int(n),
            "by_split": {
                "0": int((split == 0).sum()),
                "1": int((split == 1).sum()),
                "2": int((split == 2).sum()),
            },
        }
        print(f"{key:36s} total={n:6d}  train/val/test = "
              f"{int((split == 0).sum())}/{int((split == 1).sum())}/{int((split == 2).sum())}")

    os.makedirs(SPLIT_DIR, exist_ok=True)
    np.savez_compressed(os.path.join(SPLIT_DIR, "edges_lp.npz"), **arrays)
    with open(os.path.join(SPLIT_DIR, "split_lp.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"\n已写入 {os.path.relpath(SPLIT_DIR, ROOT)}/edges_lp.npz 与 split_lp.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
