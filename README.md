# Knowledge Hub — 团队知识管理平台

> 基于 RAG（检索增强生成）的智能团队知识问答系统

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-green.svg)](https://fastapi.tiangolo.com)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Knowledge Hub 是一个面向团队的知识管理平台，结合大语言模型（LLM）和向量检索技术，让团队成员能够用自然语言搜索和问答知识库中的内容。

---

## 🏗 系统架构

```
                         ┌──────────────────┐
                         │   Nginx (:80)    │  反向代理 / 限流
                         └────────┬─────────┘
                                  │
                         ┌────────▼─────────┐
                         │  FastAPI (:8000) │  API 入口 + lifespan
                         └───┬──┬──┬──┬─────┘
                             │  │  │  │
            ┌────────────────┼──┼──┼──┼──────────────────┐
            │                │  │  │  │                   │
     ┌──────▼──────┐  ┌──────▼──▼──▼──▼──────┐  ┌───────▼───────┐
     │   Routers    │  │     Services        │  │  Cross-cutting │
     │  (HTTP API)  │  │  (Business Logic)   │  │   Concerns     │
     └──────┬───────┘  └────────┬────────────┘  └───────┬───────┘
            │                   │                       │
     schemas/            repositories/            tools/tool_registry
     (Pydantic V2)       (Data Access)           memory/conversation
                            │                       knowledge/
                     ┌───────┼───────┐              evaluation/
                     │       │       │              monitor/
                MongoDB  ChromaDB  Redis         processing/
```

### 核心模块

| 模块 | 职责 |
|------|------|
| `api/` | FastAPI 应用入口、lifespan 管理、全局异常处理 |
| `routers/` | REST API 端点（Workspace/Collection/Document/Chat/Search） |
| `services/` | 业务逻辑层：权限校验、状态机、RAG 编排 |
| `repositories/` | 数据访问层：MongoDB/ChromaDB CRUD |
| `schemas/` | Pydantic V2 数据模型 |
| `core/` | 查询意图分析（LLM+Embedding+Pattern 三路融合） |
| `tools/` | 内部工具调用框架（查询改写/并行召回/重排/熔断/缓存） |
| `memory/` | 双层对话记忆（Redis 工作记忆 + ChromaDB 情景记忆） |
| `knowledge/` | ChromaDB RAG 知识库 |
| `processing/` | 文档处理流水线（解析→清洗→元数据→切片→入库） |
| `evaluation/` | 端到端评测框架（意图识别 + LLM-as-Judge + 回归检测） |
| `monitor/` | 性能监控（实时采集 + Z-score 异常检测 + Prometheus） |

### 对话流程（RAG 问答链路）

```
用户提问
  │
  ├──► 双层上下文检索
  │     ├── Redis 工作记忆（当前会话最近 20 条消息）
  │     └── ChromaDB 情景记忆（跨会话语义相似历史）
  │
  ├──► RAG 知识检索（ToolRegistry）
  │     ├── 查询改写 → LLM 生成 3 个角度子查询
  │     ├── 并行召回 → ChromaDB 向量检索 ‖ BM25 关键词检索
  │     ├── RRF 融合 → 加权归并两组结果
  │     └── 重排序  → Cross-Encoder 精排 Top-K
  │
  ├──► LLM 生成（Anthropic Claude / DeepSeek 兼容 API）
  │     └── 超时重试（60s 超时 + 指数退避 ×3）
  │
  └──► 记忆写入
        ├── 工作记忆追加（超阈值自动 LLM 摘要压缩）
        └── 历史记忆持久化到 ChromaDB
```

---

## 🚀 快速开始

### 前置条件

- **Python 3.11+**
- **Docker & Docker Compose**（用于运行 MongoDB、Redis、ChromaDB、Prometheus）
- **MongoDB**（Compose 已包含，也可改用外部实例或 Atlas）
- **Anthropic API Key**（或兼容 API，如 DeepSeek）

### 1. 克隆项目

```bash
git clone <repo-url> && cd EchoMind
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env，填入 ANTHROPIC_API_KEY 和 MongoDB 连接信息
```

关键环境变量：

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `ANTHROPIC_API_KEY` | LLM API 密钥 | **必填** |
| `ANTHROPIC_MODEL` | 模型名称 | `claude-3-5-sonnet-20241022` |
| `ANTHROPIC_BASE_URL` | API 地址（兼容 DeepSeek 等） | 官方 API |
| `MONGODB_URL` | MongoDB 连接串 | `mongodb://localhost:27017` |
| `MONGODB_DB` | MongoDB 数据库名 | `knowledge_hub` |
| `REDIS_URL` | Redis 连接串 | `redis://:echomind123@localhost:6379/0` |
| `CHROMA_HOST` | ChromaDB 主机 | `chromadb` |
| `API_PORT` | 服务端口 | `8000` |
| `API_ACCESS_KEY` | 根路径写入/LLM 接口访问密钥 | **生产必填** |
| `EMBEDDING_MODEL` | 本地向量模型 | `sentence-transformers/all-MiniLM-L6-v2` |
| `RERANK_MODEL` | Cross-Encoder 重排模型 | `cross-encoder/ms-marco-MiniLM-L-6-v2` |
| `PROMETHEUS_PORT` | 监控指标端口 | `0`（禁用） |
| `LOG_LEVEL` | 日志级别 | `INFO` |

### 3. 启动基础设施

```bash
# 启动 MongoDB + Redis + ChromaDB + Prometheus
docker compose up -d mongo redis chromadb prometheus

# 如果不需要 Prometheus
docker compose up -d mongo redis chromadb
```

### 4. 安装依赖

```bash
# 创建虚拟环境
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

# 安装依赖
pip install -e ".[dev]"
```

### 5. 启动服务

```bash
# 开发模式（热重载）
python api/main.py

# 生产模式
uvicorn api.main:app --host 0.0.0.0 --port 8000

# 交互式 CLI 模式
python api/main.py --cli
```

### 6. Docker 一键部署

```bash
# 完整部署（含 Nginx 反向代理）
docker compose up -d

# 查看日志
docker compose logs -f echomind

# 存活检查（只检查进程）
curl http://localhost:8000/live
# 就绪检查（MongoDB、Redis、ChromaDB、AI 服务）
curl http://localhost:8000/ready
curl http://localhost/health        # 兼容入口，语义与 /ready 相同
```

---

## 📡 API 参考

### 核心端点（`api/main.py` 内联注册）

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/live` | 进程存活检查 |
| `GET` | `/ready`、`/health` | 依赖就绪检查；依赖异常时返回 503 |
| `POST` | `/conversation` | 主对话接口（RAG + 记忆） |
| `POST` | `/chat` | ⚠️ 已废弃，请用 `/conversation` |
| `POST` | `/search` | 独立知识检索 |
| `GET` | `/monitor` | 监控摘要 |
| `GET` | `/metrics` | Prometheus 指标 |
| `POST` | `/knowledge/add` | 批量导入文档 |
| `POST` | `/knowledge/upload` | 文件上传导入 |
| `GET` | `/knowledge/stats` | 知识库统计 |
| `POST` | `/eval/run` | 运行评测 |

### REST API（`routers/` 模块，已在主应用注册）

开发环境通过 `X-User-ID` 请求头传递用户标识；生产部署前应替换为 JWT/OIDC 认证。

根路径下会调用 LLM 或修改全局知识库的接口还需要访问保护：生产环境必须配置并传递 `API_ACCESS_KEY`（请求头 `X-API-Key`）；开发环境未配置该密钥时必须显式传递 `X-User-ID`。

| 前缀 | 说明 |
|------|------|
| `/api/v1/workspaces` | 工作空间 CRUD + 成员管理 |
| `/api/v1/collections` | 知识集合 CRUD + 移动 |
| `/api/v1/documents` | 文档 CRUD + 状态管理 |
| `/api/v1/chat` | RAG 问答 |
| `/api/v1/chat/stream` | 流式 RAG 问答（SSE） |
| `/api/v1/search` | 混合检索 |

### 对话请求示例

```bash
# 基本对话
curl -X POST http://localhost:8000/conversation \
  -H "Content-Type: application/json" \
  -H "X-API-Key: $API_ACCESS_KEY" \
  -H "X-User-ID: user123" \
  -d '{"message": "退款政策是什么？", "user_id": "user123"}'

# 响应示例
{
  "conv_id": "550e8400-e29b-41d4-a716-446655440000",
  "response": "根据知识库，用户在购买后 7 天内可以申请无理由退款...",
  "latency_ms": 1234.5,
  "knowledge_used": true
}
```

### 知识库导入

```bash
# JSON 批量导入
curl -X POST http://localhost:8000/knowledge/add \
  -H "Content-Type: application/json" \
  -d '{"documents": [{"title": "部署指南", "content": "..."}]}'

# 文件上传（支持 .txt / .md / .json）
curl -X POST http://localhost:8000/knowledge/upload \
  -F "file=@deployment.md"
```

---

## 🧪 测试

```bash
# 运行全部测试
python -m pytest tests/ -v

# 按模块运行
python -m pytest tests/test_workspace.py -v
python -m pytest tests/test_hybrid_search.py -v

# 覆盖率报告
python -m pytest tests/ --cov=. --cov-report=html
```

---

## 📊 监控

### Prometheus 指标

设置 `PROMETHEUS_PORT=9091` 后，访问 `http://localhost:9091/metrics` 可获取：

- `ai_service_success_rate` — AI Service 成功率
- `ai_service_latency_ms` — AI Service 延迟分布
- `tool_success_rate` — 工具调用成功率
- `requests_total` — 总请求计数

### 监控面板

```bash
# 实时摘要
curl http://localhost:8000/monitor

# 响应
{
  "ai_service_stats": { "success_rate": 0.95, "avg_ms": 1234 },
  "tool_stats": { "knowledge_search": { "success_rate": 1.0 } },
  "active_alerts": [],
  "suggestions": []
}
```

---

## 🔧 技术栈

| 组件 | 技术 | 用途 |
|------|------|------|
| Web 框架 | FastAPI 0.115+ | 异步 API 服务 |
| 大语言模型 | Anthropic Claude / DeepSeek | 问答生成、查询改写、评测 |
| 向量数据库 | ChromaDB 0.5+ | 知识库 + 情景记忆 |
| 缓存 | Redis 7 | 工作记忆（会话上下文） |
| 文档数据库 | MongoDB (Motor) | 业务数据持久化 |
| 嵌入模型 | SentenceTransformers | 文本向量化 |
| 重排序 | Cross-Encoder (ms-marco) | 检索结果精排 |
| 监控 | Prometheus | 指标采集与告警 |
| 反向代理 | Nginx | 负载均衡 + 限流 |

---

## 🤖 异步优化亮点

本项目对 CPU 密集型操作（模型推理、向量检索）进行了全面的异步优化：

### 线程池卸载（`asyncio.to_thread`）

| 模块 | 操作 | 优化 |
|------|------|------|
| `EmbeddingService` | `model.encode()` | → `asyncio.to_thread` |
| `RerankService` | `CrossEncoder.predict()` | → `asyncio.to_thread` |
| `KeywordSearch` | BM25 评分循环 | → `asyncio.to_thread` |
| `KnowledgeCenter` | ChromaDB `query()` / `add()` | → `asyncio.to_thread` |
| `ConversationContext` | ChromaDB 读写 | → `asyncio.to_thread` |

### 并行化

| 模块 | 优化 |
|------|------|
| `HybridRetrieval` | 向量检索 ‖ 关键词检索 → `asyncio.gather` 并行 |
| `QueryAnalyzer` | LLM 分析 ‖ Embedding 分析 → `asyncio.create_task` 并行 |
| `ToolRegistry` | N 个子查询并行召回 → `asyncio.gather` |

### 集中化依赖注入

`core/dependencies.py` 提供统一的 `AppContainer`，所有路由和服务共享同一套实例，消除重复初始化。

---

## 📁 项目结构

```
EchoMind/
├── api/
│   ├── main.py              # FastAPI 入口、lifespan、核心路由
│   └── exceptions.py        # 全局异常定义与处理
├── core/
│   ├── dependencies.py      # 集中化 DI 容器
│   ├── logging_config.py    # 日志配置
│   └── query_analyzer.py    # 三路意图分析
├── services/
│   ├── ai_service.py        # 统一 LLM 调用（chat/stream/summarize）
│   ├── embedding_service.py # 文本向量化（线程池异步）
│   ├── hybrid_retrieval.py  # 混合检索（向量+关键词并行）
│   ├── keyword_search.py    # BM25 关键词检索（线程池异步）
│   ├── rerank_service.py    # Cross-Encoder 重排序（线程池异步）
│   ├── context_builder.py   # Token 预算感知的上下文组装
│   ├── prompt_builder.py    # System/User Prompt 拼装
│   ├── knowledge_qa_service.py # 完整 RAG 问答编排
│   ├── workspace_service.py # 工作空间业务逻辑
│   ├── collection_service.py # 知识集合业务逻辑
│   ├── document_service.py  # 文档业务逻辑 + 状态机
│   ├── processing_service.py # 文档处理编排
│   └── _permissions.py      # 共享权限检查
├── repositories/            # 数据访问层
│   ├── workspace_repository.py
│   ├── member_repository.py
│   ├── document_repository.py
│   ├── collection_repository.py
│   ├── chunk_repository.py
│   └── vector_repository.py
├── routers/                 # REST API 端点
│   ├── chat_router.py
│   ├── search_router.py
│   ├── workspace_router.py
│   ├── collection_router.py
│   ├── document_router.py
│   ├── processing_router.py
│   └── _common.py
├── schemas/                 # Pydantic V2 模型
├── processing/              # 文档处理流水线
│   ├── parser/              # .md/.txt/.docx/.pdf 解析器
│   ├── cleaner/             # 文本清洗
│   ├── splitter/            # 递归/Fixed/Sentence/Markdown 切片
│   ├── extractor/           # 元数据提取
│   └── pipeline/            # 流水线编排
├── memory/
│   └── conversation_context.py  # 双层记忆管理
├── knowledge/
│   └── knowledge_center.py      # ChromaDB RAG 知识库
├── tools/
│   └── tool_registry.py         # MCP 工具框架
├── evaluation/
│   └── evaluator.py             # 端到端评测
├── monitor/
│   └── performance_monitor.py   # 性能监控 + Prometheus
├── tests/                       # 测试套件
├── config/
│   ├── prometheus.yml
│   └── nginx/nginx.conf
├── data/
│   ├── demo_docs/          # 示例文档
│   └── eval/               # 评测基线
├── docker-compose.yml      # 服务编排
├── Dockerfile              # 多阶段构建
├── pyproject.toml          # 项目元数据
├── requirements.txt        # 依赖清单
└── README.md               # 本文档
```

---

## 🧠 核心设计模式

### 1. 查询改写 → 并行召回 → 重排

单一查询往往只能召回某个角度的文档。ToolRegistry 将用户查询改写成多个角度的子查询，并行检索后合并去重，再用 LLM 重排序，显著提升召回率和准确性。

### 2. 双层记忆架构

- **工作记忆**（Redis）：当前会话最近消息，毫秒级读写，24h TTL
- **情景记忆**（ChromaDB）：跨会话历史对话，语义相似度检索
- **自动压缩**：工作记忆超过 15 条时触发 LLM 摘要，避免上下文爆炸

### 3. 熔断器 + 降级

工具连续失败超阈值时自动熔断（CLOSED → OPEN → HALF_OPEN），防止雪崩。每个工具支持可选的 fallback handler，降级时返回有意义的兜底结果。

### 4. LLM-as-Judge 评测

用 LLM 从相关性、准确性、完整性、有用性 4 个维度对回复自动评分，支持回归检测（与历史基线对比），发现性能退化即时告警。

---

## 📝 开发指南

### 添加新的文档类型解析器

1. 在 `processing/parser/__init__.py` 中创建新 Parser 类（继承 `DocumentParser` 接口）
2. 在 `DocumentParser.parse()` 的工厂方法中注册 MIME 类型映射
3. 添加测试到 `tests/test_processing.py`

### 添加新的检索策略

1. 在 `services/` 中创建新的检索服务类
2. 在 `HybridRetrieval` 的 `search()` 方法中添加新的检索分支
3. 更新 RRF 融合权重

### 添加新的 API 路由

1. 在 `routers/` 中创建新的 Router 文件
2. 在 `api/main.py` 的 lifespan 中注册：`app.include_router(router)`
3. 添加测试文件到 `tests/`
