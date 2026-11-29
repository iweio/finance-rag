// 由 kg/export_neo4j.py 生成；在 Neo4j 容器里执行：
//   cypher-shell -u neo4j -p <密码> -f /var/lib/neo4j/import/load.cypher

// ---- 约束/索引 ----
CREATE CONSTRAINT agency_id IF NOT EXISTS FOR (n:Agency) REQUIRE n.id IS UNIQUE;
CREATE INDEX agency_label IF NOT EXISTS FOR (n:Agency) ON (n.label);
CREATE CONSTRAINT clause_id IF NOT EXISTS FOR (n:Clause) REQUIRE n.id IS UNIQUE;
CREATE INDEX clause_label IF NOT EXISTS FOR (n:Clause) ON (n.label);
CREATE CONSTRAINT chapter_id IF NOT EXISTS FOR (n:Chapter) REQUIRE n.id IS UNIQUE;
CREATE INDEX chapter_label IF NOT EXISTS FOR (n:Chapter) ON (n.label);
CREATE CONSTRAINT doc_id IF NOT EXISTS FOR (n:Doc) REQUIRE n.id IS UNIQUE;
CREATE INDEX doc_label IF NOT EXISTS FOR (n:Doc) ON (n.label);
CREATE CONSTRAINT externallaw_id IF NOT EXISTS FOR (n:ExternalLaw) REQUIRE n.id IS UNIQUE;
CREATE INDEX externallaw_label IF NOT EXISTS FOR (n:ExternalLaw) ON (n.label);
CREATE CONSTRAINT topictag_id IF NOT EXISTS FOR (n:TopicTag) REQUIRE n.id IS UNIQUE;
CREATE INDEX topictag_label IF NOT EXISTS FOR (n:TopicTag) ON (n.label);

// Agency: 23 个
LOAD CSV WITH HEADERS FROM 'file:///nodes_Agency.csv' AS row
MERGE (n:Agency {id: row.id})
  SET n.label = row.label;

// Clause: 8352 个
LOAD CSV WITH HEADERS FROM 'file:///nodes_Clause.csv' AS row
MERGE (n:Clause {id: row.id})
  SET n.label = row.label, n.doc_id = row.doc_id, n.clause_no = row.clause_no, n.clause_index = row.clause_index, n.chapter = row.chapter;

// Chapter: 922 个
LOAD CSV WITH HEADERS FROM 'file:///nodes_Chapter.csv' AS row
MERGE (n:Chapter {id: row.id})
  SET n.label = row.label, n.doc_id = row.doc_id;

// Doc: 159 个
LOAD CSV WITH HEADERS FROM 'file:///nodes_Doc.csv' AS row
MERGE (n:Doc {id: row.id})
  SET n.label = row.label, n.doc_type = row.doc_type, n.domain = row.domain, n.status = row.status, n.org = row.org;

// ExternalLaw: 282 个
LOAD CSV WITH HEADERS FROM 'file:///nodes_ExternalLaw.csv' AS row
MERGE (n:ExternalLaw {id: row.id})
  SET n.label = row.label;

// TopicTag: 22 个
LOAD CSV WITH HEADERS FROM 'file:///nodes_TopicTag.csv' AS row
MERGE (n:TopicTag {id: row.id})
  SET n.label = row.label;

// IN_CHAPTER: Clause -> Chapter（7590 条）
LOAD CSV WITH HEADERS FROM 'file:///edges_IN_CHAPTER_Clause_Chapter.csv' AS row
MATCH (a:Clause {id: row.src}), (b:Chapter {id: row.dst})
MERGE (a)-[:IN_CHAPTER]->(b);

// IN_DOC: Clause -> Doc（8352 条）
LOAD CSV WITH HEADERS FROM 'file:///edges_IN_DOC_Clause_Doc.csv' AS row
MATCH (a:Clause {id: row.src}), (b:Doc {id: row.dst})
MERGE (a)-[:IN_DOC]->(b);

// MENTIONS_DOC: Clause -> Doc（454 条）
LOAD CSV WITH HEADERS FROM 'file:///edges_MENTIONS_DOC_Clause_Doc.csv' AS row
MATCH (a:Clause {id: row.src}), (b:Doc {id: row.dst})
MERGE (a)-[:MENTIONS_DOC]->(b);

// MENTIONS_EXT: Clause -> ExternalLaw（580 条）
LOAD CSV WITH HEADERS FROM 'file:///edges_MENTIONS_EXT_Clause_ExternalLaw.csv' AS row
MATCH (a:Clause {id: row.src}), (b:ExternalLaw {id: row.dst})
MERGE (a)-[:MENTIONS_EXT]->(b);

// NEXT: Clause -> Clause（16398 条）
LOAD CSV WITH HEADERS FROM 'file:///edges_NEXT_Clause_Clause.csv' AS row
MATCH (a:Clause {id: row.src}), (b:Clause {id: row.dst})
MERGE (a)-[:NEXT]->(b);

// CITES: Clause -> Clause（137 条）
LOAD CSV WITH HEADERS FROM 'file:///edges_CITES_Clause_Clause.csv' AS row
MATCH (a:Clause {id: row.src}), (b:Clause {id: row.dst})
MERGE (a)-[:CITES]->(b);

// IN_DOC: Chapter -> Doc（922 条）
LOAD CSV WITH HEADERS FROM 'file:///edges_IN_DOC_Chapter_Doc.csv' AS row
MATCH (a:Chapter {id: row.src}), (b:Doc {id: row.dst})
MERGE (a)-[:IN_DOC]->(b);

// CITES_DOC: Doc -> Doc（202 条）
LOAD CSV WITH HEADERS FROM 'file:///edges_CITES_DOC_Doc_Doc.csv' AS row
MATCH (a:Doc {id: row.src}), (b:Doc {id: row.dst})
MERGE (a)-[:CITES_DOC]->(b);

// HAS_TAG: Doc -> TopicTag（206 条）
LOAD CSV WITH HEADERS FROM 'file:///edges_HAS_TAG_Doc_TopicTag.csv' AS row
MATCH (a:Doc {id: row.src}), (b:TopicTag {id: row.dst})
MERGE (a)-[:HAS_TAG]->(b);

// ISSUED_BY: Doc -> Agency（232 条）
LOAD CSV WITH HEADERS FROM 'file:///edges_ISSUED_BY_Doc_Agency.csv' AS row
MATCH (a:Doc {id: row.src}), (b:Agency {id: row.dst})
MERGE (a)-[:ISSUED_BY]->(b);

// 统计：节点/边总数
MATCH (n) RETURN count(n) AS nodes;
MATCH ()-[r]->() RETURN count(r) AS rels;
