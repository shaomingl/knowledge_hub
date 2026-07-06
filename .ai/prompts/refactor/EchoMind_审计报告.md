# EchoMind 项目全面审计报告

> **审计日期：** 2026-07-06
> **审计范围：** 全部源码、配置、基础设施
> **审计目标：** 为重构为 Knowledge Hub（团队知识管理平台）提供依据

---

## 一、项目总体介绍

### 当前定位

EchoMind v2.0 是一款**基于大语言模型的智能客服系统**。它通过 Anthropic Claude API 驱动多 Agent 协作，实现意图识别 → Agent 路由 → RAG 知识检索 → 回复生成的完整对话链路。

### 当前技术栈（实际）

| 层次 | 技术 | 用途 |
|------|------|------|
| Web 框架 | **FastAPI** (Python 3.12) | HTTP API 服务 |
| LLM | **Anthropic Claude** (claude-3-5-sonnet) | 意图识别、Agent 对话、评测打分、查询改写、重排、摘要、画像提炼 |
| 缓存/工作记忆 | **Redis** | 会话工作记忆，24h TTL |
| 向量数据库 | **ChromaDB** | 知识库 RAG + 情景记忆 + 用户画像 |
| 监控 | **Prometheus** | 指标采集与暴露 |
| 容器化 | **Docker** + docker-compose | 多服务编排 |
| 反向代理 | **Nginx** | 入口流量管理 |

> ⚠️ **重要发现：** 审计模板中描述的"Spring Boot + Vue3 + MyBatis Plus + RabbitMQ + MySQL"与实际项目**完全不符**。本项目是 **纯 Python/FastAPI 后端**，无前端代码、无关系型数据库、无消息队列。这意味着重构目标需要重新评估。

### 当前业务流程

```
用户消息 → FastAPI /chat
  → MemoryManager.get_context()        # 三级记忆融合
  → _build_knowledge_context()         # RAG 知识检索（条件触发）
  → IntentRecognizer.recognize()       # 三路融合意图识别
  → AgentOrchestrator.run()            # Agent 路由 + 执行
  → Agent.handle() → LLM 调用         # 生成回复
  → MemoryManager.add_message()        # 写回工作记忆
  → MemoryManager.update_profile()     # 异步更新用户画像
  → 返回 ChatResponse
```

### 当前主要能力

1. **多 Agent 协作**：通用客服 / 技术支持 / 账单服务 / 升级转人工，4 类 Agent
2. **三路融合意图识别**：LLM 语义（70%）+ Embedding 相似度（20%）+ 关键词模式（10%）
3. **RAG 知识检索**：ChromaDB 向量检索 + 查询改写 + 并行召回 + LLM 重排
4. **三级记忆架构**：工作记忆（Redis）+ 情景记忆（ChromaDB）+ 用户画像（ChromaDB）
5. **在线监控闭环**：性能采集 → 异常检测 → 告警 → 路由权重反馈
6. **LLM-as-Judge 评测**：意图识别准确率 + 对话质量四维评分 + 回归检测
7. **知识库管理**：文档导入、自动切片、向量化、语义搜索

---

## 二、项目目录分析

```
EchoMind/
├── agents/                    # Agent 编排模块
│   └── agent_orchestrator.py  # Agent 定义 + 路由编排器 (397行)
│
├── api/                       # API 入口模块
│   └── main.py                # FastAPI 应用 + 9个端点 + CLI模式 (574行)
│
├── core/                      # 核心能力模块
│   └── intent_recognizer.py   # 三路融合意图识别引擎 (399行)
│
├── memory/                    # 记忆管理模块
│   └── conversation_memory.py # 三级记忆架构管理器 (402行)
│
├── mcp/                       # 工具与知识库模块
│   ├── tool_manager.py        # MCP 工具框架 + 检索优化 (426行)
│   └── knowledge_base.py      # ChromaDB RAG 知识库 (243行)
│
├── evaluation/                # 评测模块
│   └── evaluator.py           # LLM-as-Judge 端到端评测 (497行)
│
├── monitor/                   # 监控模块
│   ├── __init__.py            # 空文件（包标记）
│   └── performance_monitor.py # 在线性能监控 + Prometheus (318行)
│
├── tools/                     # ⚠️ 空目录 — 无任何文件
│
├── config/                    # 基础设施配置
│   ├── prometheus.yml         # Prometheus 抓取配置
│   ├── nginx/nginx.conf       # Nginx 反向代理配置
│   ├── grafana/               # Grafana 仪表板与数据源
│   └── alerts/                # Prometheus 告警规则
│
├── data/                      # 数据存储
│   ├── chroma/                # ChromaDB 持久化文件
│   ├── demo_docs/             # 示例知识库文档
│   └── eval/baseline.json     # 评测基线数据
│
├── logs/                      # 日志目录（空）
├── .ai/prompts/               # AI 协作 prompt 模板
├── .claude/skills/            # Claude Code 技能定义（16个）
├── Dockerfile                 # 多阶段 Docker 构建
├── docker-compose.yml         # 6 服务编排
├── requirements.txt           # Python 依赖（10个包）
└── .env.example               # 环境变量模板
```

