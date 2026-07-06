# Sprint1 Code Change Plan

> **基于：** 003-Sprint1重构设计文档
> **总任务数：** 27
> **预计总时间：** ~12h
> **原则：** 每个 Task = 一次 Commit，完成后系统保持可运行

---

## 依赖关系图

```
Task001 (准备+备份)
  │
  ├── Task002 (Banner去客服化) ── 无依赖
  ├── Task003 (新建目录)        ── 无依赖
  │
  ├── Task004 (knowledge_center.py) ── 依赖 Task003
  ├── Task005 (tool_registry.py)    ── 依赖 Task003
  ├── Task006 (conversation_context.py) ── 无依赖
  ├── Task007 (query_analyzer.py)   ── 无依赖
  │
  ├── Task008 (ai_service.py 创建)  ── 依赖 Task003, Task007
  │
  ├── Task009 (api/main.py Pydantic模型改名) ── 无依赖
  ├── Task010 (api/main.py import更新)       ── 依赖 Task004~008
  ├── Task011 (api/main.py 全局变量+端点)     ── 依赖 Task008~010
  │
  ├── Task012 (evaluator.py 适配)    ── 依赖 Task007~008
  ├── Task013 (monitor.py 适配)      ── 依赖 Task005, Task008
  │
  ├── Task014 (删除旧文件 agents/)   ── 依赖 Task008~011
  ├── Task015 (删除旧文件 core/)     ── 依赖 Task007, Task010~011
  ├── Task016 (删除旧文件 memory/)   ── 依赖 Task006, Task010~011
  ├── Task017 (删除旧文件 mcp/)      ── 依赖 Task004~005, Task010~011
  │
  ├── Task018 (清理__pycache__)      ── 依赖 Task014~017
  │
  ├── Task019 (全量验证：启动+所有端点) ── 依赖 Task001~018
  │
  ├── Task020 (.env配置更新)         ── 依赖 Task019
  ├── Task021 (配置文件去客服化)     ── 依赖 Task019
  └── Task022 (文档更新)             ── 依赖 Task019
```

---

# Task 列表

---

## Task001 — 准备与备份

| 项目 | 说明 |
|------|------|
| **描述** | 验证当前系统可运行 + Git 备份 + 清理缓存 |
| **预计** | 10 分钟 |
| **影响** | 无（不修改代码） |
| **依赖** | 无 |
| **回滚** | 无需回滚 |

**操作步骤：**
1. 启动当前系统，确认 `/health` 返回 200
2. `git add -A && git commit -m "chore: pre-Sprint1 baseline"`
3. 清理旧 `__pycache__/` 目录

**验证方式：**
- `python api/main.py` 启动成功
- `curl localhost:8000/health` → 200

---

## Task002 — Banner 去客服化

| 项目 | 说明 |
|------|------|
| **描述** | 修改 `api/main.py` 中的 ASCII Banner 和 module docstring |
| **预计** | 5 分钟 |
| **影响** | 极低（仅字符串替换） |
| **依赖** | Task001 |
| **回滚** | 直接 revert |

**修改文件：** `api/main.py`

**修改内容：**
- 第 1-5 行 docstring：`EchoMind 智能客服系统` → `Knowledge Hub 团队知识管理平台`
- 第 42 行 Banner：`智能客服 AI 系统` → `团队知识管理平台`
- 第 43 行 Banner 副标题：保持或改为 `Knowledge Hub v2.0`

**验证方式：**
- 启动系统，检查终端输出的 Banner

---

## Task003 — 新建目录结构

| 项目 | 说明 |
|------|------|
| **描述** | 创建 `services/`、`knowledge/` 目录 |
| **预计** | 2 分钟 |
| **影响** | 无（不修改代码） |
| **依赖** | Task001 |
| **回滚** | `rmdir services knowledge` |

**操作步骤：**
```bash
mkdir services
mkdir knowledge
```

**验证方式：**
- `ls -d services/ knowledge/` 目录存在

---

## Task004 — 创建 knowledge/knowledge_center.py

| 项目 | 说明 |
|------|------|
| **描述** | 从 `mcp/knowledge_base.py` 复制并重命名 `KnowledgeBase` → `KnowledgeCenter` |
| **预计** | 15 分钟 |
| **影响** | 低（新文件，旧文件仍存在） |
| **依赖** | Task003 |
| **回滚** | 删除 `knowledge/knowledge_center.py` |

