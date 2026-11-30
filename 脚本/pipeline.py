"""知识库流水线：完整 Markdown → 十步切片 → `产出/chunks/`。

输入是人工校对过的 `产出/完整Markdown/{doc_id}-{标题}.md`，不再读 PDF/DOCX。
十步流程在 `md_slice_flow.run_steps`：解析 → 清洗 → 标题树 → 路由 → 组块 →
二次切 → 上下文 → ID → 输出 → 校验，这里只负责按文档跑、过闸门、落盘。

产出：
    产出/chunks/{doc_id}.jsonl     一行一个 chunk，是 `embed.py` / `ingest.py` 的直接输入

用法：
    python 脚本/pipeline.py --sample          # 覆盖各切片器的 10 份样例
    python 脚本/pipeline.py --doc PBC-049     # 指定若干份
    python 脚本/pipeline.py --all             # 全量 159 份
    python 脚本/pipeline.py --all --dry       # 只切片校验，不写文件
    python 脚本/pipeline.py --all --out 产出/_chunks_check

契约：SPEC.md §3（切分锚点）、技术方案 §4/§5。切片规则以 `md_slice_flow.py` 为准，
本文件不另写一套锚点或切分逻辑。
"""
import argparse
import json
import os
import sys

import openpyxl

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from md_slice_flow import run_steps  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "产出")
MD_DIR = os.path.join(OUT, "完整Markdown")
CHUNK_DIR = os.environ.get("PIPELINE_CHUNK_DIR", os.path.join(OUT, "chunks"))


def load_meta() -> dict[str, dict]:
    """从 产出/语料元数据.xlsx 读每份文件的元数据。"""
    ws = openpyxl.load_workbook(os.path.join(OUT, "语料元数据.xlsx")).active
    hdr = [c.value for c in ws[1]]
    return {r[1]: dict(zip(hdr, r)) for r in ws.iter_rows(min_row=2, values_only=True)}


def md_path(doc_id: str) -> str:
    """doc_id → 唯一的 Markdown 路径。命名不唯一时立刻中止，不猜。"""
    prefix = f"{doc_id}-"
    matches = sorted(
        os.path.join(MD_DIR, name) for name in os.listdir(MD_DIR)
        if name.startswith(prefix) and name.endswith(".md"))
    if len(matches) != 1:
        raise SystemExit(f"{doc_id} 在 {MD_DIR} 下不是唯一命中：{matches}")
    return matches[0]


def md_doc_ids() -> set[str]:
    ids = set()
    for name in os.listdir(MD_DIR):
        if not name.endswith(".md"):
            continue
        stem = name[:-3]
        parts = stem.split("-", 2)
        if len(parts) < 3:
            raise SystemExit(f"Markdown 文件名不符合 {{doc_id}}-{{标题}}.md：{name}")
        ids.add(f"{parts[0]}-{parts[1]}")
    return ids


def slice_doc(row: dict) -> dict:
    """切一份文档，返回 chunk 与校验报告。校验不过直接抛，带 doc_id 上下文。"""
    path = md_path(row["doc_id"])
    with open(path, encoding="utf-8") as f:
        text = f.read()
    result = run_steps(text, row["doc_id"], row["doc_title"])
    report = result["report"]
    if not report["ok"]:
        raise SystemExit(
            f"### {row['doc_id']} 切片校验未过：\n"
            + "\n".join("   - " + e for e in report["errors"]))
    return {"row": row, "chunks": result["chunks"], "report": report, "path": path}