### 模块依赖关系

```
api/main.py ────────────────────────────────────────────
    │           │           │           │        │
    ▼           ▼           ▼           ▼        ▼
agents/     memory/      mcp/        monitor/  evaluation/
    │           │           │           │        │
    ▼           ▼           ▼           ▼        ▼
core/      Redis+      ChromaDB    Prometheus  Anthropic
         ChromaDB                             API
```

### 核心模块判定

| 模块 | 核心？ | 理由 |
|------|--------|------|
| `api/main.py` | ✅ 核心 | 系统唯一入口，所有请求的路由和组装点 |
| `agents/agent_orchestrator.py` | ✅ 核心 | Agent 路由与执行引擎 |
| `core/intent_recognizer.py` | ✅ 核心 | 意图识别是 Agent 路由的前置依赖 |
| `memory/conversation_memory.py` | ✅ 核心 | 多轮对话的上下文基础 |
| `mcp/tool_manager.py` | ✅ 核心 | RAG 工具框架和检索优化 |
| `mcp/knowledge_base.py` | ✅ 核心 | 知识库存储与检索 |
| `evaluation/evaluator.py` | ⚠️ 非核心 | 离线评测，移除不影响主链路 |
| `monitor/performance_monitor.py` | ⚠️ 非核心 | 在线监控，移除后系统仍可运行 |
| `tools/` | ❌ 空目录 | 无任何代码 |

---

## 三、业务流程分析

### 主对话链路 Mermaid

```mermaid
sequenceDiagram
    participant User as 用户
    participant API as FastAPI /chat
    participant MM as MemoryManager
    participant KB as KnowledgeBase
    participant TM as MCPToolManager
    participant IR as IntentRecognizer
    participant AO as AgentOrchestrator
    participant Agent as BaseAgent
    participant LLM as Claude API
    participant Mon as PerformanceMonitor

    User->>API: POST /chat {message, user_id, conv_id}
    API->>MM: get_context(user_id, conv_id, query)
    MM->>MM: 读取工作记忆 (Redis)
    MM->>MM: 语义检索情景记忆 (ChromaDB)
    MM->>MM: 读取用户画像 (ChromaDB)
    MM-->>API: MemoryContext

    API->>API: _should_use_knowledge(message)
    alt 业务相关查询
        API->>TM: search_with_rewrite("knowledge_search", query)
        TM->>TM: rewrite_query() → LLM 多角度改写
        TM->>KB: parallel recall (多查询并行)
        KB->>KB: ChromaDB 向量检索
        TM->>TM: merge + dedup
        TM->>TM: _rerank() → LLM 重排序
        TM-->>API: Top-K 知识片段
    end

    API->>AO: run(Request{message, context, history})
    AO->>IR: recognize(message, history)
    IR->>LLM: LLM 语义识别 (并行)
    IR->>LLM: Embedding 相似度 (并行)
    IR->>IR: 关键词模式匹配
    IR->>IR: 加权投票 (70%+20%+10%)
    IR-->>AO: IntentResult

    AO->>AO: _collaboration_targets()
    alt 多域复合问题
        AO->>Agent: run_parallel() 多 Agent 并发
    else 单域问题
        AO->>AO: _route(intent, urgency)
        AO->>AO: _best_agent(agent_type)
        AO->>Agent: handle(Request)
        Agent->>LLM: messages.create(system_prompt, context, message)
        LLM-->>Agent: 回复文本
        Agent-->>AO: AgentResponse
    end

    AO->>AO: _needs_escalation()
    AO-->>API: OrchestratorResult

    API->>MM: add_message(user/assistant)
    API->>MM: update_profile() (异步后台)
    API->>Mon: (指标由 Monitor 定时拉取)
    API-->>User: ChatResponse
```

