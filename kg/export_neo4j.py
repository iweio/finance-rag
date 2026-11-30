"""把图导出成 Neo4j 可导入的 CSV + Cypher，供「图数据库」那一套用。

为什么用 LOAD CSV 而不是 Python driver：
    Neo4j 镜像自带 `cypher-shell`，不需要在宿主机装 `neo4j` 包；
    导入命令一条就够，也方便答辩时现场跑。

产物（kg/neo4j/import/）：
    nodes_<Label>.csv          每类节点一个文件（id,label + 少量属性）
    edges_<TYPE>_<Src>_<Dst>.csv
    schema.cypher              唯一约束 + 索引
    load.cypher                全部导入语句（约束 → 节点 → 边）
    queries.cypher             8 条演示查询
    README.md                  怎么跑

用法：
    python kg/export_neo4j.py
"""
from __future__ import annotations

import csv
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "kg", "out")
NEO = os.path.join(ROOT, "kg", "neo4j", "import")

LABEL_OF = {
    "Clause": "Clause", "Chapter": "Chapter", "Doc": "Doc",
    "Agency": "Agency", "TopicTag": "TopicTag", "ExternalLaw": "ExternalLaw",
}
NODE_PROPS = {
    "Clause": ["doc_id", "clause_no", "clause_index", "chapter"],
    "Chapter": ["doc_id"],
    "Doc": ["doc_type", "domain", "status", "org"],
    "Agency": [],
    "TopicTag": [],
    "ExternalLaw": [],
}


