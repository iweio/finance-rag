# Neo4j 导入包（由 kg/export_neo4j.py 生成）

节点 9760 个、边 35073 条，导出 6 个节点 CSV、10 个边 CSV。

## 启动并导入

```bash
# 1) 起 Neo4j（compose 里是可选 profile，不占默认 7 个服务）
docker compose --profile graph up -d neo4j

# 2) 等它 healthy（首次 20~40 秒），然后导入
docker compose exec neo4j cypher-shell -u neo4j -p rag_neo4j_pwd -f /var/lib/neo4j/import/load.cypher
```

导入完应看到 `nodes = 9760`、`rels = 35073`。

## 查询

- `queries.cypher` 里有 8 条演示查询；
- 浏览器打开 <http://localhost:7474>（账号 `neo4j` / 密码见 compose 的 `NEO4J_AUTH`）。

## 注意

- CSV 必须放在容器的 `/var/lib/neo4j/import/` 下（compose 已把本目录只读挂进去）；
- `load.cypher` 是**幂等**的（全部 MERGE），重复跑不会产生重复节点；
- 中文标签是 UTF-8 写入的，Neo4j 5 直接支持。