### 闭环监控链路

```mermaid
flowchart LR
    AO[AgentOrchestrator] -->|get_stats| Mon[PerformanceMonitor]
    TM[MCPToolManager] -->|get_stats| Mon
    Mon -->|Z-score 异常检测| Detector[AnomalyDetector]
    Mon -->|阈值检查| Alerts[告警列表]
    Mon -->|计算路由惩罚| Penalty[路由惩罚分数]
    Penalty -->|update_routing_penalties| AO
    Mon -->|生成建议| Suggestions[优化建议]
    Mon -->|暴露指标| Prometheus
    Alerts -->|Webhook| External[外部系统]
```

---

## 四、模块分析

### 4.1 api/main.py

| 维度 | 说明 |
|------|------|
| **作用** | FastAPI 应用入口，组装所有模块，暴露 9 个 REST 端点 |
| **输入** | HTTP 请求 (ChatRequest, BatchDocInput, EvalRunInput 等) |
| **输出** | JSON 响应 (ChatResponse, 评测报告, 监控摘要等) |
| **依赖** | 全部 6 个核心模块 + FastAPI + Pydantic + Prometheus |
| **是否适合保留** | ⚠️ **需要大幅改造** — 客服语义过重（/chat, Agent路由, 升级转人工等），需要重新设计 API |

### 4.2 agents/agent_orchestrator.py

| 维度 | 说明 |
|------|------|
| **作用** | 多 Agent 编排：意图→路由→执行→升级检测 |
| **输入** | Request (message, context, history, user_id, conv_id) |
| **输出** | OrchestratorResult (response, agent_type, intent, escalated) |
| **依赖** | core.intent_recognizer + Anthropic API |
| **是否适合保留** | ⚠️ **需要重构** — Agent 体系面向客服（General/Technical/Billing/Escalation），需改造为知识管理 Agent |

### 4.3 core/intent_recognizer.py

| 维度 | 说明 |
|------|------|
| **作用** | 三路融合意图识别（LLM + Embedding + Pattern） |
| **输入** | 用户消息 + 对话历史 |
| **输出** | IntentResult (intent, confidence, urgency, entities, reasoning) |
| **依赖** | Anthropic API (messages + embeddings) |
| **是否适合保留** | ✅ **可以保留** — 意图分类是通用能力，需重新定义意图类别 |

### 4.4 memory/conversation_memory.py

| 维度 | 说明 |
|------|------|
| **作用** | 三级记忆管理（工作记忆 + 情景记忆 + 用户画像） |
| **输入** | user_id, conv_id, role, content, query |
| **输出** | MemoryContext (recent_messages, relevant_history, user_profile, summary) |
| **依赖** | Redis + ChromaDB + Anthropic API (LLM 摘要 + 画像提炼) |
| **是否适合保留** | ✅ **可以保留** — 记忆管理是知识管理平台的通用基础能力 |

### 4.5 mcp/tool_manager.py

| 维度 | 说明 |
|------|------|
| **作用** | MCP 风格工具框架：注册/调用/缓存/熔断/查询改写/重排 |
| **输入** | tool_name, params, context |
| **输出** | ToolResult (success, data, cached, reranked, latency_ms) |
| **依赖** | Anthropic API (查询改写 + 重排) |
| **是否适合保留** | ✅ **高度可复用** — 工具框架完全通用，是重构后最有价值的模块 |

### 4.6 mcp/knowledge_base.py