**修改内容：**
1. 复制 `mcp/knowledge_base.py` → `knowledge/knowledge_center.py`
2. 第 23 行：`class KnowledgeBase` → `class KnowledgeCenter`
3. 第 32 行：`COLLECTION_NAME` 保持不变（数据库兼容）
4. 第 2-13 行 docstring：去掉"MCP 工具框架集成"引用

**验证方式：**
- `python -c "from knowledge.knowledge_center import KnowledgeCenter"` 无错误

---

## Task005 — 创建 tools/tool_registry.py

| 项目 | 说明 |
|------|------|
| **描述** | 从 `mcp/tool_manager.py` 复制并重命名 `MCPToolManager` → `ToolRegistry` |
| **预计** | 15 分钟 |
| **影响** | 低（新文件，旧文件仍存在） |
| **依赖** | Task003 |
| **回滚** | 删除 `tools/tool_registry.py` |

**修改内容：**
1. 复制 `mcp/tool_manager.py` → `tools/tool_registry.py`
2. 第 1-14 行 docstring：去掉"MCP"命名
3. 全局替换：`MCPToolManager` → `ToolRegistry`
4. `from mcp.knowledge_base` → `from knowledge.knowledge_center`（import 路径）

**验证方式：**
- `python -c "from tools.tool_registry import ToolRegistry"` 无错误

---

## Task006 — 创建 memory/conversation_context.py

| 项目 | 说明 |
|------|------|
| **描述** | 从 `memory/conversation_memory.py` 复制并重命名类，移除用户画像 |
| **预计** | 20 分钟 |
| **影响** | 低（新文件，旧文件仍存在） |
| **依赖** | 无 |
| **回滚** | 删除 `memory/conversation_context.py` |

**修改内容：**
1. 复制 `memory/conversation_memory.py` → `memory/conversation_context.py`
2. docstring：`多轮对话记忆管理` → `多轮对话上下文管理`，`三级记忆架构` → `双层上下文架构`
3. `MemoryManager` → `ConversationContextManager`
4. `MemoryContext` → `ConversationContext`（含 `to_prompt_text()` 方法）
5. 删除 `user_profile` collection（`self._profile`）
6. 删除 `update_profile()` 方法
7. 删除 `_get_profile()` 方法
8. `episodic` collection 变量名改为 `_history`，collection 名暂时保持 `"episodic"` 不变（数据库兼容）
9. `to_prompt_text()`：去掉 `[用户画像]` section

**验证方式：**
- `python -c "from memory.conversation_context import ConversationContextManager"` 无错误

---

## Task007 — 创建 core/query_analyzer.py

| 项目 | 说明 |
|------|------|
| **描述** | 从 `core/intent_recognizer.py` 复制，替换意图枚举和类名 |
| **预计** | 25 分钟 |
| **影响** | 中（被 ai_service 和 evaluator 引用） |
| **依赖** | 无 |
| **回滚** | 删除 `core/query_analyzer.py` |

**修改内容：**
1. 复制 `core/intent_recognizer.py` → `core/query_analyzer.py`
2. docstring：`意图识别` → `查询分析`
3. `IntentCategory` → `QueryCategory`：
   - 删除 `COMPLAINT`, `ESCALATION`, `TECHNICAL`, `BILLING`
   - `QUERY` → `SEARCH`
   - `REQUEST` → `QUESTION`
   - `ACCOUNT` → `MANAGE`
   - `FEEDBACK` → `CONTRIBUTE`
   - 新增 `SUMMARIZE`, `COMPARE`, `TRANSLATE`
   - 保留 `GREETING`, `OTHER`
4. 删除 `UrgencyLevel` 枚举
5. `IntentResult` → `QueryAnalysis`，删除 `urgency` 字段
6. `IntentRecognizer` → `QueryAnalyzer`
7. `recognize()` → `analyze()`，删除 urgency 相关逻辑
8. 更新 `_TEMPLATES`：10 组客服 few-shot → 8 组知识管理 few-shot
9. 删除 `_URGENCY_KEYWORDS`
10. 更新内部 `_urgency()` 方法 → 删除

