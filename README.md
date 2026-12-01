# 金融制度知识库 RAG

把 159 份金融监管制度文件切成 8669 条条文向量，让用户问「商业银行贷款应当遵守哪些资产负债比例管理规定」
时，系统答得出、并且指得出出自哪部法规的第几条。

- 数据：`数据源/` → `产出/`（chunks / embeddings）→ Milvus `finance_clause`
- 核心：`rag_core/`（混合检索 + RRF + rerank + 引用校验 + 拒答）
- 接口：`backend/`（FastAPI，15 个接口：8 个业务 + 2 个认证 + 3 个知识图谱 + 2 个可观测（`/version`、`/stats`））
- 前端：`frontend/`（Vue3 + Vite + Element Plus，7 个页面，含 `/graph` 图谱页）
- 契约：`契约/`（SPEC / API / DB / MODULE / DEPLOY / README，字段名以这六份为准）

## 快速启动（Docker，7 个服务）

```bash
cp .env.example .env
#   必填：LLM_API_KEY（大模型密钥）
#   生产必填：JWT_SECRET（登录令牌密钥，缺失会拒绝启动）
bash start.sh          # Windows: start.bat
```

启动后：

| 入口 | 地址 |
|---|---|
| 前端 | http://localhost:8080 |
| 接口文档 | http://localhost:8000/docs |
| 健康检查 | http://localhost:8080/api/v1/health |

### 首次启动后必须灌库（否则前端能开、但问不出东西）

Milvus 首次是**空库**，`row_count` 会是 0。在仓库根跑一次（`脚本/` 与 `产出/` 已只读挂进 backend 容器）：

```bash
docker compose exec backend python 脚本/ingest.py --recreate
# 期望：落库 count(*) = 8669
```

> 这一步要求 `产出/embeddings/parts/*.npy` 在仓库里（共约 32MB，`.gitignore` 默认不提交）。
> 如果是 `git clone` 拿到的仓库、没有 `.npy`，先跑 `docker compose exec backend python 脚本/embed.py`
> （要下模型、约 27 分钟），再 ingest。

### 端口冲突

compose 占用宿主机 **80 / 3306 / 19530 / 9091 / 8000**。Windows 上 80 常被 IIS 占用、3306 常被本机 MySQL 占用，
前端映射在 `docker-compose.yml` 的 `8080:80`；80 被占用时改这里即可。

`/api/v1/health` 的 `data.milvus.row_count` 必须等于当时库里的条数（当前 **8669**）。
**空库不报错是本项目最大的隐性风险**，所以这个数要盯。

## 本地开发（没有 Docker 也能跑）

### 前端（Mock 模式，不依赖后端）

```bash
cd frontend
pnpm install
pnpm dev          # http://localhost:5173，VITE_USE_MOCK=true
```

Mock 数据来自 `frontend/src/api/mock/fixtures.json`，由
`python 脚本/_export_frontend_fixtures.py` 从**真实 chunks + 语料元数据.xlsx** 生成，
不是手编的假数据。重新生成：改完语料后重跑那条命令。

### 后端（Mock 模式，不依赖 Milvus）

```bash
pip install -r requirements-backend.txt
export RAG_MODE=mock
export DATABASE_URL="sqlite:///./dev.db"
export JWT_SECRET=dev-secret
uvicorn backend.main:app --reload --port 8000
```

Mock 模式下 `/api/v1/health` 会带 `"mode": "mock"`、`milvus.status = "mock"`——
**别拿它当「知识库已就位」的证据**，交付验收必须 `RAG_MODE=real`。

### 真机联调

先起 Milvus 三件套，再起后端：

```bash
docker compose -f docker-compose.milvus.yml up -d    # etcd + minio + milvus
python 脚本/ingest.py --recreate                      # 入库 8669 条
uvicorn backend.main:app --reload --port 8000
cd frontend && pnpm dev                               # .env.development 里改 VITE_USE_MOCK=false
```

## 接口一览

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/v1/chat` | 问答，SSE 流式（`delta* → sources → score → done`，出错为 `error`） |
| POST | `/api/v1/search` | 关键词检索（`total` 为候选数、上限 200） |
| GET | `/api/v1/clause/{clause_id}` | 条文详情（17 个元数据字段） |
| GET | `/api/v1/clause/{clause_id}/related` | 关联条文（同条/同章/引用/相似） |
| GET | `/api/v1/meta/filters` | 筛选字典（**文档级**计数） |
| GET/DELETE | `/api/v1/history` | 问答历史 |
| GET/POST/DELETE | `/api/v1/favorite` | 收藏 |
| GET | `/api/v1/health` | 健康检查（503 也是统一响应包） |
| GET | `/api/v1/graph/stats` | 知识图谱规模（节点/边计数） |
| GET | `/api/v1/graph/neighbors` | 条文 1~2 跳邻居（可按边类型过滤） |
| GET | `/api/v1/graph/subgraph` | 前端子图（上限 300 节点） |
| GET | `/api/v1/version` | 数据版本审计（有效性分类 / 90 天到期预警，可按状态/关键词过滤） |
| GET | `/api/v1/stats` | 使用统计（调用量 / 缓存命中率 / token·成本 / 版本摘要，`days` 可调） |

## 图数据库与图谱预览（可选）

```bash
# Neo4j（profile=graph，不占默认 7 服务）：9,671 节点 / 34,007 边
docker compose --profile graph up -d neo4j
docker compose exec neo4j cypher-shell -u neo4j -p rag_neo4j_pwd \
  -f /var/lib/neo4j/import/load.cypher
