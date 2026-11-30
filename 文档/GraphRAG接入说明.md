# GraphRAG 接入说明（2026-11-29）

## 做了什么

把 HGT 图表示接进检索的 **rerank 阶段**，链路：

```
Milvus 向量 + BM25 → RRF → bge-reranker 取 top-N
    → GraphRAG：HGT 余弦 + 图邻近度 → 最终 top-k
```

新增/修改：

| 文件 | 作用 |
|---|---|
| `rag_core/graph_rerank.py` | 只读 serving，算 `gnn_cos` / `graph_prox` / `graph_score` |
| `rag_core/retriever.py` | `retrieve()`/`search()` 在 rerank 后调用 GraphRAG；缺产物静默降级 |
| `kg/export_serving.py` | 新增 `node_ids.json`（Clause 行序）；`dim` 改为真实 256 |
| `docker-compose.yml` | `ENABLE_GRAPH_RERANK`（默认 0） |
| `脚本/_eval_graph_rag.py` | 50 题 baseline / GraphRAG 对比 |

## 打分

- `query_vec`：top `seed_k`（默认 5）候选的 HGT 向量加权平均；
- `gnn_cos = cos(query_vec, clause_vec)`，截到 `[0,1]`；
- `graph_prox = max(1/(1+hop))`：seed=1、1 跳=0.5、2 跳=0.33；
- `graph_score = 0.7*gnn_cos + 0.3*graph_prox`；
- `final = base_rerank_score + alpha*graph_score`，`alpha` 默认 0.15。

只重排已有候选，不生成新候选；table/标题 chunk 不在图里，`graph_score=0`，不惩罚。

## 实测（50 题，47 计入）

| 模式 | top-1 | top-5 | MRR |
|---|---|---|---|
| baseline（`ENABLE_GRAPH_RERANK=0`） | 78.7% | 100% | 0.883 |
| GraphRAG alpha=0.02–0.10 | **80.9%** | 100% | **0.894** |
| GraphRAG alpha=0.15 | 78.7% | 100% | 0.879 |

结论：**默认开启，alpha=0.05**；alpha=0.15 会过冲，已从默认值移除。
图扩展候选（`ENABLE_GRAPH_EXPAND=1`）与不开扩展结果完全相同，默认关闭。

## 怎么开/关

默认已经开启。关闭：

```powershell
cd "C:\Users\Xx092\OneDrive\Desktop\rag\RAG\RAG"
$env:ENABLE_GRAPH_RERANK="0"
docker compose up -d backend
```

改 alpha：

```powershell
$env:GRAPH_RERANK_ALPHA="0.03"
docker compose up -d backend
```

`.env` 里默认 `ENABLE_GRAPH_RERANK=1 / GRAPH_RERANK_ALPHA=0.05 / ENABLE_GRAPH_EXPAND=0`。

## 下一步可调

1. ~~alpha 调参~~：已做，0.02–0.10 平台期；0.15 过冲；
2. **只对低置信候选启用**：base rerank 分差小时才加图信号；
3. ~~图扩展候选~~：已做，无额外收益；若要继续，需扩大 seed/跳数并重训 HGT；
4. **用 query 文本编码做图向量**：现在 query 向量是候选 HGT 均值，不是真正 query 编码；
5. **单独评测 MRR@10**：top-5 已饱和 100%，需要更大 k 才看得出图信号。

## 相关评测产物

- `产出/评估集/结果_baseline.json`
- `产出/评估集/结果_alpha_grid.json`（alpha 网格 + 图扩展）
- `产出/评估集/结果_graph_rag_alpha015.json`（旧 alpha=0.15 对照）