**验证方式：**
- `python -c "from core.query_analyzer import QueryAnalyzer, QueryCategory"` 无错误
- 确认 `QueryCategory` 有 9 个成员（SEARCH, QUESTION, GREETING, MANAGE, CONTRIBUTE, SUMMARIZE, COMPARE, TRANSLATE, OTHER）

---

## Task008 — 创建 services/ai_service.py

| 项目 | 说明 |
|------|------|
| **描述** | 从 `agents/agent_orchestrator.py` 复制，删除 Agent 路由体系，保留 LLM 调用核心 |
| **预计** | 30 分钟 |
| **影响** | 🔴 高（核心模块重构） |
| **依赖** | Task003, Task007 |
| **回滚** | 删除 `services/ai_service.py` |

**修改内容：**
1. 复制 `agents/agent_orchestrator.py` → `services/ai_service.py`
2. docstring：重写为 `AI Service — 统一 LLM 调用入口`
3. import：`from core.intent_recognizer` → `from core.query_analyzer`；删除 `IntentCategory`, `UrgencyLevel`
4. 删除 `AgentType` 枚举
5. `AgentStats` → `AIServiceStats`
6. `AgentResponse` → `AIServiceResponse`
7. `OrchestratorResult` → `ConversationResult`，删除 `intent`, `escalated` 字段
8. 删除 `BaseAgent` 类
9. 删除 `GeneralAgent` 类
10. 删除 `TechnicalAgent` 类
11. 删除 `BillingAgent` 类
12. `AgentOrchestrator` → `AIService`
13. 删除方法：`_route()`, `_collaboration_targets()`, `_best_agent()`, `run_parallel()`, `_needs_escalation()`, `update_routing_penalties()`
14. 删除 `_INTENT_ROUTING` 字典
15. 保留 `get_stats()`，指标名更新
16. 简化 `run()` 方法：
    - 意图识别 → 可选调用 `QueryAnalyzer.analyze()`
    - 删除路由分发
    - 直接调用 LLM（合并原 `_call_llm` 逻辑）

**验证方式：**
- `python -c "from services.ai_service import AIService"` 无错误

---

## Task009 — 更新 api/main.py Pydantic 模型

| 项目 | 说明 |
|------|------|
| **描述** | 重命名请求/响应模型，去除客服字段 |
| **预计** | 10 分钟 |
| **影响** | 低（仅改名，逻辑不变） |
| **依赖** | Task001 |
| **回滚** | 直接 revert |

**修改文件：** `api/main.py`

**修改内容：**
1. `ChatRequest` → `ConversationRequest`（字段不变：`message`, `user_id`, `conv_id`）
2. `ChatResponse` → `ConversationResponse`：
   - 保留：`conv_id`, `response`, `latency_ms`, `knowledge_used`
   - 改名：`intent` → `query_category`
   - 删除：`agent_type`, `escalated`

**验证方式：**
- `python -c "from api.main import ConversationRequest, ConversationResponse"` 无错误

---

## Task010 — 更新 api/main.py import 路径

| 项目 | 说明 |
|------|------|
| **描述** | 将所有 import 从旧模块路径更新为新路径 |
| **预计** | 10 分钟 |
| **影响** | 中（改错会导致 ImportError） |
| **依赖** | Task004, Task005, Task006, Task007, Task008 |
| **回滚** | 直接 revert |

**修改文件：** `api/main.py`

**修改内容：**
```python
# 旧 import                                     → 新 import
from agents.agent_orchestrator import (         → from services.ai_service import (
    AgentOrchestrator, Request,                 →     AIService, ConversationRequest,
)                                               → )
from core.intent_recognizer import (            → from core.query_analyzer import (
    IntentRecognizer,                           →     QueryAnalyzer,
    IntentCategory,                             →     QueryCategory,
)                                               → )
from memory.conversation_memory import (        → from memory.conversation_context import (
    MemoryManager, MsgRole,                     →     ConversationContextManager, MsgRole,
)                                               → )
from mcp.tool_manager import (                  → from tools.tool_registry import (
    MCPToolManager, Tool,                       →     ToolRegistry, Tool,
)                                               → )
from mcp.knowledge_base import KnowledgeBase    → from knowledge.knowledge_center import KnowledgeCenter
```

**验证方式：**
- `python -c "import api.main"` 无 ImportError

---

## Task011 — 更新 api/main.py 全局变量 + 端点

