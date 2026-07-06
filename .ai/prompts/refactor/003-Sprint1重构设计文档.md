# Sprint 1 重构设计文档：去客服化（Decustomerization）

> **状态：** 设计完成，待执行
> **基于：** 001-Project Audit + 002-Module Mapping
> **目标项目：** EchoMind（智能客服） → Knowledge Hub（团队知识管理平台）
> **实际技术栈：** Python 3.12 / FastAPI / Anthropic Claude / Redis / ChromaDB

---

# 1. Sprint1 总目标

## 1.1 唯一目标

**完成"去客服化（Decustomerization）"** — 将整个代码库中面向"智能客服"的命名、语义和结构，替换为面向"团队知识管理"的命名、语义和结构。

## 1.2 为什么 Sprint1 只做业务重定位

| 原因 | 说明 |
|------|------|
| **降低风险** | 纯重命名 + 结构调整，不改变任何运行时行为。每个步骤可验证、可回滚。 |
| **建立基线** | 先让代码"说知识管理的语言"，后续 Sprint 的功能开发才有正确的上下文。 |
| **验证重构流程** | 用最低风险的改动跑通"设计→执行→验证→合入"流程，为 Sprint 2-3 的高风险改动铺路。 |
| **团队对齐** | 所有人（人 + AI Agent）从 Sprint 1 结束后用统一的新命名沟通，消除认知偏差。 |

## 1.3 为什么不增加功能

- 功能叠加会引入新 Bug，混淆"重构引入的问题"和"新功能的问题"
- 去客服化本身涉及 ~20 个类/文件的命名和结构调整，已经是足够的工作量
- 保持每个 Sprint 职责单一：Sprint 1 = 重定位，Sprint 2-3 = 功能转型，Sprint 4+ = 增强

## 1.4 为什么采用渐进式重构

- **每个 Commit 后系统可运行**：不出现"改了 3 天还启动不了"的情况
- **支持随时回滚**：任何一步出问题，`git revert` 即可恢复
- **旧接口兼容**：`/chat` 和 `/conversation` 并存 1 个 Sprint，给调用方迁移窗口
- **不允许一次性删除**：废弃代码先标记 `# DEPRECATED: Sprint 2 移除`，下个 Sprint 再清理

---

# 2. 修改范围（Scope）

## 2.1 总览

> ⚠️ 模板假设的 Spring Boot（Controller/Service/DTO/VO/Entity/Bean）与本项目实际技术栈（Python/FastAPI）不同。以下按实际代码结构分类，括号内标注模板对应概念。

| 分类 | 模板对应 | 需修改 | 保持不变 | 说明 |
|------|----------|--------|----------|------|
| **API 入口** | Controller | `api/main.py` | — | 类改名 + Banner + 路由路径 |
| **Agent 编排** | Service | `agents/agent_orchestrator.py` | — | 核心重构：Agent → AI Service |
| **意图识别** | Service | `core/intent_recognizer.py` | — | 命名替换：意图 → 查询分析 |
| **记忆管理** | Service | `memory/conversation_memory.py` | — | 类改名 + 移除画像概念 |
| **工具框架** | Service | `mcp/tool_manager.py` | — | 目录 mcp/ → tools/ |
| **知识库** | Service | `mcp/knowledge_base.py` | — | 目录 + 类改名 |
| **评测模块** | Service | — | `evaluation/evaluator.py` | Sprint 1 不动 |
| **监控模块** | Service | — | `monitor/performance_monitor.py` | Sprint 1 不动 |
| **请求/响应模型** | DTO/VO | Pydantic models in `api/main.py` | — | ChatRequest → ConversationRequest |
| **数据类** | Entity | dataclasses in 各模块 | — | 仅改名，字段不变 |
| **枚举类** | Enum | `AgentType`, `IntentCategory`, `UrgencyLevel` | `MsgRole`, `CircuitState`, `Severity` | 客服枚举替换，通用枚举保留 |
| **配置** | Config | Banner 文案, 注释 | `.env*`, `Dockerfile`, `docker-compose.yml` | 仅文案去客服化 |
| **常量** | Constant | `_TEMPLATES`, `_URGENCY_KEYWORDS` | `THRESHOLDS`, `WORKING_MAX` | 客服关键词替换 |
| **工具函数** | Utils | `_clean_text`, `_safe_text` | 全部保留 | 通用函数不动 |
| **Skills** | — | — | `.claude/skills/` | 开发工具，不动 |
| **空目录** | — | `tools/` | — | 被 mcp/ → tools/ 覆盖 |

## 2.2 修改 vs 保留明细表

