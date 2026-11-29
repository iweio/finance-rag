"""知识图谱体检：在改图之前先把"哪些细节真的有问题"量化出来。

只读 kg/out/{nodes,edges,citation_edges}，不修改任何产物。
用法：python kg/audit_graph.py
输出：kg/out/audit.json + 终端摘要
"""
from __future__ import annotations

import collections
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "kg", "out")

RE_JUNK_CHAPTER = re.compile(r"(\d|\.{3,}|第\s*\d+\s*页|-\s*\d+\s*-|…{2,})")
RE_RANGE = re.compile(r"第\s*[一二三四五六七八九十百零〇\d]+\s*条\s*(?:至|到|—|-|~)\s*第?\s*[一二三四五六七八九十百零〇\d]+\s*条")
RE_MULTI = re.compile(r"第\s*[一二三四五六七八九十百零〇\d]+\s*条\s*[、,，和及]\s*第?\s*[一二三四五六七八九十百零〇\d]+\s*条")


def norm_law(name: str) -> str:
    s = name.strip().strip("《》")
    s = re.sub(r"^中华人民共和国", "", s)
    s = re.sub(r"[（(]\s*(试行|修订|修正|草案|征求意见稿)[^）)]*[）)]$", "", s)
    s = re.sub(r"\s+", "", s)
    return s


def main() -> int:
    nodes = [json.loads(l) for l in open(os.path.join(OUT, "nodes.jsonl"), encoding="utf-8")]
    edges = [json.loads(l) for l in open(os.path.join(OUT, "edges.jsonl"), encoding="utf-8")]
    citations = list(__import__("csv").DictReader(
        open(os.path.join(OUT, "citation_edges.csv"), encoding="utf-8-sig")))

    by_type = collections.Counter(n["type"] for n in nodes)
    ecount = collections.Counter(e["type"] for e in edges)
    report: dict = {"node_counts": dict(by_type), "edge_counts": dict(ecount)}

    # 1) 自环 / 重复边
    self_loops = [e for e in edges if e["src"] == e["dst"]]
    seen = set()
    dup = 0
    for e in edges:
        k = (e["src"], e["type"], e["dst"])
        if k in seen:
            dup += 1
        seen.add(k)
    report["self_loops"] = len(self_loops)
    report["duplicate_edges"] = dup
    report["self_loop_samples"] = self_loops[:5]

    # 2) 外部法规别名重复
    laws = [n for n in nodes if n["type"] == "ExternalLaw"]
    groups: dict[str, list[dict]] = collections.defaultdict(list)
    for n in laws:
        groups[norm_law(n["label"])].append(n)
    dup_groups = {k: v for k, v in groups.items() if len(v) > 1}
    report["external_law_nodes"] = len(laws)
    report["external_law_dup_groups"] = len(dup_groups)
    report["external_law_dup_examples"] = [
        {"norm": k, "variants": [x["label"] for x in v[:4]]} for k, v in list(dup_groups.items())[:12]
    ]

    # 3) 章节名噪声
    chapters = [n for n in nodes if n["type"] == "Chapter"]
    bad_ch = [n for n in chapters if RE_JUNK_CHAPTER.search(n["label"])]
    report["chapter_nodes"] = len(chapters)
    report["chapter_junk"] = len(bad_ch)
    report["chapter_junk_samples"] = [n["label"][:60] for n in bad_ch[:8]]

    # 4) 条文 label 歧义（同名"第二十六条"跨多少文档）
    clause_labels = collections.defaultdict(set)
    for n in nodes:
        if n["type"] == "Clause":
            clause_labels[n["label"]].add(n["props"].get("doc_id"))
    ambiguous = {k: len(v) for k, v in clause_labels.items() if len(v) > 1}
    report["clause_label_ambiguous"] = len(ambiguous)
    report["clause_label_max_docs"] = max(ambiguous.values()) if ambiguous else 0

    # 5) 引用漏抽：含"至/、"但没解析出 clause 的 raw 模式
    miss_range = [c for c in citations if RE_RANGE.search(c["raw"])]
    miss_multi = [c for c in citations if RE_MULTI.search(c["raw"])]
    report["citations"] = len(citations)
    report["citation_resolution"] = dict(collections.Counter(c["resolution"] for c in citations))
    report["range_citations"] = len(miss_range)
    report["range_examples"] = [c["raw"] for c in miss_range[:8]]
    report["multi_citations"] = len(miss_multi)
    report["multi_examples"] = [c["raw"] for c in miss_multi[:8]]
    report["unresolved_examples"] = [c["raw"] for c in citations if c["resolution"] != "clause"][:12]

    # 6) 机关 / 标签清单
    report["agencies"] = [n["label"] for n in nodes if n["type"] == "Agency"]
    report["tags"] = [n["label"] for n in nodes if n["type"] == "TopicTag"]

    # 7) CITES_DOC 自环/方向
    cite_doc = [e for e in edges if e["type"] == "CITES_DOC"]
    report["cites_doc"] = len(cite_doc)
    report["cites_doc_self"] = sum(1 for e in cite_doc if e["src"] == e["dst"])

    with open(os.path.join(OUT, "audit.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(json.dumps({k: v for k, v in report.items()
                      if k in ("node_counts", "edge_counts", "self_loops", "duplicate_edges",
                               "external_law_nodes", "external_law_dup_groups", "chapter_junk",
                               "clause_label_ambiguous", "clause_label_max_docs",
                               "citations", "citation_resolution", "range_citations",
                               "multi_citations", "cites_doc_self")},
                     ensure_ascii=False, indent=2))
    print("\n重复法规示例：", json.dumps(report["external_law_dup_examples"][:6], ensure_ascii=False))
    print("章节噪声示例：", report["chapter_junk_samples"][:5])
    print("含范围/并列的引用：", report["range_examples"][:5], report["multi_examples"][:5])
    print(f"\n写入 {os.path.relpath(os.path.join(OUT, 'audit.json'), ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