| 项目 | 说明 |
|------|------|
| **描述** | 重命名全局变量，新增 `/conversation` 端点，保留 `/chat`（deprecated） |
| **预计** | 20 分钟 |
| **影响** | 🔴 高（涉及请求链路） |
| **依赖** | Task008, Task009, Task010 |
| **回滚** | 直接 revert |

**修改文件：** `api/main.py`

**修改内容：**

1. **全局变量（第 47-51 行）：**
   - `_orchestrator` → `_ai_service`
   - 其他变量名保持不变（`_memory`, `_tool_manager`, `_monitor`, `_evaluator`）

2. **lifespan 初始化：**
   - `AgentOrchestrator(...)` → `AIService(...)`
   - `MemoryManager(...)` → `ConversationContextManager(...)`
   - `MCPToolManager(...)` → `ToolRegistry(...)`
   - `KnowledgeBase(...)` → `KnowledgeCenter(...)`
   - `IntentRecognizer(...)` → `QueryAnalyzer(...)`
   - 变量赋值更新：`_orchestrator` → `_ai_service`

3. **新增端点：**
   ```python
   @app.post("/conversation", response_model=ConversationResponse)
   async def conversation(req: ConversationRequest):
       # 与 /chat 相同逻辑，使用新模型名
   ```

4. **旧端点标记 deprecated：**
   ```python
   @app.post("/chat", response_model=ConversationResponse, deprecated=True)
   async def chat_deprecated(req: ConversationRequest):
       # 转发到 conversation 或复用相同逻辑
   ```

5. **/health 端点：**
   - `_orchestrator` → `_ai_service`
   - 返回的 stats key 从 `agents` 改为 `ai_service`

6. **所有端点内引用更新：**
   - `_orchestrator.run(...)` → `_ai_service.run(...)`
   - `ChatRequest` → `ConversationRequest`
   - `ChatResponse` → `ConversationResponse`

**验证方式：**
- 启动后 `/health` 返回 200
- `/conversation` 返回正确响应
- `/chat` 返回正确响应（含 Deprecation header）

---

## Task012 — 适配 evaluation/evaluator.py

| 项目 | 说明 |
|------|------|
| **描述** | 更新 evaluator 中的 import 和类名引用 |
| **预计** | 10 分钟 |
| **影响** | 低（离线模块） |
| **依赖** | Task007, Task008 |
| **回滚** | 直接 revert |

**修改文件：** `evaluation/evaluator.py`

**修改内容：**
1. import 更新：
   - `from agents.agent_orchestrator import AgentOrchestrator, Request as OrcReq` → `from services.ai_service import AIService, ConversationRequest`
   - `from core.intent_recognizer import IntentRecognizer, IntentCategory` → `from core.query_analyzer import QueryAnalyzer, QueryCategory`
2. 类名引用更新：
   - `AgentOrchestrator` → `AIService`
   - `IntentRecognizer` → `QueryAnalyzer`
   - `IntentCategory` → `QueryCategory`
   - `IntentResult` → `QueryAnalysis`
   - `OrcReq` → `ConversationRequest`
3. `DEFAULT_INTENT_CASES` 中的 `expected_intent` 值更新（如 `query` → `search`）
4. `DEFAULT_DIALOG_CASES` 暂时保持不变（Sprint 3 替换）

**验证方式：**
- `python -c "from evaluation.evaluator import EndToEndEvaluator"` 无错误

---

## Task013 — 适配 monitor/performance_monitor.py

| 项目 | 说明 |
|------|------|
| **描述** | 更新 Monitor 中的 import 和指标名称 |
| **预计** | 10 分钟 |
| **影响** | 低（监控模块） |
| **依赖** | Task005, Task008 |
| **回滚** | 直接 revert |

**修改文件：** `monitor/performance_monitor.py`

**修改内容：**
1. import 更新：
   - `from agents.agent_orchestrator import ...` → `from services.ai_service import AIServiceStats`
   - `from mcp.tool_manager import ...` → `from tools.tool_registry import ToolStats`
2. 指标名更新：
   - `agent_success_rate` → `ai_service_success_rate`
   - `agent_avg_ms` → `ai_service_avg_ms`
   - Prometheus 指标 label 更新
3. 删除路由反馈：删除 `update_routing_penalties()` 调用（因为 ai_service 中该方法已删除）
4. `_generate_routing_suggestions()` → 删除或改为简单建议