# Browser: http://localhost:7474

# 预览图（Pillow 生成，不需要浏览器）
python kg/preview_graph.py     # kg/out/preview/*.png
```
| POST | `/api/v1/auth/register` | 注册（**扩展接口**） |
| POST | `/api/v1/auth/login` | 登录，返回 JWT（**扩展接口**） |

字段名与错误码见 [契约/API.md](契约/API.md)。错误码：`40001` 参数、`40101` 未认证、
`40301` 无权、`40401/40402` 不存在、`40901` 重名、`50001/50002/50003`、`50301` 依赖不可用。

## 认证

- 匿名可用：不带 token 时聊天/检索/详情/收藏/历史都按 `session_id` 走（v1 行为不变）。
- 登录后：收藏与历史按 `user_id` 隔离；查别人的 `session_id` → `40301`。
- token 放 `Authorization: Bearer <token>`，有效期 `JWT_EXPIRE_HOURS`（默认 24h）。
- `APP_ENV=production` 且缺 `JWT_SECRET` 时**启动失败**（不允许随机生成，否则重启即全掉线）。

## 测试

```bash
pip install pytest httpx coverage
pytest                                    # 用 SQLite + Mock 引擎，不需要 Milvus/MySQL
pytest --cov=backend --cov=rag_core --cov-report=term-missing
```

覆盖率口径：不含 `rag_core/retriever.py`（Milvus 分支要真库）与 `mock_engine.py`（测试替身本身），
见 `pyproject.toml`。

## 数据脚本

```bash
python 脚本/pipeline.py --all            # 解析→清洗→切分（159 份 → chunks）
python 脚本/embed.py                     # 向量化（8669 × 1024，约 27 分钟）
python 脚本/ingest.py --recreate         # 建表 + 建索引 + 入库
python 脚本/_verify.py                   # 15 项语料校验
python 脚本/_contract_check.py           # 13 项契约交叉校验
python 脚本/seed_mysql.py --dry-run      # 报数；去掉 --dry-run 则幂等写 knowledge_point
python 脚本/_export_frontend_fixtures.py # 重新生成前端 mock 数据
```

## 常见故障

| 现象 | 原因 / 处理 |
|---|---|
| 浏览器打开 `http://localhost` 报 **ERR_CONNECTION_REFUSED** | 80 端口没有服务。`localhost:80` 只有 `docker compose up`（`start.sh`）起来后由 nginx 占用；开发期前端在 **5173**（`pnpm dev`）、后端在 **8000**（uvicorn）。没装 Docker 时永远打不开 80 |
| `pnpm dev` 起不来 / `pnpm install` 卡住 | `frontend/node_modules` 不存在，先在有网环境 `pnpm install`；本仓库交付时不含 node_modules |
| `health` 返回 503，`milvus.status=down` | Milvus 没起或版本不是 2.5 线；`docker compose ps` 看 milvus 是否 healthy |
| `health` 的 `row_count=0` | 库是空的，跑 `python 脚本/ingest.py --recreate` |
| `health` 的 `mysql.schema=down` | 建表失败，看后端日志；多半是 MySQL 还没初始化完 |
| 登录后立刻 401 | `JWT_SECRET` 每次重启都在变（没配或配成随机），把它写进 `.env` |
| 前端点进 `/history` 报 40402 | 该 `session_id` 还没有问答记录；前端应渲染空态而不是报错 |
| 首次提问卡 30 秒然后超时 | 模型权重没预下载且机器没网；预置 `model_cache` 卷或设 `TRANSFORMERS_OFFLINE=1` |
| `docker compose` 里 nginx 一直 unhealthy | 旧 `nginx.conf` 的 `/` 返回 404；本版已加 `/nginx-health` |
| MinIO 拉不到镜像 | 官方 `minio/minio` 已下架，本版用 `bitnamilegacy/minio`（见 DEPLOY.md §2.1） |

## 文档

- [契约/README.md](契约/README.md) —— 六份契约的索引、冻结清单、待裁决项
- [文档/全流程说明.md](文档/全流程说明.md) —— 从数据源到前端的 12 步
- [文档/前后端补齐整改计划.md](文档/前后端补齐整改计划.md) —— 本轮前后端整改的基线、估时与九条裁决
- [文档/数据来源合规说明.md](文档/数据来源合规说明.md) —— 采集合规与 robots 红线

## GraphRAG（可选）

默认开启，alpha=0.05；50题 top-1 80.9%/MRR 0.894。关闭：$env:ENABLE_GRAPH_RERANK='0'; docker compose up -d backend。详见 [文档/GraphRAG接入说明.md](文档/GraphRAG接入说明.md)。