| # | 文件 | 修改类型 | Sprint 1 动作 |
|---|------|----------|---------------|
| 1 | `api/main.py` | ⚠️ 重命名+微调 | 类改名、Banner 去客服化、路由路径 /chat→/conversation（旧路径保留） |
| 2 | `agents/agent_orchestrator.py` | ⚠️ 重命名+拆分 | 文件移至 `services/ai_service.py`；删除 Agent 路由/升级逻辑 |
| 3 | `core/intent_recognizer.py` | ⚠️ 重命名 | 文件改为 `core/query_analyzer.py`；IntentCategory → QueryCategory |
| 4 | `memory/conversation_memory.py` | ⚠️ 重命名 | 文件改为 `memory/conversation_context.py`；MemoryManager → ConversationContextManager |
| 5 | `mcp/tool_manager.py` | ⚠️ 重命名 | 目录 mcp/ → tools/，文件改为 `tools/tool_registry.py` |
| 6 | `mcp/knowledge_base.py` | ⚠️ 重命名 | 文件移至 `knowledge/knowledge_center.py` |
| 7 | `evaluation/evaluator.py` | ✅ 不动 | Sprint 3 处理 |
| 8 | `monitor/performance_monitor.py` | ✅ 不动 | Sprint 3 处理 |
| 9 | `tools/`（空目录） | ✅ 复用 | 被 mcp/ 迁移覆盖 |

---

# 3. 类重命名设计

## 3.1 完整重命名映射表

### 3.1.1 api/main.py

| 旧名称 | 新名称 | 修改原因 | 影响范围 |
|--------|--------|----------|----------|
| `ChatRequest` | `ConversationRequest` | "Chat" 是客服语境，"Conversation" 是通用知识对话 | `POST /chat` 端点、`_cli()` 函数、evaluation 中的 `OrcReq` |
| `ChatResponse` | `ConversationResponse` | 同上 | `/chat` 端点、CLI 输出 |
| `BatchDocInput` | `BatchDocumentInput` | 语义更清晰 | `/knowledge/add` 端点 |

### 3.1.2 agents/agent_orchestrator.py → services/ai_service.py

| 旧名称 | 新名称 | 修改原因 | 影响范围 |
|--------|--------|----------|----------|
| `AgentType` | 删除 | Knowledge Hub 不需要多 Agent 类型 | `api/main.py` imports |
| `AgentStats` | `AIServiceStats` | Agent → AI Service | `monitor/` 引用 |
| `AgentResponse` | `AIServiceResponse` | 同上 | `api/main.py` 引用 |
| `Request` | `ConversationRequest`（内部） | 与 API 层的 Request 模型统一命名 | `evaluation/` 引用 |
| `OrchestratorResult` | `ConversationResult` | Orchestrator → Conversation | `api/main.py` 引用 |
| `BaseAgent` | 删除（合并到 `AIService`） | 不再需要多 Agent 继承体系 | — |
| `GeneralAgent` | 删除 | 客服语义 | — |
| `TechnicalAgent` | 删除 | 客服语义 | — |
| `BillingAgent` | 删除 | 客服语义 | — |
| `AgentOrchestrator` | `AIService` | Agent 编排 → AI 服务，职责从"路由+编排"变为"LLM 调用+知识对话" | `api/main.py` 核心引用 |

### 3.1.3 core/intent_recognizer.py → core/query_analyzer.py

| 旧名称 | 新名称 | 修改原因 | 影响范围 |
|--------|--------|----------|----------|
| `IntentCategory` | `QueryCategory` | Intent→Query：知识管理不需要"意图"，需要"查询类型分析" | `agents/` → `services/` 引用 |
| `UrgencyLevel` | 删除 | 知识管理场景不需要紧急度分级 | `agents/` 引用 |
| `IntentResult` | `QueryAnalysis` | Intent→Query | `agents/` → `services/` 引用 |
| `IntentRecognizer` | `QueryAnalyzer` | Recognizer→Analyzer | `api/main.py`、`evaluation/` 引用 |

**IntentCategory → QueryCategory 值映射：**

| 旧值 | 新值 | 说明 |
|------|------|------|
| `QUERY` | `SEARCH` | 信息查询 → 知识搜索 |
| `REQUEST` | `QUESTION` | 请求操作 → 提问求解答 |
| `COMPLAINT` | — 删除 | 投诉是客服独有 |
| `GREETING` | `GREETING` | 保留 |
| `ESCALATION` | — 删除 | 升级是客服独有 |
| `TECHNICAL` | — 删除 | 客服场景技术排查 |
| `BILLING` | — 删除 | 客服场景账单 |
| `ACCOUNT` | `MANAGE` | 账号管理 → 知识管理 |
| `FEEDBACK` | `CONTRIBUTE` | 反馈 → 贡献知识 |
| `OTHER` | `OTHER` | 保留兜底 |
| — 🆕 | `SUMMARIZE` | 请求摘要 |
| — 🆕 | `COMPARE` | 对比分析 |
| — 🆕 | `TRANSLATE` | 翻译请求 |

### 3.1.4 memory/conversation_memory.py → memory/conversation_context.py