| 维度 | 说明 |
|------|------|
| **作用** | ChromaDB RAG 知识库：文档导入、自动切片、向量检索 |
| **输入** | 文档 (title + content) / 查询 (query + top_k) |
| **输出** | 检索结果列表 [{title, content, score, chunk}] |
| **依赖** | ChromaDB（内置 all-MiniLM-L6-v2 embedding） |
| **是否适合保留** | ✅ **核心保留** — 这是 Knowledge Hub 的基础 |

### 4.7 evaluation/evaluator.py

| 维度 | 说明 |
|------|------|
| **作用** | 端到端评测：意图识别指标 + LLM-as-Judge 对话质量四维评分 + 回归检测 |
| **输入** | 意图测试用例 + 对话测试用例 |
| **输出** | EvalReport (pass_rate, avg_scores, regressions, recommendations) |
| **依赖** | Anthropic API + AgentOrchestrator + IntentRecognizer |
| **是否适合保留** | ⚠️ **可保留但需适配** — 评测框架本身通用，但测试用例和评分 prompt 需要重写 |

### 4.8 monitor/performance_monitor.py

| 维度 | 说明 |
|------|------|
| **作用** | 在线监控：指标采集、Z-score 异常检测、阈值告警、路由反馈 |
| **输入** | AgentOrchestrator.get_stats() + MCPToolManager.get_stats() |
| **输出** | 告警 + 优化建议 + 路由惩罚分数 |
| **依赖** | Prometheus + httpx (webhook) |
| **是否适合保留** | ⚠️ **可保留** — 监控框架通用，但需适配新的监控对象 |

---

## 五、数据库分析

> ⚠️ **本项目无传统关系型数据库。** 审计模板假设的 MySQL + MyBatis Plus 不存在。

### 实际数据存储

| 存储 | 技术 | 作用 | 是否需要保留 |
|------|------|------|------------|
| 工作记忆 | Redis (key: `wm:{user_id}:{conv_id}`) | 当前会话最近 N 条消息，TTL 24h | ✅ 保留 |
| 会话摘要 | Redis (key: `summary:{user_id}:{conv_id}`) | LLM 压缩后的对话摘要 | ✅ 保留 |
| 情景记忆 | ChromaDB Collection: `episodic` | 压缩后的历史对话片段，支持语义检索 | ✅ 保留 |
| 用户画像 | ChromaDB Collection: `user_profile` | LLM 提炼的用户偏好和实体 | ⚠️ Knowledge Hub 场景下可能不需要 |
| 知识库 | ChromaDB Collection: `knowledge_base` | RAG 文档切片，默认 6 篇客服 FAQ | ✅ 保留（核心） |
| 评测基线 | JSON 文件 (`data/eval/baseline.json`) | 评测历史快照 | ✅ 保留 |

### ChromaDB Collection 关系

```
knowledge_base (文档知识) ──独立── 用于 RAG 检索
episodic (情景记忆)     ──关联── user_id (按用户过滤)
user_profile (用户画像)  ──关联── user_id (按用户过滤)
```

---

## 六、API 分析

### 现有接口清单（9个）

| # | 方法 | 路径 | 主要功能 | 是否保留 |
|---|------|------|----------|----------|
| 1 | GET | `/health` | 健康检查 + Agent 统计 | ✅ 保留 |
| 2 | POST | `/chat` | **核心对话接口**（含 RAG + Agent 路由） | ⚠️ 重构为知识问答 |
| 3 | GET | `/monitor` | 实时监控摘要 | ✅ 保留 |
| 4 | GET | `/metrics` | Prometheus 指标 | ✅ 保留 |
| 5 | POST | `/search` | RAG 检索优化演示 | ⚠️ 合并或改造 |
| 6 | POST | `/knowledge/add` | 批量文档导入 | ✅ 保留 |
| 7 | POST | `/knowledge/upload` | 文件上传导入 | ✅ 保留 |
| 8 | GET | `/knowledge/stats` | 知识库统计 | ✅ 保留 |
| 9 | POST | `/eval/run` | 评测执行 | ⚠️ 适配新场景 |

### 分析结论

- **客服相关接口**：`/chat` 的核心逻辑（Agent 路由 + 升级检测）需要改造
- **知识管理接口**：`/knowledge/*` 3个接口可以直接复用
- **基础设施接口**：`/health`、`/monitor`、`/metrics` 可以直接复用
- **缺失接口**：无用户认证、无团队空间管理、无文档 CRUD（仅批量导入）、无搜索历史

