// 1. 某条文的 1 跳邻居（按关系类型分组）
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