| 旧名称 | 新名称 | 修改原因 | 影响范围 |
|--------|--------|----------|----------|
| `MemoryManager` | `ConversationContextManager` | Memory→Context：更准确描述"对话上下文管理"的职责 | `api/main.py`、CLI |
| `MemoryContext` | `ConversationContext` | 同上 | `api/main.py` 引用 |
| `MsgRole` | 保持不变 | 通用枚举 | — |
| `Message` | 保持不变 | 通用数据结构 | — |

### 3.1.5 mcp/tool_manager.py → tools/tool_registry.py

| 旧名称 | 新名称 | 修改原因 | 影响范围 |
|--------|--------|----------|----------|
| `MCPToolManager` | `ToolRegistry` | MCP 命名误导（非 MCP 协议实现）；Manager→Registry 更准确描述注册/查找职责 | `api/main.py`、`monitor/` |
| `CircuitState` | 保持不变 | 通用枚举 | — |
| `ToolResult` | 保持不变 | 通用结构 | — |
| `ToolStats` | 保持不变 | 通用结构 | — |
| `Tool` | 保持不变 | 通用结构 | — |
| `CircuitBreaker` | 保持不变 | 通用模式 | — |

### 3.1.6 mcp/knowledge_base.py → knowledge/knowledge_center.py

| 旧名称 | 新名称 | 修改原因 | 影响范围 |
|--------|--------|----------|----------|
| `KnowledgeBase` | `KnowledgeCenter` | Base→Center：Knowledge Hub 的核心不是"基础库"，而是"知识中心" | `api/main.py`、tools 注册 |

### 3.1.7 跨模块引用汇总

| 旧 import 路径 | 新 import 路径 | 使用方 |
|---------------|---------------|--------|
| `from agents.agent_orchestrator import AgentOrchestrator, Request` | `from services.ai_service import AIService, ConversationRequest` | `api/main.py`, `evaluation/evaluator.py` |
| `from core.intent_recognizer import IntentRecognizer, IntentCategory, UrgencyLevel` | `from core.query_analyzer import QueryAnalyzer, QueryCategory` | `services/ai_service.py`, `evaluation/evaluator.py` |
| `from memory.conversation_memory import MemoryManager, MsgRole` | `from memory.conversation_context import ConversationContextManager, MsgRole` | `api/main.py` |
| `from mcp.tool_manager import MCPToolManager, Tool` | `from tools.tool_registry import ToolRegistry, Tool` | `api/main.py`, `monitor/` |
| `from mcp.knowledge_base import KnowledgeBase` | `from knowledge.knowledge_center import KnowledgeCenter` | `api/main.py` |

---

# 4. Package 重构设计

## 4.1 Package 结构调整

```
旧结构                                新结构
─────────────────────────────────    ─────────────────────────────────
EchoMind/                            EchoMind/
├── agents/                          ├── api/                 # 不变（内容重构）
│   └── agent_orchestrator.py        │   └── main.py
├── api/                             │
│   └── main.py                      ├── services/            # 🆕 新建（替代 agents/）
│                                    │   └── ai_service.py
├── core/                            │
│   └── intent_recognizer.py         ├── core/
│                                    │   └── query_analyzer.py  # 重命名
├── memory/                          │
│   └── conversation_memory.py       ├── memory/
│                                    │   └── conversation_context.py  # 重命名
├── mcp/                             │
│   ├── tool_manager.py              ├── tools/               # 重命名（替代 mcp/）
│   └── knowledge_base.py            │   └── tool_registry.py
│                                    │
├── tools/    (空)                   ├── knowledge/           # 🆕 新建
│                                    │   └── knowledge_center.py
├── evaluation/                      │
│   └── evaluator.py                 ├── evaluation/          # 不变
│                                    │   └── evaluator.py
├── monitor/                         │
│   └── performance_monitor.py       ├── monitor/             # 不变
│                                    │   └── performance_monitor.py
├── config/                          │
├── data/                            ├── config/              # 不变
└── logs/                            ├── data/
                                     └── logs/
```

## 4.2 为什么这样调整

| 调整 | 原因 |
|------|------|
| `agents/` → `services/` | Agent 概念属于客服场景（多 Agent 协作+路由），Knowledge Hub 的 AI 是"服务"而非"自主 Agent" |
| `core/intent_recognizer.py` → `core/query_analyzer.py` | "意图识别"是客服术语，"查询分析"是知识管理术语 |
| `memory/conversation_memory.py` → `memory/conversation_context.py` | 去掉"memory"强调"context"；记忆是手段，上下文是目的 |
| `mcp/` → `tools/` | MCP 是协议名称，本模块不是 MCP 实现；tools 更准确 |
| `mcp/knowledge_base.py` → `knowledge/knowledge_center.py` | 知识库独立成包，是 Knowledge Hub 的核心域 |
| `tools/`（空）被覆盖 | 原空目录正好复用，无需新建 |