---

## 七、RAG 分析

### 7.1 整体调用链路

```
用户查询
  │
  ├─ _should_use_knowledge()          # 过滤纯问候
  │
  ├─ MCPToolManager.search_with_rewrite()
  │   │
  │   ├─ rewrite_query()              # LLM 查询改写 (1→N)
  │   │
  │   ├─ asyncio.gather(              # 并行召回
  │   │     call("knowledge_search", sub_query_i)
  │   │   )
  │   │   └─ KnowledgeBase.search()
  │   │       └─ ChromaDB collection.query()
  │   │           └─ all-MiniLM-L6-v2 embedding (内置)
  │   │
  │   ├─ merge + MD5 dedup           # 去重
  │   │
  │   └─ _rerank()                    # LLM 重排序 (score 0-10)
  │
  └─ 格式化 → Agent context
```

### 7.2 分项分析

| 环节 | 实现 | 评价 |
|------|------|------|
| **Chunk** | 500 字符固定切片，按句子边界分割 | ⚠️ 简单有效但缺少语义切片、重叠窗口、元数据过滤 |
| **Embedding** | ChromaDB 内置 all-MiniLM-L6-v2 (ONNX) | ✅ 无外部依赖，384维，轻量高效 |
| **VectorDB** | ChromaDB (独立服务或本地嵌入式) | ✅ 支持两种模式，有健康检查和优雅降级 |
| **Retriever** | 查询改写 + 并行召回 + 去重 + LLM 重排 | ✅ 检索优化的最佳实践组合 |
| **Prompt** | 知识上下文以结构化文本注入 Agent | ⚠️ 格式固定，缺少模板化和引用标注 |
| **Memory** | 三级记忆融合到 Agent context | ✅ 工作记忆+情景记忆+画像，设计精巧 |
| **LLM** | Anthropic Claude (可切换为 DeepSeek 兼容 API) | ✅ 模型可替换，支持自定义 base_url |

### 7.3 RAG 亮点

1. **查询改写**：LLM 将单一查询扩展为多角度子查询，有效提升召回率
2. **并行召回**：多子查询并发执行，不增加用户感知延迟
3. **LLM 重排**：用更强的模型对召回结果重新排序，提升精确率
4. **熔断降级**：CircuitBreaker + Fallback 保证高可用
5. **TTL 缓存**：5分钟缓存避免重复检索
6. **内置 Embedding**：ChromaDB 本地 ONNX 模型，不依赖外部 API

### 7.4 RAG 不足

1. **切片策略单一**：仅按固定长度+句子边界，缺少语义切片、递归切片、滑动窗口
2. **无混合检索**：纯向量检索，缺少 BM25/关键词的混合检索能力
3. **无引用溯源**：检索结果注入 prompt 时未标注来源，无法追溯
4. **无元数据过滤**：缺少按文档类型、标签、时间范围等过滤的能力
5. **Embedding 不可替换**：与 ChromaDB 内置模型强绑定

---

## 八、项目优点

1. **架构清晰简洁**：仅 ~3000 行业务代码，模块边界明确，依赖方向合理（api → agents/core/memory/mcp）
2. **三路融合意图识别**：LLM 语义 + Embedding 相似度 + 关键词模式，加权投票，鲁棒性强
3. **查询改写 + 并行召回 + LLM 重排**：RAG 检索优化的完整实践，有效提升召回率和精确率
4. **三级记忆架构**：模拟人类记忆机制，工作记忆/情景记忆/用户画像分层管理，自动压缩防爆炸
5. **闭环监控反馈**：Monitor → Orchestrator 路由惩罚动态调整，实现性能自愈
6. **LLM-as-Judge 评测**：四维质量评分（相关性/准确性/完整性/有用性）+ 回归检测，无外部依赖
7. **全面降级策略**：Redis → 内存字典、ChromaDB HTTP → PersistentClient、Embedding API → 本地 n-gram、Tool 失败 → Fallback
8. **轻量 Docker 镜像**：多阶段构建，从 3.5GB 优化至 ~500MB
9. **模型可替换**：支持 Anthropic 原生 API 和 DeepSeek 等兼容 API（ANTHROPIC_BASE_URL）
10. **完善的可靠性模式**：CircuitBreaker 熔断、TTL 缓存、超时控制、并发安全
11. **Unicode 安全处理**：全局 `_clean_text` / `_safe_text` 防止代理字符导致编码崩溃
12. **在线学习能力**：IntentRecognizer.learn() 支持意图识别模型持续改进

