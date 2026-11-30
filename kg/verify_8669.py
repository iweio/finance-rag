"""8,669 切片重建/训练后的产物自检（不依赖 torch/Milvus）。

    python kg/verify_8669.py

检查：
1. chunks 8,669（8,554 clause + 115 table），159 docs；
2. embeddings manifest total == 8,669；
3. 图规模：Clause == 有条款号的 clause 数（当前 8,352）；
4. features Clause 行数 == 图 Clause 数；
5. split_lp.json 每个边三元组三部分之和 == 边数；
6. train_metrics.json 存在且 best_val_mrr > 0。
"""
from __future__ import annotations

import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "kg", "out")
CHUNKS = os.path.join(ROOT, "产出", "chunks")
EMB = os.path.join(ROOT, "产出", "embeddings")

fails: list[str] = []
warns: list[str] = []


def check(ok: bool, msg: str, hard: bool = True) -> None:
    if ok:
        print(f"[PASS] {msg}")
    elif hard:
        fails.append(msg)
        print(f"[FAIL] {msg}")
    else:
        warns.append(msg)
        print(f"[WARN] {msg}")


def main() -> int:
    rows = []
    for fn in sorted(glob.glob(os.path.join(CHUNKS, "*.jsonl"))):
        with open(fn, encoding="utf-8") as f:
            rows += [json.loads(line) for line in f if line.strip()]
    clause = [r for r in rows if (r.get("chunk_type") or "clause") == "clause"]
    citable = [r for r in clause if (r.get("clause_no") or "").strip()]
    table = [r for r in rows if r.get("chunk_type") == "table"]
    check(len(rows) == 8669, f"chunks = {len(rows)}（期望 8,669）")
    check(len({r['doc_id'] for r in rows}) == 159, "docs = 159")
    check(len(table) == 115, f"table chunk = {len(table)}（期望 115，仅进 Milvus）")
    check(len(citable) == 8352, f"可进图的 clause = {len(citable)}（期望 8,352）")

    manifest = os.path.join(EMB, "manifest.json")
    if os.path.isfile(manifest):
        m = json.load(open(manifest, encoding="utf-8"))
        check(int(m.get("total", 0)) == 8669, f"embeddings total = {m.get('total')}")
        check(int(m.get("dim", 0)) == 1024, f"embedding dim = {m.get('dim')}")
    else:
        warns.append("embeddings/manifest.json 不存在（还没跑 脚本/embed.py）")
        print("[WARN] embeddings 缺失，跳过向量检查")

    stats_path = os.path.join(OUT, "graph_stats.json")
    if os.path.isfile(stats_path):
        st = json.load(open(stats_path, encoding="utf-8"))
        check(st["node_count"]["Clause"] == len(citable),
              f"图 Clause = {st['node_count']['Clause']}（应等于可进图 clause {len(citable)}）")
        check(st["node_count"]["Doc"] == 159, f"图 Doc = {st['node_count']['Doc']}")
        check(st["total_nodes"] > 9000, f"图节点 = {st['total_nodes']}")
        check(st["total_edges"] > 30000, f"图边 = {st['total_edges']}")
    else:
        warns.append("kg/out/graph_stats.json 不存在（还没跑 kg/build_graph.py）")

    feat_path = os.path.join(OUT, "features", "features.json")
    if os.path.isfile(feat_path):
        feat = json.load(open(feat_path, encoding="utf-8"))
        rows_n = feat.get("types", {}).get("Clause", {}).get("rows")
        check(rows_n == len(citable), f"features Clause = {rows_n}")
        # Doc 允许零向量：6 份纯表格/标题文件没有 clause 邻居（HGT 投影兜底）；
        # 其余类型若出现零向量，说明聚合边断了，必须修。
        zero_bad = {t: v.get("zero_rows", 0) for t, v in feat.get("types", {}).items()
                    if t != "Doc" and v.get("zero_rows", 0)}
        check(not zero_bad, f"features 非 Doc 零向量 = {zero_bad or 0}")
        doc_zero = feat.get("types", {}).get("Doc", {}).get("zero_rows", 0)
        if doc_zero:
            warns.append(f"Doc 零向量 {doc_zero} 个（纯表格/标题文件，允许）")
            print(f"[WARN] Doc 零向量 {doc_zero} 个（允许）")
    else:
        warns.append("kg/out/features/features.json 不存在（还没跑 kg/features.py）")

    split_path = os.path.join(OUT, "split", "split_lp.json")
    if os.path.isfile(split_path):
        sp = json.load(open(split_path, encoding="utf-8"))
        for key, info in sp.get("edge_types", {}).items():
            total = sum(info["by_split"].values())
            check(total == info["total"], f"{key} 三部分之和 = {total}/{info['total']}")
    else:
        warns.append("kg/out/split/split_lp.json 不存在（还没跑 kg/split_lp.py）")

    metric_path = os.path.join(OUT, "train_metrics.json")
    if os.path.isfile(metric_path):
        tm = json.load(open(metric_path, encoding="utf-8"))
        check(float(tm.get("best_val_mrr", 0)) > 0,
              f"train_metrics best_val_mrr = {tm.get('best_val_mrr')}")
    else:
        warns.append("kg/out/train_metrics.json 不存在（还没跑 kg/train_hgt.py）")

    print()
    if fails:
        print(f"### {len(fails)} 项失败，先修再训练")
        return 1
    if warns:
        print(f"### 通过（{len(warns)} 项待完成）")
    else:
        print("### 全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