**验证方式：**
- `python -c "from monitor.performance_monitor import PerformanceMonitor"` 无错误

---

## Task014 — 删除旧文件：agents/

| 项目 | 说明 |
|------|------|
| **描述** | 删除 `agents/agent_orchestrator.py` 和 `agents/` 目录 |
| **预计** | 2 分钟 |
| **影响** | 低（旧文件已无引用） |
| **依赖** | Task008, Task010, Task011（确认所有 import 已迁移） |
| **回滚** | `git checkout agents/` |

**操作步骤：**
```bash
rm agents/agent_orchestrator.py
rmdir agents/
```

**验证方式：**
- `grep -r "from agents" --include="*.py" .` 无输出

---

## Task015 — 删除旧文件：core/intent_recognizer.py

| 项目 | 说明 |
|------|------|
| **描述** | 删除旧的 `core/intent_recognizer.py` |
| **预计** | 2 分钟 |
| **影响** | 低（已迁移到 query_analyzer.py） |
| **依赖** | Task007, Task010, Task011, Task012 |
| **回滚** | `git checkout core/intent_recognizer.py` |

**操作步骤：**
```bash
rm core/intent_recognizer.py
```

**验证方式：**
- `grep -r "intent_recognizer" --include="*.py" .` 无输出（文档和注释除外）

---

## Task016 — 删除旧文件：memory/conversation_memory.py

| 项目 | 说明 |
|------|------|
| **描述** | 删除旧的 `memory/conversation_memory.py` |
| **预计** | 2 分钟 |
| **影响** | 低（已迁移到 conversation_context.py） |
| **依赖** | Task006, Task010, Task011 |
| **回滚** | `git checkout memory/conversation_memory.py` |

**操作步骤：**
```bash
rm memory/conversation_memory.py
```

**验证方式：**
- `grep -r "conversation_memory" --include="*.py" .` 无输出

---

## Task017 — 删除旧文件：mcp/

| 项目 | 说明 |
|------|------|
| **描述** | 删除 `mcp/tool_manager.py`、`mcp/knowledge_base.py` 和 `mcp/` 目录 |
| **预计** | 2 分钟 |
| **影响** | 低（已迁移到 tools/ 和 knowledge/） |
| **依赖** | Task004, Task005, Task010, Task011 |
| **回滚** | `git checkout mcp/` |

**操作步骤：**
```bash
rm mcp/tool_manager.py
rm mcp/knowledge_base.py
rmdir mcp/
```

**验证方式：**
- `grep -r "from mcp" --include="*.py" .` 无输出

---

## Task018 — 清理 __pycache__

| 项目 | 说明 |
|------|------|
| **描述** | 清空所有 Python 编译缓存 |
| **预计** | 2 分钟 |
| **影响** | 无（缓存可重新生成） |
| **依赖** | Task014, Task015, Task016, Task017 |
| **回滚** | 运行 `python -m compileall .` 即可重新生成 |

**操作步骤：**
```bash
find . -type d -name "__pycache__" -exec rm -rf {} +
find . -name "*.pyc" -delete
```

---

## Task019 — 全量验证测试

| 项目 | 说明 |
|------|------|
| **描述** | 启动系统并逐一验证所有 9 个端点 |
| **预计** | 15 分钟 |
| **影响** | 无（验证任务） |
| **依赖** | Task001 ~ Task018 |
| **回滚** | 无需回滚 |

**验证清单：**

| # | 测试 | 命令 | 预期 |
|---|------|------|------|
| 1 | 编译检查 | `python -m compileall . -q` | 无错误 |
| 2 | 启动 | `python api/main.py` | 无 ImportError |
| 3 | `/health` | `curl localhost:8000/health` | 200, Banner 无"客服" |
| 4 | `/conversation` | `curl -X POST localhost:8000/conversation -H 'Content-Type: application/json' -d '{"message":"你好"}'` | 200, 正常回复 |
| 5 | `/chat` | `curl -X POST localhost:8000/chat -H 'Content-Type: application/json' -d '{"message":"你好"}'` | 200, Deprecation header |
| 6 | `/search` | `curl -X POST "localhost:8000/search?query=退款&top_k=3"` | 200, 返回结果 |
| 7 | `/knowledge/stats` | `curl localhost:8000/knowledge/stats` | 200 |
| 8 | `/knowledge/add` | `curl -X POST localhost:8000/knowledge/add -H 'Content-Type: application/json' -d '{"documents":[{"title":"test","content":"test content"}]}'` | 200 |
| 9 | `/monitor` | `curl localhost:8000/monitor` | 200 |
| 10 | `/metrics` | `curl localhost:8000/metrics` | 200 |
| 11 | `/eval/run` | `curl -X POST localhost:8000/eval/run -H 'Content-Type: application/json' -d '{}'` | 200 |
| 12 | CLI | `echo "你好" \| python api/main.py --cli` | 正常交互 |