---

## 九、项目问题

### 业务层面

1. **无用户认证系统**：API 完全开放，`user_id` 由客户端随意传入，无 JWT/OAuth 等认证机制（尽管 .env.example 中定义了 JWT_SECRET_KEY，但代码中未使用）
2. **无权限控制**：所有用户共享同一知识库和记忆空间，无法做团队隔离
3. **客服语义固化**：整个系统从 prompt 到 Agent 定义到知识库默认文档，全部是客服场景
4. **无多租户/团队概念**：Knowledge Hub 场景下的核心需求（团队空间、权限、协作）完全缺失

### 架构层面

5. **单体 API 文件**：`api/main.py` 574 行包含所有端点、模型、生命周期管理，缺乏路由拆分
6. **全局状态依赖**：5 个模块级全局变量（`_orchestrator` 等），测试和扩展困难
7. **无依赖注入**：所有模块在 lifespan 中手动构建和装配，无 IoC 容器
8. **无数据库抽象层**：ChromaDB 和 Redis 直接操作，无 Repository 模式
9. **配置分散**：环境变量在多个文件中分别读取，无统一的配置管理
10. **无异步任务队列**：后台任务（如 `update_profile`）用 `asyncio.create_task` 直接创建，无重试/持久化/监控

### 命名层面

11. **MCP 命名误导**：`mcp/` 模块并非 MCP 协议实现，而是自定义工具框架，容易造成误解
12. **`tools/` 空目录**：存在但完全为空，增加困惑
13. **中英文混杂**：prompt 用中文、代码注释用中文、日志用中文，国际化困难
14. **`OrcReq` vs `Request`**：`evaluation/evaluator.py` 中将 `Request` 重命名为 `OrcReq`，不必要

### 模块层面

15. **缺少 `__init__.py`**：大部分包目录无 `__init__.py`，依赖隐式命名空间包
16. **Agent 类型硬编码**：4 种 Agent 类型通过类继承实现，新增 Agent 需要修改代码
17. **关键词匹配脆弱**：意图识别中的模式匹配和协作检测依赖硬编码关键词列表
18. **评测用例内嵌代码**：默认评测用例硬编码在 evaluator.py 中，无法由非开发人员维护

### 扩展性层面

19. **仅注册 1 个 MCP 工具**：框架支持多工具注册，但实际只使用了 `knowledge_search`
20. **无插件机制**：新增能力（新的 Agent、新的 Tool、新的 API 端点）需要修改核心代码
21. **Prompt 硬编码**：所有 prompt 以字符串常量形式内嵌在代码中，无法独立管理和版本控制
22. **ChromaDB Collection 名硬编码**：`"knowledge_base"`、`"episodic"`、`"user_profile"` 无配置

### AI 定位层面

23. **AI 耦合度过高**：LLM 被用于意图识别、Agent 回复、查询改写、重排、摘要、画像提炼、评测打分共 7 个环节，任何 LLM 故障都会导致全链路不可用
24. **缺少 AI Service 抽象**：LLM 调用分散在各个模块中，各自创建 `AsyncAnthropic` 客户端，无统一的 LLM Service 层
25. **无 Token 用量追踪**：虽然与成本直接相关，但系统未记录每次 LLM 调用的 token 消耗

---

## 十、重构建议

### 10.1 架构重构

1. **建立统一的 LLM Service 层**：将所有 LLM 调用收敛到一个 `AIService` 类，统一管理 API key、模型选择、token 统计、重试、降级。这是最优先的重构任务。

2. **引入依赖注入**：使用 FastAPI 的 `Depends()` 或独立的 IoC 容器，消除全局变量，提高可测试性。

