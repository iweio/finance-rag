"""md 测试流水线：十步切片 → 测试_chunks → 测试_embeddings → Milvus 测试集合。

默认处理 5 份特征样例；--all 可只读预演或重切全部 Markdown。
产物全部隔离在生产目录之外：
    产出/测试_chunks/              ←→ 产出/chunks/
    产出/测试_embeddings/          ←→ 产出/embeddings/
    Milvus finance_clause_mdtest   ←→ finance_clause

用法：
    python 脚本/md_test_pipeline.py inspect --doc NFRA-010
    python 脚本/md_test_pipeline.py chunk
    python 脚本/md_test_pipeline.py chunk --doc CSRC-010 SSE-003
    python 脚本/md_test_pipeline.py chunk --all --dry-run
    python 脚本/md_test_pipeline.py embed
    python 脚本/md_test_pipeline.py ingest --recreate
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_CHUNK_DIR = os.path.join(ROOT, "产出", "测试_chunks")
TEST_EMBED_DIR = os.environ.get(
    "MD_TEST_EMBED_DIR", os.path.join(ROOT, "产出", "测试_embeddings"))
TEST_PARTS = os.path.join(TEST_EMBED_DIR, "parts")
TEST_COLLECTION = os.environ.get("MD_TEST_COLLECTION", "finance_clause_mdtest")

DOC_IDS = ["NPC-001", "PBC-057", "SZSE-002", "NFRA-016", "NFRA-001"]


def chunk_md(text: str, doc_id: str, title: str) -> list[dict]:
    from md_slice_flow import chunk_md as slice_markdown
    return slice_markdown(text, doc_id, title)


def _selected_docs(args) -> list[str]:
    from pipeline import MD_DIR
    if args.doc:
        return args.doc
    if args.all:
        return sorted({re.match(r"^([A-Z]+-\d{3})-", os.path.basename(p)).group(1)
                       for p in glob.glob(os.path.join(MD_DIR, "*.md"))
                       if re.match(r"^([A-Z]+-\d{3})-", os.path.basename(p))})
    return DOC_IDS


def cmd_chunk(args) -> None:
    from pipeline import load_meta, md_path
    meta = load_meta()
    doc_ids = _selected_docs(args)
    if not args.dry_run:
        os.makedirs(TEST_CHUNK_DIR, exist_ok=True)
    print(f"{'doc_id':10} {'切片器':>8} {'chunk':>6} {'表格片':>6} {'超短':>5} "
          f"{'平均长':>7} {'生产旧chunk':>10}")
    total = 0
    for doc_id in doc_ids:
        m = meta[doc_id]
        with open(md_path(doc_id), encoding="utf-8") as f:
            text = f.read()
        chunks = chunk_md(text, doc_id, m["doc_title"])
        if not args.dry_run:
            with open(os.path.join(TEST_CHUNK_DIR, f"{doc_id}.jsonl"), "w",
                      encoding="utf-8") as f:
                for c in chunks:
                    f.write(json.dumps(c, ensure_ascii=False) + "\n")
        total += len(chunks)
        avg = sum(len(c["text"]) for c in chunks) / len(chunks) if chunks else 0
        old_path = os.path.join(ROOT, "产出", "chunks", f"{doc_id}.jsonl")
        old = sum(1 for line in open(old_path, encoding="utf-8") if line.strip())
        slicer = chunks[0]["slicer"] if chunks else "-"
        print(f"{doc_id:10} {slicer:>8} {len(chunks):>6}"
              f" {sum(1 for c in chunks if c['chunk_type'] == 'table'):>6}"
              f" {sum(1 for c in chunks if c['is_short']):>5} {avg:>7.0f} {old:>10}")
    action = "预演" if args.dry_run else "产出"
    target = "未写文件" if args.dry_run else TEST_CHUNK_DIR
    print(f"\n{action} {len(doc_ids)} 份，合计 {total} 个 chunk，{target}")


def cmd_inspect(args) -> None:
    from md_slice_flow import dumps, run_steps
    from pipeline import load_meta, md_path
    meta = load_meta()
    with open(md_path(args.doc), encoding="utf-8") as f:
        result = run_steps(f.read(), args.doc, meta[args.doc]["doc_title"])
    steps = result["steps"]
    print(f"文档：{args.doc}  {meta[args.doc]['doc_title']}")
    print(f"\n[1] 解析：{len(steps['1_parse'])} 个块")
    print(dumps(steps["1_parse"] if args.full else steps["1_parse"][:3]))
    print(f"\n[2] 清洗：{len(steps['2_clean'])} 个块")
    print(f"\n[3] 标题树：\n{dumps(steps['3_heading_tree'])}")
    print(f"\n[4] 路由：{steps['4_route']}")
    print(f"\n[5] 语义单元：{len(steps['5_semantic_units'])} 个")
    for unit in steps["5_semantic_units"][:5]:
        print(f"  {unit['suffix']:>8}  {unit['kind']:<9} {len(unit['text']):>5} 字  "
              f"{unit['text'][:60].replace(chr(10), ' / ')}")
    print(f"\n[6] 二次切：{len(steps['6_split'])} 片")
    print(f"\n[7] 上下文：\n{steps['7_context'][0]['embed_text'] if steps['7_context'] else '-'}")
    print(f"\n[8] 稳定 ID：{[p['clause_id'] for p in steps['8_ids'][:10]]}")
    print(f"\n[9] 首个 chunk：\n{dumps(steps['9_chunks'][0] if steps['9_chunks'] else None)}")
    print(f"\n[10] 校验：\n{dumps(steps['10_validate'])}")


def cmd_embed() -> None:
    from embed import build_encoder
    rows = []
    for fp in sorted(glob.glob(os.path.join(TEST_CHUNK_DIR, "*.jsonl"))):
        with open(fp, encoding="utf-8") as f:
            rows += [json.loads(x) for x in f if x.strip()]
    if not rows:
        sys.exit("测试_chunks 为空，先跑 chunk")
    blank = [r["clause_id"] for r in rows if not (r.get("embed_text") or "").strip()]
    if blank:
        sys.exit(f"有 {len(blank)} 条 embed_text 为空：{blank[:5]}")
    model_name = os.environ.get("EMBED_MODEL", "BAAI/bge-m3")
    dim = int(os.environ.get("EMBED_DIM", "1024"))
    model = build_encoder(model_name)
    import numpy as np
    vecs = model.encode([r["embed_text"] for r in rows], batch_size=16,
                        normalize_embeddings=True, show_progress_bar=False)
    if vecs.shape[1] != dim:
        sys.exit(f"维度不符：模型出 {vecs.shape[1]}，EMBED_DIM={dim}")
    os.makedirs(TEST_PARTS, exist_ok=True)
    np.save(os.path.join(TEST_PARTS, "part-000.npy"), vecs.astype(np.float32))
    with open(os.path.join(TEST_PARTS, "part-000.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({"clause_id": r["clause_id"]}, ensure_ascii=False) + "\n")
    with open(os.path.join(TEST_EMBED_DIR, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump({"model": model_name, "dim": dim, "normalize": True,
                   "query_prefix_used": False, "total": len(rows)},
                  f, ensure_ascii=False, indent=2)
    print(f"{len(rows)} 条 × {dim} 维已编码，产出：{TEST_PARTS}")


def cmd_ingest(args) -> None:
    from pipeline import load_meta
    production_collection = os.environ.get("MILVUS_COLLECTION", "finance_clause")
    if not TEST_COLLECTION or TEST_COLLECTION == production_collection:
        sys.exit(f"拒绝写入生产集合：{TEST_COLLECTION!r}")
    from ingest import build_rows, build_schema, contract_limits
    import numpy as np
    chunks = []
    for fp in sorted(glob.glob(os.path.join(TEST_CHUNK_DIR, "*.jsonl"))):
        with open(fp, encoding="utf-8") as f:
            chunks += [json.loads(x) for x in f if x.strip()]
    parts = sorted(glob.glob(os.path.join(TEST_PARTS, "part-*.npy")))
    if not parts:
        sys.exit("没有测试向量，先跑 embed")
    vecs, vec_ids = [], []
    for p in parts:
        vecs.append(np.load(p))
        with open(p[:-4] + ".jsonl", encoding="utf-8") as f:
            vec_ids += [json.loads(x)["clause_id"] for x in f if x.strip()]
    vecs = np.vstack(vecs)

    if len(chunks) != len(vec_ids) or vec_ids != [c["clause_id"] for c in chunks]:
        sys.exit("chunk 与向量条数/顺序不一致")

    lim = contract_limits()
    over = []
    for f, mx in lim.items():
        worst, where = 0, ""
        for c in chunks:
            b = len(str(c.get(f) or "").encode("utf-8"))
            if b > worst:
                worst, where = b, c["clause_id"]
        if worst > mx:
            over.append(f"{f} {worst}>{mx}（{where}）")
    if over:
        sys.exit("字段超 max_length：\n" + "\n".join("   - " + o for o in over))
    print(f"字节预检过（{len(lim)} 个 VARCHAR 字段）")

    from pymilvus import Collection, connections, utility
    host = os.environ.get("MILVUS_HOST", "localhost")
    port = os.environ.get("MILVUS_PORT", "19530")
    connections.connect(alias="default", host=host, port=port)
    print(f"已连 Milvus {host}:{port}")
    if utility.has_collection(TEST_COLLECTION):
        if not args.recreate:
            sys.exit(f"{TEST_COLLECTION} 已存在，重灌加 --recreate")
        utility.drop_collection(TEST_COLLECTION)
        print(f"已删旧 {TEST_COLLECTION}")
    dim = int(os.environ.get("EMBED_DIM", "1024"))
    coll = Collection(TEST_COLLECTION, schema=build_schema(dim))
    rows = build_rows(chunks, vecs, load_meta())
    for i in range(0, len(rows), args.batch):
        coll.insert(rows[i:i + args.batch])
    coll.flush()
    coll.create_index("embedding", {"index_type": "HNSW", "metric_type": "COSINE",
                                    "params": {"M": 16, "efConstruction": 200}})
    for f in ("status", "domain", "effective_date"):
        coll.create_index(f, {"index_type": "INVERTED"})
    coll.load()
    n = coll.query(expr="clause_id != ''", output_fields=["count(*)"])[0]["count(*)"]
    print(f"落库 count(*) = {n}，期望 {len(rows)}")
    if n != len(rows):
        sys.exit(f"落库复核未过：{n} != {len(rows)}")
    print(f"### {TEST_COLLECTION} 就位：{n} 条")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("chunk", help="Markdown → 产出/测试_chunks/")
    scope = p.add_mutually_exclusive_group()
    scope.add_argument("--doc", nargs="+", help="指定 doc_id")
    scope.add_argument("--all", action="store_true", help="处理全部 Markdown")
    p.add_argument("--dry-run", action="store_true", help="只校验统计，不写文件")
    p = sub.add_parser("inspect", help="逐步展示十步中间结果")
    p.add_argument("--doc", required=True)
    p.add_argument("--full", action="store_true", help="打印全部解析块")
    sub.add_parser("embed", help="测试 chunks → 产出/测试_embeddings/")
    p = sub.add_parser("ingest", help="灌 Milvus 测试集合")
    p.add_argument("--recreate", action="store_true")
    p.add_argument("--batch", type=int, default=500)
    args = ap.parse_args()
    if args.cmd == "chunk":
        cmd_chunk(args)
    elif args.cmd == "inspect":
        cmd_inspect(args)
    elif args.cmd == "embed":
        cmd_embed()
    else:
        cmd_ingest(args)


if __name__ == "__main__":
    main()