---

## Task020 — 更新 .env 配置注释

| 项目 | 说明 |
|------|------|
| **描述** | 将 `.env` 和 `.env.example` 中的客服相关注释替换为知识管理语境 |
| **预计** | 5 分钟 |
| **影响** | 极低（仅注释） |
| **依赖** | Task019 |
| **回滚** | 直接 revert |

**修改文件：** `.env`, `.env.example`

**修改内容：**
- 搜索 `客服` → 替换为 `知识管理` 或 `Knowledge Hub`
- 确认所有配置 key 不变

---

## Task021 — 去客服化：其他配置文件

| 项目 | 说明 |
|------|------|
| **描述** | 检查并更新 docker-compose.yml、Dockerfile、prometheus.yml 中的客服文案 |
| **预计** | 10 分钟 |
| **影响** | 极低（仅注释/标签） |
| **依赖** | Task019 |
| **回滚** | 直接 revert |

**修改文件：**
- `docker-compose.yml`：注释中的 `智能客服系统` → `团队知识管理平台`
- `Dockerfile`：同上
- `config/prometheus.yml`：`cluster: 'echomind'` → `cluster: 'knowledge-hub'`（可选）
- 部署脚本（`build-image.sh` 等）中的注释

---

## Task022 — 更新相关文档

| 项目 | 说明 |
|------|------|
| **描述** | 更新 .ai/prompts/ 和 CLAUDE.md（如存在）中对模块的引用 |
| **预计** | 10 分钟 |
| **影响** | 极低（文档） |
| **依赖** | Task019 |
| **回滚** | 直接 revert |

**操作内容：**
- 创建 `CLAUDE.md`（如不存在）记录新架构
- 在 `data/demo_docs/` 中标记旧文档为 `_deprecated_customer_service_*`（不删除）

---

# 推荐开发顺序

```
第1轮（并行，互不依赖）— 约 1h
  ├── Task001  准备与备份              (10min)
  ├── Task002  Banner去客服化          (5min)
  ├── Task003  新建目录                (2min)
  ├── Task006  conversation_context    (20min)
  └── Task007  query_analyzer          (25min)

第2轮（依赖第1轮）— 约 1h
  ├── Task004  knowledge_center        (15min)
  ├── Task005  tool_registry           (15min)
  └── Task008  ai_service              (30min)

第3轮（依赖第2轮）— 约 40min
  ├── Task009  Pydantic模型改名         (10min)
  ├── Task010  import路径更新           (10min)
  └── Task011  全局变量+端点改造         (20min)

第4轮（依赖第3轮）— 约 20min
  ├── Task012  evaluator适配           (10min)
  └── Task013  monitor适配             (10min)

第5轮（依赖第4轮）— 约 10min
  ├── Task014  删除 agents/            (2min)
  ├── Task015  删除 intent_recognizer  (2min)
  ├── Task016  删除 conversation_memory(2min)
  └── Task017  删除 mcp/               (2min)

第6轮（依赖第5轮）— 约 20min
  ├── Task018  清理__pycache__          (2min)
  └── Task019  全量验证                (15min)

第7轮（依赖第6轮）— 约 25min
  ├── Task020  .env配置更新             (5min)
  ├── Task021  配置文件去客服化          (10min)
  └── Task022  文档更新                (10min)

─────────────────────────────────────
总计：约 6 轮，~6h（含验证时间 ~12h）
```

---

## 每个 Commit 的格式约定

```
<type>: <简短描述>

Task: TASK-XXX
影响: 低/中/高
验证: <验证命令或方法>
```

示例：
```
refactor: rename KnowledgeBase to KnowledgeCenter in knowledge/knowledge_center.py

Task: TASK-004
影响: 低
验证: python -c "from knowledge.knowledge_center import KnowledgeCenter"
```