def run(rows: list[dict], dry: bool = False, out_dir: str = CHUNK_DIR,
        expect_chunks: int | None = None) -> dict:
    """逐份切片，先全部算完、过闸门，再统一落盘。

    **先算后写**是刻意的：一旦某份校验失败，生产目录不会被写进一半新、一半旧。
    """
    if not dry:
        os.makedirs(out_dir, exist_ok=True)

    results = [slice_doc(row) for row in rows]

    if expect_chunks is not None:
        total = sum(len(r["chunks"]) for r in results)
        if total != expect_chunks:
            raise SystemExit(
                f"### 闸门未过：chunk 合计 {total} != 期望 {expect_chunks}"
                f"（切片规则或语料变了，确认后改 --expect-chunks）")

    if not dry:
        for result in results:
            path = os.path.join(out_dir, f"{result['row']['doc_id']}.jsonl")
            tmp = f"{path}.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                for chunk in result["chunks"]:
                    f.write(json.dumps(chunk, ensure_ascii=False) + "\n")
            os.replace(tmp, path)

    summary = []
    for result in results:
        chunks = result["chunks"]
        summary.append({
            "doc_id": result["row"]["doc_id"],
            "slicer": result["report"]["slicer"],
            "chunk": len(chunks),
            "table": sum(1 for c in chunks if c["chunk_type"] == "table"),
            "short": sum(1 for c in chunks if c["is_short"]),
            "avg": sum(len(c["text"]) for c in chunks) / len(chunks) if chunks else 0,
            "warnings": len(result["report"]["warnings"]),
        })
    return {"total": sum(s["chunk"] for s in summary), "summary": summary}


def pick_sample(rows: list[dict], n: int = 10) -> list[dict]:
    """覆盖式抽样：每种切片器（laws/title/table/one/general）各取一份，再补极值。

    不再按「PDF × DOCX」分组 —— 输入只剩 Markdown，真正会切错的是**路由类型**：
    laws 的锚点、table 的表头、title 的层级。按切片器覆盖才抽得到边界样本。
    """
    profiles = []
    for row in rows:
        result = slice_doc(row)
        profiles.append((len(result["chunks"]), result["report"]["slicer"], row))

    by: dict[str, list[tuple[int, dict]]] = {}
    for count, slicer, row in profiles:
        by.setdefault(slicer, []).append((count, row))

    picked: list[dict] = []
    seen: set[str] = set()
    for slicer in sorted(by):
        group = sorted(by[slicer], key=lambda item: item[0])
        count, row = group[len(group) // 2]       # 取条数居中的，避开极端
        picked.append(row)
        seen.add(row["doc_id"])

    rest = sorted((item for item in profiles if item[2]["doc_id"] not in seen),
                  key=lambda item: -item[0])
    for _, _, row in rest:
        if len(picked) >= n:
            break
        picked.append(row)
        seen.add(row["doc_id"])
    return picked[:n]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", action="store_true", help="按切片器抽 10 份样例")
    ap.add_argument("--all", action="store_true", help="全量 159 份")
    ap.add_argument("--doc", nargs="*", default=[], help="指定 doc_id")
    ap.add_argument("--dry", action="store_true", help="只切片校验，不落盘")
    ap.add_argument("--out", default=CHUNK_DIR, help=f"chunk 输出目录（默认 {CHUNK_DIR}）")
    ap.add_argument("--expect-chunks", type=int, default=None,
                    help="总 chunk 数闸门；当前全量基线 8669")
    args = ap.parse_args()

    meta = load_meta()
    if args.doc:
        missing = [d for d in args.doc if d not in meta]
        if missing:
            ap.error(f"元数据里没有这些 doc_id：{missing}")
        rows = [meta[d] for d in args.doc]
    elif args.all:
        md_ids = md_doc_ids()
        if md_ids != set(meta):
            only_md = sorted(md_ids - set(meta))
            only_meta = sorted(set(meta) - md_ids)
            raise SystemExit(
                "### 闸门未过：Markdown 与元数据不是一一对应\n"
                f"   只在 Markdown：{only_md[:10]}\n"
                f"   只在元数据：{only_meta[:10]}")
        rows = list(meta.values())
    elif args.sample:
        rows = pick_sample(list(meta.values()))
    else:
        ap.error("要给 --sample / --all / --doc 之一")

    res = run(rows, dry=args.dry, out_dir=args.out,
              expect_chunks=args.expect_chunks)

    print(f"{'doc_id':10} {'切片器':>8} {'chunk':>6} {'表格片':>6} {'超短':>5} "
          f"{'平均长':>7} {'告警':>5}")
    for s in res["summary"]:
        print(f"{s['doc_id']:10} {s['slicer']:>8} {s['chunk']:>6} {s['table']:>6} "
              f"{s['short']:>5} {s['avg']:>7.0f} {s['warnings']:>5}")
    print(f"\n{len(rows)} 份  |  chunk 合计 {res['total']}")
    if args.dry:
        print("预演：未写文件")
    else:
        print(f"产出：{args.out}")


if __name__ == "__main__":
    main()