## 4.3 不调整的 Package

| Package | 原因 |
|---------|------|
| `api/` | API 层语义通用，不需要改名 |
| `core/` | 核心能力层语义通用 |
| `memory/` | "记忆"在知识管理场景仍有意义（对话历史） |
| `evaluation/` | Sprint 1 不动 |
| `monitor/` | Sprint 1 不动 |
| `config/` | 基础设施，不动 |
| `data/` | 数据存储，不动 |

---

# 5. API 端点改造方案

## 5.1 逐端点分析

| # | 方法 | 当前路径 | Sprint 1 动作 | 新路径 | 影响 |
|---|------|----------|---------------|--------|------|
| 1 | GET | `/health` | ✅ 保持不变 | `/health` | 无 |
| 2 | POST | `/chat` | ⚠️ 新增 `/conversation`，旧路径保留 | `/conversation`（新）+ `/chat`（deprecated） | 调用方需迁移 |
| 3 | GET | `/monitor` | ✅ 保持不变 | `/monitor` | 无 |
| 4 | GET | `/metrics` | ✅ 保持不变 | `/metrics` | 无 |
| 5 | POST | `/search` | ✅ 保持不变 | `/search` | 无 |
| 6 | POST | `/knowledge/add` | ✅ 保持不变 | `/knowledge/add` | 无 |
| 7 | POST | `/knowledge/upload` | ✅ 保持不变 | `/knowledge/upload` | 无 |
| 8 | GET | `/knowledge/stats` | ✅ 保持不变 | `/knowledge/stats` | 无 |
| 9 | POST | `/eval/run` | ✅ 保持不变 | `/eval/run` | 无 |

## 5.2 `/chat` → `/conversation` 迁移策略

```
Sprint 1:
  POST /chat               → 正常工作（旧逻辑，标记 deprecated）
  POST /conversation       → 正常工作（新逻辑，新命名）
  两个端点指向同一个处理函数

Sprint 2:
  POST /chat               → 返回 Deprecation Warning Header + 301 Redirect
  POST /conversation       → 正常工作

Sprint 3:
  POST /chat               → 移除
```

## 5.3 Response 模型字段变化

| 模型 | 旧字段 | 新字段 | 变化 |
|------|--------|--------|------|
| `ChatResponse` → `ConversationResponse` | `conv_id` | `conv_id` | ✅ 保留 |
| | `response` | `response` | ✅ 保留 |
| | `intent` | `query_category` | ⚠️ 改名 |
| | `agent_type` | — | ❌ 删除（不再有 Agent 类型） |
| | `escalated` | — | ❌ 删除（不再有升级） |
| | `latency_ms` | `latency_ms` | ✅ 保留 |
| | `knowledge_used` | `knowledge_used` | ✅ 保留 |

> ⚠️ **兼容处理：** 旧 `/chat` 端点保留旧字段名；新 `/conversation` 端点使用新字段名。两个端点共存 1 个 Sprint。

---

# 6. Service 改造方案

## 6.1 各 Service 改造方式

| 模块 | 改造方式 | 详细说明 |
|------|----------|----------|
| `api/main.py` | **重命名+轻量拆分** | 仅改名 Pydantic 模型和 Banner；不拆路由（路由拆分推迟到 Sprint 2） |
| `agents/agent_orchestrator.py` | **重命名+删除路由逻辑** | 移至 `services/ai_service.py`；删除 `AgentType`、`_route()`、`_collaboration_targets()`、`_best_agent()`、`run_parallel()`、`_needs_escalation()`、`update_routing_penalties()`；保留 `_call_llm()` 核心 |
| `core/intent_recognizer.py` | **重命名+替换枚举** | 移至 `core/query_analyzer.py`；替换 `IntentCategory` → `QueryCategory`；删除 `UrgencyLevel` |
| `memory/conversation_memory.py` | **重命名+移除画像** | 移至 `memory/conversation_context.py`；删除 `update_profile()` 和 `user_profile` collection 操作 |
| `mcp/tool_manager.py` | **重命名** | 移至 `tools/tool_registry.py`；类改名；LLM 调用暂保留（Sprint 2 迁入 AIService） |
| `mcp/knowledge_base.py` | **重命名** | 移至 `knowledge/knowledge_center.py`；类改名；内容不变 |
| `evaluation/evaluator.py` | **不动** | Sprint 3 处理 |
| `monitor/performance_monitor.py` | **不动** | Sprint 3 处理 |

## 6.2 依赖关系变化（Sprint 1）