def _rows(path: str):
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def main() -> int:
    nodes = list(_rows(os.path.join(OUT, "nodes.jsonl")))
    edges = list(_rows(os.path.join(OUT, "edges.jsonl")))
    os.makedirs(NEO, exist_ok=True)

    by_type: dict[str, list[dict]] = {}
    for n in nodes:
        by_type.setdefault(n["type"], []).append(n)

    node_files = {}
    for ntype, items in by_type.items():
        label = LABEL_OF.get(ntype, ntype)
        props = NODE_PROPS.get(ntype, [])
        fname = f"nodes_{label}.csv"
        with open(os.path.join(NEO, fname), "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "label", *props])
            for n in items:
                p = n.get("props", {})
                w.writerow([n["id"], n["label"], *[p.get(k, "") for k in props]])
        node_files[label] = fname

    edge_groups: dict[tuple[str, str, str], list[tuple[str, str]]] = {}
    for e in edges:
        src_type = e["src"].split(":", 1)[0]
        dst_type = e["dst"].split(":", 1)[0]
        mapping = {"C": "Clause", "CH": "Chapter", "D": "Doc",
                   "A": "Agency", "T": "TopicTag", "E": "ExternalLaw"}
        key = (e["type"], mapping.get(src_type, "Node"), mapping.get(dst_type, "Node"))
        edge_groups.setdefault(key, []).append((e["src"], e["dst"]))

    edge_files = {}
    for (etype, slabel, dlabel), pairs in edge_groups.items():
        fname = f"edges_{etype}_{slabel}_{dlabel}.csv"
        with open(os.path.join(NEO, fname), "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["src", "dst"])
            w.writerows(sorted(set(pairs)))
        edge_files[(etype, slabel, dlabel)] = fname

    # ---- schema ----
    schema = ["// 唯一约束 + 索引（先跑这个，导入才快）"]
    for label in node_files:
        schema.append(f"CREATE CONSTRAINT {label.lower()}_id IF NOT EXISTS "
                      f"FOR (n:{label}) REQUIRE n.id IS UNIQUE;")
        schema.append(f"CREATE INDEX {label.lower()}_label IF NOT EXISTS "
                      f"FOR (n:{label}) ON (n.label);")
    with open(os.path.join(NEO, "schema.cypher"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(schema) + "\n")

    # ---- load ----
    load = ["// 由 kg/export_neo4j.py 生成；在 Neo4j 容器里执行：",
            "//   cypher-shell -u neo4j -p <密码> -f /var/lib/neo4j/import/load.cypher",
            "", "// ---- 约束/索引 ----"]
    load += [line for line in schema if line.startswith("CREATE")]
    load.append("")
    for label, fname in node_files.items():
        props = NODE_PROPS.get(label, [])
        sets = [f"n.label = row.label"] + [f"n.{p} = row.{p}" for p in props]
        load.append(f"// {label}: {sum(1 for n in nodes if n['type'] == label)} 个")
        load.append(f"LOAD CSV WITH HEADERS FROM 'file:///{fname}' AS row")
        load.append(f"MERGE (n:{label} {{id: row.id}})")
        load.append(f"  SET {', '.join(sets)};")
        load.append("")
    for (etype, slabel, dlabel), fname in edge_files.items():
        n_edges = len(set(edge_groups[(etype, slabel, dlabel)]))
        load.append(f"// {etype}: {slabel} -> {dlabel}（{n_edges} 条）")
        load.append(f"LOAD CSV WITH HEADERS FROM 'file:///{fname}' AS row")
        load.append(f"MATCH (a:{slabel} {{id: row.src}}), (b:{dlabel} {{id: row.dst}})")
        load.append(f"MERGE (a)-[:{etype}]->(b);")
        load.append("")
    load.append("// 统计：节点/边总数")
    load.append("MATCH (n) RETURN count(n) AS nodes;")
    load.append("MATCH ()-[r]->() RETURN count(r) AS rels;")
    with open(os.path.join(NEO, "load.cypher"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(load) + "\n")

    # ---- demo queries ----
    queries = """// 1. 某条文的 1 跳邻居（按关系类型分组）
MATCH (c:Clause {id: 'C:NFRA-016-A26'})-[r]-(x)
RETURN type(r) AS rel, labels(x)[0] AS label, x.label AS name
ORDER BY rel, name LIMIT 50;

// 2. 某条文的 2 跳子图（前端/Neo4j Browser 直接可视化）
MATCH p = (c:Clause {id: 'C:NFRA-016-A26'})-[*1..2]-(x)
RETURN p LIMIT 100;

// 3. 引用网络：谁引用了《证券法》，引到第几条
MATCH (a:Clause)-[:CITES]->(b:Clause)
WHERE b.doc_id = 'NPC-010'
RETURN a.clause_no AS from_clause, b.clause_no AS to_clause
LIMIT 50;

// 4. 被引用最多的条文（入度）
MATCH ()-[r:CITES]->(b:Clause)
RETURN b.id AS clause, b.label AS no, count(r) AS cited_by
ORDER BY cited_by DESC LIMIT 10;

// 5. 某机关发布的所有法规，及其条文数
MATCH (a:Agency {label: '中国人民银行'})<-[:ISSUED_BY]-(d:Doc)
OPTIONAL MATCH (d)<-[:IN_DOC]-(c:Clause)
RETURN d.label AS doc, d.status AS status, count(c) AS clauses
ORDER BY clauses DESC;

// 6. 某主题标签下的法规（按领域）
MATCH (t:TopicTag {label: '反洗钱与反恐融资'})<-[:HAS_TAG]-(d:Doc)
RETURN d.label AS doc, d.domain AS domain, d.org AS org
ORDER BY doc;

// 7. 法规之间的引用（Doc 层）
MATCH (a:Doc)-[:CITES_DOC]->(b:Doc)
RETURN a.label AS citing, b.label AS cited
ORDER BY citing LIMIT 30;

// 8. 两条条文之间的最短路径（多跳推理的入口）
MATCH (a:Clause {id: 'C:NFRA-016-A26'}), (b:Clause {id: 'C:NPC-006-A39'})
MATCH p = shortestPath((a)-[*..6]-(b))
RETURN p, length(p) AS hops;
"""
    with open(os.path.join(NEO, "queries.cypher"), "w", encoding="utf-8", newline="\n") as f:
        f.write(queries)

    readme = f"""# Neo4j 导入包（由 kg/export_neo4j.py 生成）

节点 {len(nodes)} 个、边 {len(edges)} 条，导出 {len(node_files)} 个节点 CSV、{len(edge_files)} 个边 CSV。

## 启动并导入

```bash
# 1) 起 Neo4j（compose 里是可选 profile，不占默认 7 个服务）
docker compose --profile graph up -d neo4j

# 2) 等它 healthy（首次 20~40 秒），然后导入
docker compose exec neo4j cypher-shell -u neo4j -p rag_neo4j_pwd -f /var/lib/neo4j/import/load.cypher
```

导入完应看到 `nodes = {len(nodes)}`、`rels = {len(edges)}`。

## 查询

- `queries.cypher` 里有 8 条演示查询；
- 浏览器打开 <http://localhost:7474>（账号 `neo4j` / 密码见 compose 的 `NEO4J_AUTH`）。

## 注意

- CSV 必须放在容器的 `/var/lib/neo4j/import/` 下（compose 已把本目录只读挂进去）；
- `load.cypher` 是**幂等**的（全部 MERGE），重复跑不会产生重复节点；
- 中文标签是 UTF-8 写入的，Neo4j 5 直接支持。
"""
    with open(os.path.join(NEO, "README.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(readme)

    print(f"nodes={len(nodes)} edges={len(edges)}")
    print(f"node csv={len(node_files)} edge csv={len(edge_files)}")
    print(f"written to {os.path.relpath(NEO, ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
