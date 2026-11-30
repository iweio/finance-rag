// 唯一约束 + 索引（先跑这个，导入才快）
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