```
Sprint 1 之前:                          Sprint 1 之后:

api/main.py                            api/main.py
  ├── agents.agent_orchestrator          ├── services.ai_service         (改名)
  ├── core.intent_recognizer             ├── core.query_analyzer         (改名)
  ├── memory.conversation_memory         ├── memory.conversation_context (改名)
  ├── mcp.tool_manager                   ├── tools.tool_registry         (改名+移包)
  ├── mcp.knowledge_base                 ├── knowledge.knowledge_center  (改名+移包)
  ├── evaluation.evaluator               ├── evaluation.evaluator       (不变)
  └── monitor.performance_monitor        └── monitor.performance_monitor(不变)

services/ai_service.py (新)
  └── core.query_analyzer                # 仍依赖查询分析（但不再用它做路由）

tools/tool_registry.py (新位置)
  └── knowledge.knowledge_center         # 仍注册 KnowledgeCenter 的 search_handler
```

**关键变化：**
- `agents/agent_orchestrator.py` → `services/ai_service.py`：不再依赖 `core.intent_recognizer` 做路由决策，改为可选的查询分析
- `mcp/` 整个目录不再存在
- 新增 `services/` 和 `knowledge/` 两个包

---

# 7. RAG 影响分析

## 7.1 Sprint 1 RAG 变更范围

| RAG 组件 | 文件 | Sprint 1 动作 | 说明 |
|----------|------|---------------|------|
| **查询改写** | `mcp/tool_manager.py` → `tools/tool_registry.py` | ⚠️ 仅改名 | `rewrite_query()` 方法不变，仅类名和文件路径变化 |
| **并行召回** | `mcp/tool_manager.py` → `tools/tool_registry.py` | ⚠️ 仅改名 | `search_with_rewrite()` 逻辑不变 |
| **LLM 重排** | `mcp/tool_manager.py` → `tools/tool_registry.py` | ⚠️ 仅改名 | `_rerank()` 方法不变 |
| **向量检索** | `mcp/knowledge_base.py` → `knowledge/knowledge_center.py` | ⚠️ 仅改名 | ChromaDB `search()` 逻辑不变 |
| **文档切片** | `mcp/knowledge_base.py` → `knowledge/knowledge_center.py` | ⚠️ 仅改名 | `_chunk_text()` 逻辑不变 |
| **默认文档** | `mcp/knowledge_base.py` → `knowledge/knowledge_center.py` | ⚠️ 仅改名（不替换内容） | Sprint 2 替换默认 FAQ |
| **Embedding** | ChromaDB 内置 | ✅ 完全不修改 | `all-MiniLM-L6-v2` 不变 |
| **VectorDB** | ChromaDB | ✅ 完全不修改 | collection 名暂不变 |
| **TTL 缓存** | `mcp/tool_manager.py` → `tools/tool_registry.py` | ✅ 逻辑不变 | 仅改名 |
| **熔断器** | `mcp/tool_manager.py` → `tools/tool_registry.py` | ✅ 逻辑不变 | `CircuitBreaker` 类不变 |

## 7.2 下一 Sprint 处理的 RAG 任务

| 任务 | Sprint | 说明 |
|------|--------|------|
| 替换默认 FAQ 文档 | Sprint 2 | 客服 FAQ → 团队知识示例 |
| LLM 调用迁入 AIService | Sprint 2 | rewrite_query + _rerank 从 ToolRegistry 迁入 AIService |
| 增加元数据过滤 | Sprint 2 | 按 team_id, tags, doc_type 过滤 |
| 混合检索（BM25+向量） | Sprint 4 | 非 Sprint 1 范围 |

---

# 8. 风险分析

## 8.1 风险矩阵

| # | 风险 | 影响等级 | 概率 | 影响描述 | 解决方案 | 回滚方案 |
|---|------|----------|------|----------|----------|----------|
| 1 | **命名风险**：重命名遗漏导致 ImportError | 🔴 高 | 中 | 某处 import 旧名，运行时崩溃 | 全局搜索旧类名确认无残留；每个重命名后启动验证 | `git checkout -- <file>` 恢复原文件 |
| 2 | **接口兼容**：`/chat` → `/conversation` 调用方 404 | 🟡 中 | 低 | 暂无外部调用方；如有则受影响 | 新旧端点共存 1 个 Sprint；/chat 标记 deprecated 但不删除 | 旧端点代码保留，无需回滚 |
| 3 | **全局变量引用**：5 个 `_xxx` 全局变量改名后引用断裂 | 🔴 高 | 中 | 系统启动失败 | 全局搜索 `_orchestrator` 等在 lifepan 内的所有引用，逐个更新 | `git revert` 到上一 commit |
| 4 | **配置文件**：`.env` / `.env.example` 中的注释含"客服"文案 | 🟢 低 | 低 | 仅文案，不影响运行 | 搜索替换".env"文件中的客服相关注释 | 配置文件不影响运行 |
| 5 | **缓存**：改名后旧的 pickle/缓存可能不兼容 | 🟢 低 | 低 | 开发环境无持久缓存 | 清空 `__pycache__/`、`.pyc` 文件；重启 Redis/ChromaDB | 重新启动容器 |
| 6 | **前端调用**：无前端代码，风险为零 | 🟢 无 | 无 | — | — | — |
| 7 | **API 文档**：FastAPI `/docs` 自动生成，改名后模型名自动更新 | 🟢 低 | 低 | Swagger 中旧模型名消失 | 无需额外操作；FastAPI 自动从 Pydantic 模型名生成 | — |
| 8 | **日志**：日志中的模块名 `__name__` 自动跟随文件路径变化 | 🟡 低 | 低 | 日志中 `agents.agent_orchestrator` → `services.ai_service`，可能影响日志分析规则 | 日志采集规则如有硬编码模块名需同步更新 | 日志不影响系统运行 |
| 9 | **import 路径**：`sys.path` 依赖项目根目录，新包需在正确位置 | 🟡 中 | 中 | 新建 `services/`、`knowledge/` 后 import 失败 | 确保新目录在 `sys.path` 覆盖范围内（已在 `api/main.py` 第 18-20 行设置 `_ROOT`） | 退回旧目录结构 |