3. **拆分 API 路由**：将 `api/main.py` 拆分为 `routers/chat.py`、`routers/knowledge.py`、`routers/eval.py`、`routers/monitor.py`。

4. **引入 Repository 模式**：抽象 ChromaDB 和 Redis 的访问，为未来迁移到其他向量数据库（如 Milvus、Pinecone）或缓存（如 ElastiCache）做准备。

### 10.2 业务转型

5. **重新定义 Agent 体系**：将 GeneralAgent/TechnicalAgent/BillingAgent/EscalationAgent 替换为适合知识管理的 Agent，例如：SearchAgent（知识检索）、SummarizeAgent（文档摘要）、QAAgent（知识问答）、RecommendAgent（内容推荐）。

6. **重新定义意图类别**：将客服意图（退款、投诉、升级）替换为知识管理意图（搜索、提问、贡献、管理）。

7. **添加用户认证与团队空间**：实现 JWT 认证（.env.example 已有 JWT_SECRET_KEY），引入 Team/Workspace 概念，实现知识库隔离。

8. **Prompt 外部化管理**：将所有 prompt 模板移到配置文件或数据库中，支持独立迭代和 A/B 测试。

### 10.3 RAG 增强

9. **添加混合检索**：在向量检索基础上增加 BM25 关键词检索，提升精确匹配场景的召回率。

10. **引入引用溯源**：在检索结果中标注来源文档和位置，在 Agent 回复中增加引用标记，提升可信度。

11. **元数据过滤**：支持按文档类型、标签、团队、时间范围等维度过滤检索结果。

12. **改进切片策略**：支持语义切片（按 Markdown 标题层级）、递归切片、滑动窗口重叠。

### 10.4 工程化改进

13. **统一配置管理**：使用 Pydantic Settings 管理所有环境变量，替代分散的 `os.getenv` 调用。

14. **结构化日志**：引入 `structlog` 或保持 JSON 格式日志，添加 trace_id，便于日志分析。

15. **异步任务队列**：将后台任务（profile 更新、评测执行）迁移到 Celery/ARQ 等任务队列，获得重试、持久化、监控能力。

16. **添加 API 版本控制**：为 `/api/v1/` 前缀做好准备，避免未来 breaking change。

17. **补齐测试**：当前项目无任何测试文件。至少添加核心链路的集成测试。

### 10.5 删除与清理

18. **删除 `tools/` 空目录**：清理无用目录。

19. **移除客服专用代码**：删除 EscalationAgent、客服 FAQ 默认文档、客服相关 prompt 模板。

20. **重命名 `mcp/`**：建议改为 `tools/` 或 `retrieval/`，避免与 MCP 协议混淆。

### 10.6 保留策略总结

| 类别 | 保留比例 | 说明 |
|------|----------|------|
| `mcp/tool_manager.py` | ~90% | 几乎完全保留，核心工具框架 |
| `mcp/knowledge_base.py` | ~80% | 保留核心检索逻辑，替换默认文档 |
| `memory/conversation_memory.py` | ~75% | 保留三级记忆架构，调整画像策略 |
| `core/intent_recognizer.py` | ~70% | 保留三路融合框架，替换意图类别 |
| `monitor/performance_monitor.py` | ~70% | 保留监控架构，适配新的监控指标 |
| `evaluation/evaluator.py` | ~60% | 保留评测框架，替换测试用例和评分 prompt |
| `agents/agent_orchestrator.py` | ~40% | 大幅改造 Agent 体系 |
| `api/main.py` | ~30% | 拆分路由 + 替换客服语义 |

**预估整体代码保留率：~70%**，符合"尽量保留 70% 以上已有代码"的重构目标。

---

> **结论：** EchoMind 是一个代码质量较高、架构清晰的项目。其核心能力（RAG 检索优化、三级记忆、闭环监控、LLM-as-Judge 评测）高度通用，可直接支撑 Knowledge Hub 的基础。重构的主要工作量在于：**业务语义转换**（客服→知识管理）、**API 拆分与认证**、**Agent 体系改造**，以及**工程化补齐**（测试、配置管理、任务队列）。建议采用渐进式重构策略，先建立 LLM Service 抽象层和依赖注入体系，再逐模块替换客服逻辑。