## 8.2 最高风险项专项分析

### 风险 1 & 3：命名遗漏 + 全局变量引用断裂

```
严重性：🔴 高
场景：重命名 AgentOrchestrator → AIService 后，某处代码仍引用 AgentOrchestrator

预防措施：
  1. 每完成一个文件重命名，立即全局搜索旧类名
  2. 搜索命令：grep -r "AgentOrchestrator" --include="*.py" .
  3. 更新所有引用后，启动 uvicorn 验证无 ImportError
  4. 调用 /health 确认所有组件初始化成功

回滚方案：
  git diff --name-only  # 列出所有变更文件
  git checkout -- <file> # 逐个恢复
  # 或整体回滚：
  git reset --hard HEAD~1
```

---

# 9. Definition of Done

## 9.1 Sprint 1 完成标准

| # | 验收项 | 验收标准 | 验证方法 |
|---|--------|----------|----------|
| ✅ 1 | Package 重命名完成 | `mcp/` 不再存在；`tools/`、`services/`、`knowledge/` 目录存在且含代码 | `ls -d mcp/ tools/ services/ knowledge/` |
| ✅ 2 | 类重命名完成 | 全局搜索旧类名返回零结果（除注释中的历史引用） | `grep -r "AgentOrchestrator\|MCPToolManager\|KnowledgeBase\|MemoryManager\|IntentRecognizer" --include="*.py" .` |
| ✅ 3 | Import 路径更新 | 所有 import 使用新路径，无 ImportError | `python -c "from services.ai_service import AIService"` 等逐一验证 |
| ✅ 4 | 所有接口正常运行 | 9 个端点均可访问并返回 200 | `curl localhost:8000/health` 等逐一测试 |
| ✅ 5 | `/conversation` 新端点可用 | 新端点返回正确响应 | `curl -X POST localhost:8000/conversation -H 'Content-Type: application/json' -d '{"message":"你好"}'` |
| ✅ 6 | `/chat` 旧端点仍可用 | 旧端点返回 deprecated 标记的响应 | `curl -X POST localhost:8000/chat ...` 返回正常 + Deprecation Header |
| ✅ 7 | Swagger /docs 正常 | 新模型名在 OpenAPI 文档中正确展示 | 浏览器访问 `/docs` 确认 |
| ✅ 8 | RAG 功能不变 | `/search` 端点返回与 Sprint 前相同的检索质量 | 对比 Sprint 前后相同查询的返回结果 |
| ✅ 9 | 数据库零改动 | ChromaDB collection 名、schema 不变；Redis key pattern 不变 | 检查 `data/chroma/` 文件未变化 |
| ✅ 10 | Banner 去客服化 | 启动日志不包含"智能客服"字样 | 启动后检查 Banner 输出 |
| ✅ 11 | 无 broken import | Python 编译无错误 | `python -m compileall .` |
| ✅ 12 | `__pycache__/` 清理 | 旧 .pyc 文件不残留 | `find . -name "*.pyc" -path "*agent_orchestrator*" -o -path "*mcp*"` 为空 |

---

# 10. Sprint1 Change Checklist

## 10.1 执行清单（按顺序，每一步可独立验证）

### Phase 1: 准备（不改变任何代码）

- [ ] **CHK-01** 确认当前系统可运行：`python api/main.py` 启动成功，`/health` 返回 200
- [ ] **CHK-02** 备份当前状态：`git add -A && git commit -m "pre-Sprint1 baseline"`
- [ ] **CHK-03** 清空所有 `__pycache__/` 目录

### Phase 2: 目录重命名（无代码改动）

- [ ] **DIR-01** 创建 `services/` 目录
- [ ] **DIR-02** 创建 `knowledge/` 目录
- [ ] **DIR-03** 创建 `tools/` 目录（覆盖空目录）

### Phase 3: 文件迁移（纯移动，不改内容）

- [ ] **MOV-01** 复制 `agents/agent_orchestrator.py` → `services/ai_service.py`（保留原文件，验证通过后再删）
- [ ] **MOV-02** 复制 `core/intent_recognizer.py` → `core/query_analyzer.py`
- [ ] **MOV-03** 复制 `memory/conversation_memory.py` → `memory/conversation_context.py`
- [ ] **MOV-04** 复制 `mcp/tool_manager.py` → `tools/tool_registry.py`
- [ ] **MOV-05** 复制 `mcp/knowledge_base.py` → `knowledge/knowledge_center.py`

### Phase 4: 类/函数重命名（逐个文件，每改一个验证一个）

#### 4.1 `services/ai_service.py`

- [ ] **RN-01** Rename `AgentType` → 删除（删除整个 Enum 定义）
- [ ] **RN-02** Rename `AgentStats` → `AIServiceStats`
- [ ] **RN-03** Rename `AgentResponse` → `AIServiceResponse`
- [ ] **RN-04** Rename `Request` → 保留但不导出（内部使用）
- [ ] **RN-05** Rename `OrchestratorResult` → `ConversationResult`
- [ ] **RN-06** Rename `BaseAgent` → 删除（其 `_call_llm` 逻辑合并到 `AIService`）
- [ ] **RN-07** Rename `GeneralAgent` → 删除
- [ ] **RN-08** Rename `TechnicalAgent` → 删除
- [ ] **RN-09** Rename `BillingAgent` → 删除
- [ ] **RN-10** Rename `AgentOrchestrator` → `AIService`
- [ ] **RN-11** 删除 `_route()` 方法
- [ ] **RN-12** 删除 `_collaboration_targets()` 方法
- [ ] **RN-13** 删除 `_best_agent()` 方法
- [ ] **RN-14** 删除 `run_parallel()` 方法
- [ ] **RN-15** 删除 `_needs_escalation()` 方法
- [ ] **RN-16** 删除 `update_routing_penalties()` 方法
- [ ] **RN-17** 简化 `run()` 方法：意图识别 → 查询分析（可选）+ 直接调用 LLM
- [ ] **RN-18** 更新 module docstring（去客服化文案）
- [ ] **RN-19** 更新所有内部 import（`from core.intent_recognizer` → `from core.query_analyzer`）
- [ ] **VFY-01** 全局搜索 `AgentOrchestrator` 确认无残留
- [ ] **VFY-02** 启动验证：import 无错误

#### 4.2 `core/query_analyzer.py`

- [ ] **RN-20** Rename `IntentCategory` → `QueryCategory`（10个旧值 → 8个新值）
- [ ] **RN-21** 删除 `COMPLAINT`, `ESCALATION`, `TECHNICAL`, `BILLING`
- [ ] **RN-22** 新增 `SUMMARIZE`, `COMPARE`, `TRANSLATE`
- [ ] **RN-23** Rename `QUERY` → `SEARCH`
- [ ] **RN-24** Rename `REQUEST` → `QUESTION`
- [ ] **RN-25** Rename `ACCOUNT` → `MANAGE`
- [ ] **RN-26** Rename `FEEDBACK` → `CONTRIBUTE`
- [ ] **RN-27** 删除 `UrgencyLevel` Enum
- [ ] **RN-28** Rename `IntentResult` → `QueryAnalysis`
- [ ] **RN-29** Rename `IntentRecognizer` → `QueryAnalyzer`
- [ ] **RN-30** 更新 `_TEMPLATES`：替换 10 组客服 few-shot 为 8 组知识管理 few-shot
- [ ] **RN-31** 删除 `_URGENCY_KEYWORDS`
- [ ] **RN-32** 更新 `recognize()` → `analyze()`，删除 urgency 返回值
- [ ] **RN-33** 更新 module docstring
- [ ] **VFY-03** 全局搜索 `IntentCategory` 确认无残留
- [ ] **VFY-04** 启动验证：import 无错误

#### 4.3 `memory/conversation_context.py`

- [ ] **RN-34** Rename `MemoryManager` → `ConversationContextManager`
- [ ] **RN-35** Rename `MemoryContext` → `ConversationContext`
- [ ] **RN-36** 删除 `update_profile()` 方法
- [ ] **RN-37** 删除 `_get_profile()` 方法
- [ ] **RN-38** 删除 `user_profile` collection 相关代码（`self._profile`）
- [ ] **RN-39** `episodic` collection → `conversation_history`（仅变量名，collection 名暂不变）
- [ ] **RN-40** 更新 `to_prompt_text()`：去掉"[用户画像]" section
- [ ] **RN-41** 更新 module docstring
- [ ] **VFY-05** 全局搜索 `MemoryManager` 确认无残留
- [ ] **VFY-06** 启动验证：import 无错误

#### 4.4 `tools/tool_registry.py`

- [ ] **RN-42** Rename `MCPToolManager` → `ToolRegistry`
- [ ] **RN-43** 更新 `rewrite_query()` 内部日志中的类名引用
- [ ] **RN-44** 更新 module docstring（去掉"MCP"字样）
- [ ] **VFY-07** 全局搜索 `MCPToolManager` 确认无残留
- [ ] **VFY-08** 启动验证：import 无错误

#### 4.5 `knowledge/knowledge_center.py`

- [ ] **RN-45** Rename `KnowledgeBase` → `KnowledgeCenter`
- [ ] **RN-46** 更新 module docstring
- [ ] **VFY-09** 全局搜索 `KnowledgeBase`（旧类名）确认非注释引用已更新
- [ ] **VFY-10** 启动验证：import 无错误

#### 4.6 `api/main.py`

- [ ] **RN-47** Rename `ChatRequest` → `ConversationRequest`
- [ ] **RN-48** Rename `ChatResponse` → `ConversationResponse`
- [ ] **RN-49** 更新 `ChatResponse` 字段：`intent` → `query_category`；删除 `agent_type`、`escalated`
- [ ] **RN-50** 新增 `/conversation` 端点（指向新 ConversationRequest/Response）
- [ ] **RN-51** 保留 `/chat` 端点但标记 deprecated（添加 `Deprecation: true` header）
- [ ] **RN-52** 更新所有全局变量名：`_orchestrator` → `_ai_service`
- [ ] **RN-53** 更新所有 import 路径为新的模块路径
- [ ] **RN-54** 更新 lifespan 中的组件初始化（类型名更新）
- [ ] **RN-55** 更新 Banner：`智能客服 AI 系统` → `团队知识管理平台`
- [ ] **RN-56** 更新 module docstring
- [ ] **VFY-11** 全部 9 个端点测试通过
- [ ] **VFY-12** `/docs` Swagger 页面正确展示新模型名

### Phase 5: 清理

- [ ] **CLN-01** 删除旧文件 `agents/agent_orchestrator.py`
- [ ] **CLN-02** 删除旧文件 `core/intent_recognizer.py`（如 query_analyzer.py 已验证通过）
- [ ] **CLN-03** 删除旧文件 `memory/conversation_memory.py`（如 conversation_context.py 已验证通过）
- [ ] **CLN-04** 删除旧文件 `mcp/tool_manager.py`（如 tool_registry.py 已验证通过）
- [ ] **CLN-05** 删除旧文件 `mcp/knowledge_base.py`（如 knowledge_center.py 已验证通过）
- [ ] **CLN-06** 删除空目录 `agents/`
- [ ] **CLN-07** 删除空目录 `mcp/`
- [ ] **CLN-08** 清空所有 `__pycache__/`

### Phase 6: 最终验证

- [ ] **FNL-01** `python -m compileall .` 无错误
- [ ] **FNL-02** 全系统启动测试：`python api/main.py` 成功
- [ ] **FNL-03** `/health` → 200
- [ ] **FNL-04** `/conversation` → 200，返回知识对话响应
- [ ] **FNL-05** `/chat` → 200，返回 deprecated 标记的响应
- [ ] **FNL-06** `/search` → 200，RAG 检索正常
- [ ] **FNL-07** `/knowledge/add` → 200，知识导入正常
- [ ] **FNL-08** `/knowledge/stats` → 200，统计正常
- [ ] **FNL-09** `/monitor` → 200，监控正常
- [ ] **FNL-10** `/metrics` → 200，Prometheus 指标正常
- [ ] **FNL-11** `/eval/run` → 200，评测可执行
- [ ] **FNL-12** CLI 模式：`python api/main.py --cli` 正常交互
- [ ] **FNL-13** Banner 输出不含"客服"字样
- [ ] **FNL-14** 全局搜索 `智能客服`，仅 `.ai/prompts/` 下的文档和旧 .md 文件中存在（非代码）

---

## 10.2 统计

| 类别 | 数量 |
|------|------|
| Phase 1 准备 | 3 项 |
| Phase 2 目录 | 3 项 |
| Phase 3 文件迁移 | 5 项 |
| Phase 4 重命名 | 56 项 |
| Phase 5 清理 | 8 项 |
| Phase 6 最终验证 | 14 项 |
| **总计** | **89 项** |
| 预计工作量 | ~12h |

---

> **重要提示：** 本设计文档基于项目实际技术栈（Python/FastAPI）编写。模板中提到的 Spring Boot 概念（Spring Bean、Swagger 注解、JPA Entity）在本项目中不存在 — 文档已适配为对应的 Python/FastAPI 概念（module-level singleton、Pydantic model、dataclass）。所有 89 项检查点均可独立执行和验证，支持中途暂停和恢复。
