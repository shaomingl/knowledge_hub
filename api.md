# Knowledge Hub API 文档

> Knowledge Hub — 团队知识管理平台 API 文档

## 目录

- [项目简介](#项目简介)
- [API 概述](#api-概述)
- [认证说明](#认证说明)
- [响应格式](#响应格式)
- [错误码](#错误码)
- [API 接口](#api-接口)
  - [工作空间管理 (Workspace)](#工作空间管理-workspace)
  - [知识集合管理 (Collection)](#知识集合管理-collection)
  - [文档管理 (Document)](#文档管理-document)
  - [文档处理 (Processing)](#文档处理-processing)
  - [混合检索 (Search)](#混合检索-search)
  - [知识问答 (Chat)](#知识问答-chat)
  - [监控 (Monitor)](#监控-monitor)
  - [评测 (Eval)](#评测-eval)
  - [知识库导入 (Knowledge)](#知识库导入-knowledge)
  - [主对话接口 (Conversation)](#主对话接口-conversation)
  - [健康检查 (Health)](#健康检查-health)
- [典型调用链路](#典型调用链路)
- [附录](#附录)

## 项目简介

Knowledge Hub 是一个企业知识管理平台，提供文档管理、智能检索、知识问答等功能。本 API 文档详细描述了平台提供的所有 RESTful API 接口。

## API 概述

| 模块 | 路径前缀 | 核心功能 | API 数量 |
|------|----------|----------|----------|
| Workspace | `/api/v1/workspaces` | 工作空间 CRUD + 成员管理 | 9 |
| Collection | `/api/v1/collections` | 知识集合 CRUD + 移动 | 6 |
| Document | `/api/v1/documents` | 文档 CRUD + 状态更新 | 6 |
| Processing | `/api/v1/documents/{id}/process` | 文档处理流水线 | 2 |
| Search | `/api/v1/search` | 混合检索 | 1 |
| Chat | `/api/v1/chat` | RAG 问答（完整 + 流式） | 2 |
| Monitor | `/monitor` | 监控 + 指标 | 2 |
| Eval | `/eval/run` | 端到端评测 | 1 |
| Knowledge | `/knowledge` | 简化版知识导入 | 3 |
| Conversation | `/conversation` | 主对话接口 | 2 |
| Health | `/live`、`/ready`、`/health` | 存活与依赖就绪检查 | 3 |

**总计**：约 35 个 API 接口

## 认证说明

模块化 `/api/v1` 接口使用开发期身份头 `X-User-ID`。未传时默认为 `default_user`：

```bash
curl -H "X-User-ID: user-123" http://localhost:8000/api/v1/workspaces
```

这不是生产级认证。正式部署前应将 `get_current_user` 替换为 JWT 或 OIDC 校验。

根路径下会调用 LLM 或修改全局知识库的 `/conversation`、`/search`、`/knowledge/add`、`/knowledge/upload`、`/eval/run` 使用额外访问保护：

```bash
curl -H "X-API-Key: $API_ACCESS_KEY" -H "X-User-ID: user-123" \
  http://localhost:8000/search?query=Redis
```

生产环境未配置 `API_ACCESS_KEY` 时，这些接口返回 `503`；密钥错误时返回 `401`。

## 响应格式

### 成功响应

```json
{
  "code": 0,
  "message": "操作成功",
  "data": {
    "items": [],
    "pagination": {
      "page": 1,
      "page_size": 20,
      "total": 100,
      "total_pages": 5
    }
  }
}
```

### 失败响应

```json
{
  "code": 1001,
  "message": "没有需要更新的字段",
  "data": null
}
```

## 错误码

| 错误码 | 描述 | HTTP 状态码 |
|--------|------|-------------|
| 0 | 成功 | 200 |
| 1001 | 没有需要更新的字段 | 400 |
| 1002 | 资源不存在 | 404 |
| 1003 | 名称冲突 | 409 |
| 1004 | 非法操作或资源非空 | 422 |
| 2002 | 权限不足 | 403 |
| 500 | 服务器错误 | 500 |
| 503 | 服务未就绪 | 503 |

---

## API 接口

### 工作空间管理 (Workspace)

#### 获取工作空间列表

```
GET /api/v1/workspaces
```

**请求参数**：

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| page | int | 否 | 页码，默认 1 |
| page_size | int | 否 | 每页数量，默认 20，最大 100 |
| keyword | string | 否 | 搜索关键词 |
| role | string | 否 | 角色筛选 |

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "",
  "data": [
    {
      "id": "665a1b2c3d4e5f6a7b8c9d0e",
      "name": "研发团队知识库",
      "description": "研发团队的技术文档",
      "owner_id": "user123",
      "visibility": "private",
      "created_at": "2026-01-01T00:00:00Z",
      "updated_at": "2026-01-01T00:00:00Z"
    }
  ],
  "pagination": {
    "page": 1,
    "page_size": 20,
    "total": 1
  }
}
```

#### 创建工作空间

```
POST /api/v1/workspaces
```

**请求体**：

```json
{
  "name": "研发团队知识库",
  "description": "研发团队的技术文档",
  "visibility": "private"
}
```

**参数说明**：

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| name | string | 是 | 工作空间名称 |
| description | string | 否 | 工作空间描述 |
| visibility | string | 否 | 可见性：private/public，默认 private |

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "Workspace 创建成功",
  "data": {
    "id": "665a1b2c3d4e5f6a7b8c9d0e",
    "name": "研发团队知识库",
    "description": "研发团队的技术文档",
    "owner_id": "user123",
    "visibility": "private",
    "created_at": "2026-01-01T00:00:00Z"
  }
}
```

#### 获取工作空间详情

```
GET /api/v1/workspaces/{workspace_id}
```

**路径参数**：

| 参数 | 类型 | 说明 |
|------|------|------|
| workspace_id | string | 工作空间 ID |

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "",
  "data": {
    "id": "665a1b2c3d4e5f6a7b8c9d0e",
    "name": "研发团队知识库",
    "description": "研发团队的技术文档",
    "owner_id": "user123",
    "visibility": "private",
    "member_count": 5,
    "collection_count": 3,
    "created_at": "2026-01-01T00:00:00Z",
    "updated_at": "2026-01-01T00:00:00Z"
  }
}
```

#### 更新工作空间

```
PUT /api/v1/workspaces/{workspace_id}
```

**请求体**：

```json
{
  "name": "更新后的名称",
  "description": "更新后的描述"
}
```

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "Workspace 已更新",
  "data": { ... }
}
```

#### 删除工作空间

```
DELETE /api/v1/workspaces/{workspace_id}?force=false
```

**查询参数**：

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| force | boolean | false | 是否强制删除（非空空间需强制删除） |

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "Workspace 已删除",
  "data": null
}
```

#### 获取成员列表

```
GET /api/v1/workspaces/{workspace_id}/members
```

**查询参数**：

| 参数 | 类型 | 说明 |
|------|------|------|
| role | string | 角色筛选 |

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "",
  "data": [
    {
      "user_id": "user123",
      "role": "owner",
      "joined_at": "2026-01-01T00:00:00Z"
    }
  ]
}
```

#### 邀请成员

```
POST /api/v1/workspaces/{workspace_id}/members
```

**请求体**：

```json
{
  "user_id": "user456",
  "role": "editor"
}
```

**角色说明**：

| 角色 | 说明 |
|------|------|
| owner | 所有者 |
| admin | 管理员 |
| editor | 编辑者 |
| viewer | 查看者 |

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "成员已邀请",
  "data": { ... }
}
```

#### 修改成员角色

```
PUT /api/v1/workspaces/{workspace_id}/members/{target_user_id}
```

**请求体**：

```json
{
  "role": "admin"
}
```

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "角色已更新",
  "data": { ... }
}
```

#### 移除成员

```
DELETE /api/v1/workspaces/{workspace_id}/members/{target_user_id}
```

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "成员已移除",
  "data": null
}
```

---

### 知识集合管理 (Collection)

#### 获取集合列表

```
GET /api/v1/workspaces/{workspace_id}/collections
```

**请求参数**：

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| page | int | 否 | 页码，默认 1 |
| page_size | int | 否 | 每页数量，默认 20 |
| keyword | string | 否 | 搜索关键词 |

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "",
  "data": [
    {
      "id": "665a1b2c3d4e5f6a7b8c9d0f",
      "name": "技术文档",
      "description": "研发团队的技术文档",
      "workspace_id": "665a1b2c3d4e5f6a7b8c9d0e",
      "document_count": 10,
      "created_at": "2026-01-01T00:00:00Z"
    }
  ],
  "pagination": { ... }
}
```

#### 创建集合

```
POST /api/v1/workspaces/{workspace_id}/collections
```

**请求体**：

```json
{
  "name": "技术文档",
  "description": "研发团队的技术文档",
  "icon": "📚",
  "sort": 1
}
```

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "Collection 创建成功",
  "data": { ... }
}
```

#### 获取集合详情

```
GET /api/v1/collections/{collection_id}
```

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "",
  "data": {
    "id": "665a1b2c3d4e5f6a7b8c9d0f",
    "name": "技术文档",
    "description": "研发团队的技术文档",
    "workspace_id": "665a1b2c3d4e5f6a7b8c9d0e",
    "document_count": 10,
    "created_at": "2026-01-01T00:00:00Z",
    "updated_at": "2026-01-01T00:00:00Z"
  }
}
```

#### 更新集合

```
PUT /api/v1/collections/{collection_id}
```

**请求体**：

```json
{
  "name": "更新后的名称",
  "description": "更新后的描述"
}
```

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "Collection 已更新",
  "data": { ... }
}
```

#### 删除集合

```
DELETE /api/v1/collections/{collection_id}?force=false
```

**查询参数**：

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| force | boolean | false | 是否强制删除（含文档的集合需强制删除） |

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "Collection 已删除",
  "data": null
}
```

#### 移动集合

```
PATCH /api/v1/collections/{collection_id}/move
```

**请求体**：

```json
{
  "target_workspace_id": "665a1b2c3d4e5f6a7b8c9d10"
}
```

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "Collection 已移动",
  "data": { ... }
}
```

---

### 文档管理 (Document)

#### 获取文档列表

```
GET /api/v1/collections/{collection_id}/documents
```

**请求参数**：

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| page | int | 否 | 页码，默认 1 |
| page_size | int | 否 | 每页数量，默认 20 |
| keyword | string | 否 | 搜索关键词 |
| status | string | 否 | 状态筛选：uploaded/parsing/indexed/failed |
| author | string | 否 | 作者筛选 |

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "",
  "data": [
    {
      "id": "665a1b2c3d4e5f6a7b8c9d11",
      "title": "Redis 配置指南",
      "collection_id": "665a1b2c3d4e5f6a7b8c9d0f",
      "status": "indexed",
      "author_id": "user123",
      "chunk_count": 5,
      "created_at": "2026-01-01T00:00:00Z"
    }
  ],
  "pagination": { ... }
}
```

#### 创建文档

```
POST /api/v1/collections/{collection_id}/documents
```

**请求体**：

```json
{
  "title": "Redis 配置指南",
  "content": "# Redis 配置指南\n\n本文介绍 Redis 的配置方法...",
  "file_name": "redis_config.md",
  "file_type": "md",
  "file_size": 1024
}
```

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "Document 创建成功",
  "data": { ... }
}
```

#### 获取文档详情

```
GET /api/v1/documents/{document_id}
```

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "",
  "data": {
    "id": "665a1b2c3d4e5f6a7b8c9d11",
    "title": "Redis 配置指南",
    "content": "# Redis 配置指南...",
    "collection_id": "665a1b2c3d4e5f6a7b8c9d0f",
    "status": "indexed",
    "author_id": "user123",
    "chunk_count": 5,
    "version": 1,
    "created_at": "2026-01-01T00:00:00Z",
    "updated_at": "2026-01-01T00:00:00Z"
  }
}
```

#### 更新文档

```
PUT /api/v1/documents/{document_id}
```

**请求体**：

```json
{
  "title": "更新后的标题",
  "content": "更新后的内容..."
}
```

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "Document 已更新",
  "data": { ... }
}
```

#### 删除文档

```
DELETE /api/v1/documents/{document_id}
```

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "Document 已删除",
  "data": null
}
```

#### 更新文档状态

```
PATCH /api/v1/documents/{document_id}/status
```

**请求体**：

```json
{
  "status": "indexed",
  "error_message": ""
}
```

**状态说明**：

| 状态 | 说明 |
|------|------|
| uploaded | 已上传 |
| parsing | 解析中 |
| indexed | 已索引 |
| failed | 失败 |

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "状态已更新",
  "data": { ... }
}
```

---

### 文档处理 (Processing)

#### 触发文档处理流水线

```
POST /api/v1/documents/{document_id}/process
```

**请求体**：

```json
{
  "file_type": "md"
}
```

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "处理完成",
  "data": {
    "document_id": "665a1b2c3d4e5f6a7b8c9d11",
    "status": "indexed",
    "chunk_count": 5,
    "char_count": 1000
  }
}
```

#### 查看文档切片

```
GET /api/v1/documents/{document_id}/chunks
```

**请求参数**：

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| page | int | 否 | 页码，默认 1 |
| page_size | int | 否 | 每页数量，默认 50 |

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "",
  "data": [
    {
      "chunk_id": "chunk_001",
      "document_id": "665a1b2c3d4e5f6a7b8c9d11",
      "content": "Redis 配置指南...",
      "index": 0,
      "metadata": {
        "title": "Redis 配置指南"
      }
    }
  ],
  "pagination": { ... }
}
```

---

### 混合检索 (Search)

#### 混合检索

```
POST /api/v1/search
```

**请求体**：

```json
{
  "query": "Redis 哨兵怎么配置",
  "workspace_id": "665a1b2c3d4e5f6a7b8c9d0e",
  "top_k": 5,
  "tags": ["技术", "数据库"],
  "enable_rerank": true
}
```

**参数说明**：

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| query | string | 是 | 用户查询 |
| workspace_id | string | 是 | 工作空间 ID |
| top_k | int | 否 | 返回数量，默认 5 |
| tags | array | 否 | 标签筛选 |
| enable_rerank | boolean | 否 | 是否启用精排，默认 true |

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "",
  "data": {
    "query": "Redis 哨兵怎么配置",
    "chunks": [
      {
        "chunk_id": "chunk_001",
        "document": "Redis 哨兵模式需要配置 sentinel.conf 文件...",
        "score": 0.95,
        "metadata": {
          "title": "Redis 配置指南"
        }
      }
    ],
    "citations": [...],
    "fusion_scores": [0.95, 0.88, 0.75],
    "reranked": true,
    "retrieval_latency_ms": 250.0
  }
}
```

---

### 知识问答 (Chat)

#### 知识问答（完整响应）

```
POST /api/v1/chat
```

**请求体**：

```json
{
  "question": "婚假怎么申请？",
  "workspace_id": "665a1b2c3d4e5f6a7b8c9d0e",
  "top_k": 5,
  "enable_rerank": true,
  "conversation_id": "conv_abc123"
}
```

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "",
  "data": {
    "conversation_id": "conv_abc123",
    "answer": "根据《员工手册》规定，申请婚假需提前15天提交书面申请，并附上结婚证复印件...",
    "citations": [
      {
        "chunk_id": "chunk_001",
        "document_title": "员工手册",
        "relevance_score": 0.95
      }
    ],
    "chunks_used": 2,
    "model": "claude-3-5-sonnet",
    "total_tokens": 1500,
    "prompt_tokens": 1200,
    "completion_tokens": 300,
    "latency_ms": 520.0,
    "retrieval_latency_ms": 250.0
  }
}
```

#### 流式知识问答

```
POST /api/v1/chat/stream
```

**请求体**：同 `/api/v1/chat`

**响应格式**：Server-Sent Events (SSE)

```
data: {"type": "meta", "conversation_id": "conv_abc123", "citations": [...], "chunks_used": 2}

data: {"type": "token", "content": "根据"}

data: {"type": "token", "content": "《员工手册》"}

data: {"type": "done", "latency_ms": 520.0, "model": "claude-3-5-sonnet", "total_tokens": 1500, "answer": "根据《员工手册》规定..."}
```

---

### 监控 (Monitor)

#### 获取监控摘要

```
GET /monitor
```

**响应示例**：

```json
{
  "ai_service": {
    "success_rate": 0.99,
    "avg_latency_ms": 450,
    "total_requests": 1000
  },
  "tool_calls": {
    "success_rate": 0.98,
    "avg_latency_ms": 200,
    "total_requests": 500
  },
  "errors": {
    "count": 0,
    "last_error": null
  },
  "uptime": "2d 15h 30m"
}
```

#### Prometheus 指标

```
GET /metrics
```

**响应格式**：Prometheus 格式的指标数据

---

### 评测 (Eval)

#### 运行评测

```
POST /eval/run
```

**请求体**：

```json
{
  "intent_cases": [
    {
      "message": "如何配置 Redis？",
      "expected_intent": "question"
    }
  ],
  "dialog_cases": [
    {
      "question": "Docker 和 Kubernetes 选哪个？"
    }
  ]
}
```

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "",
  "data": {
    "pass_rate": 0.95,
    "total": 10,
    "passed": 9,
    "avg_scores": {
      "relevance": 0.92,
      "accuracy": 0.88,
      "completeness": 0.85,
      "helpfulness": 0.89
    },
    "regressions": [],
    "recommendations": ["所有指标均达标，继续保持"],
    "results": [...]
  }
}
```

---

### 知识库导入 (Knowledge)

#### 批量导入文档

```
POST /knowledge/add
```

**请求体**：

```json
{
  "documents": [
    {
      "title": "文档1",
      "content": "文档1的内容..."
    },
    {
      "title": "文档2",
      "content": "文档2的内容..."
    }
  ]
}
```

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "Successfully imported 10 chunks",
  "data": {
    "added_chunks": 10,
    "total_chunks": 100
  }
}
```

#### 上传文件导入

```
POST /knowledge/upload
```

**请求参数**：

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| file | file | 是 | 文件（支持 .txt/.md/.json，最大 10MB） |

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "File employee_manual.pdf imported successfully",
  "data": {
    "added_chunks": 50,
    "total_chunks": 150
  }
}
```

#### 获取知识库统计

```
GET /knowledge/stats
```

**响应示例**：

```json
{
  "success": true,
  "code": 0,
  "message": "",
  "data": {
    "total_chunks": 150
  }
}
```

---

### 主对话接口 (Conversation)

#### 主对话接口

```
POST /conversation
```

**请求体**：

```json
{
  "message": "婚假怎么申请？",
  "user_id": "user123",
  "conv_id": "conv_abc123"
}
```

**响应示例**：

```json
{
  "conv_id": "conv_abc123",
  "response": "根据《员工手册》规定，申请婚假需提前15天提交书面申请...",
  "query_category": "question",
  "latency_ms": 520.0,
  "knowledge_used": true
}
```

#### 已废弃接口

```
POST /chat (deprecated)
```

> 请使用 `/conversation` 接口

---

### 健康检查 (Health)

#### 存活检查

```
GET /live
```

只表示应用进程仍在运行，固定返回 `200`。

#### 就绪检查

```
GET /health
```

`GET /ready` 与 `/health` 语义相同。它会检查 MongoDB、Redis、会话 ChromaDB、知识库 ChromaDB、Workspace 向量库和 AI 服务。任一必要组件不可用时返回 `503`，并在 `components` 中给出状态。

**响应示例**：

```json
{
  "status": "ready",
  "components": {
    "ai_service": {"ok": true},
    "mongodb": {"ok": true},
    "redis": {"ok": true, "mode": "redis"},
    "conversation_chroma": {"ok": true, "mode": "server"},
    "knowledge_chroma": {"ok": true, "mode": "server"},
    "workspace_vectors": {"ok": true, "mode": "chroma"}
  }
}
```

---

## 典型调用链路

### 场景 1：上传文档并提问

```
POST /api/v1/collections/{id}/documents      → 创建文档
POST /api/v1/documents/{id}/process           → 触发处理流水线
POST /api/v1/chat                             → 知识问答
```

### 场景 2：简化导入并提问

```
POST /knowledge/upload                        → 上传文件
POST /conversation                            → 对话（自动检索知识库）
```

### 场景 3：系统运维

```
GET /health                                   → 健康检查
GET /monitor                                  → 监控摘要
GET /metrics                                  → Prometheus 指标
POST /eval/run                                → 运行评测
```

---

## 附录

### 权限说明

| 操作 | 所需权限 |
|------|----------|
| 查看工作空间/集合/文档 | 空间成员 |
| 创建工作空间 | 登录用户 |
| 创建/更新/删除集合 | Admin/Owner |
| 创建文档 | Editor/Admin/Owner |
| 更新/删除文档 | 作者/Admin/Owner |
| 邀请/管理成员 | Admin/Owner |
| 删除工作空间/集合 | Owner |

### 数据模型

#### Workspace

```json
{
  "id": "string",
  "name": "string",
  "description": "string",
  "owner_id": "string",
  "visibility": "private|public",
  "member_count": "int",
  "collection_count": "int",
  "created_at": "datetime",
  "updated_at": "datetime"
}
```

#### Collection

```json
{
  "id": "string",
  "name": "string",
  "description": "string",
  "workspace_id": "string",
  "document_count": "int",
  "icon": "string",
  "sort": "int",
  "created_at": "datetime",
  "updated_at": "datetime"
}
```

#### Document

```json
{
  "id": "string",
  "title": "string",
  "content": "string",
  "collection_id": "string",
  "status": "uploaded|parsing|indexed|failed",
  "author_id": "string",
  "chunk_count": "int",
  "version": "int",
  "file_name": "string",
  "file_type": "string",
  "file_size": "int",
  "created_at": "datetime",
  "updated_at": "datetime"
}
```

### 环境变量

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| API_HOST | API 主机 | 0.0.0.0 |
| API_PORT | API 端口 | 8000 |
| API_ACCESS_KEY | 根路径写入/LLM 接口访问密钥 | 生产环境必填 |
| APP_ENV | 运行环境 | development |
| REDIS_URL | Redis 连接地址 | redis://localhost:6379/0 |
| CHROMA_HOST | ChromaDB 主机 | localhost |
| CHROMA_PORT | ChromaDB 端口 | 8000 |
| ANTHROPIC_API_KEY | Anthropic API Key | - |
| ANTHROPIC_MODEL | 模型名称 | claude-3-5-sonnet-20241022 |
| EMBEDDING_MODEL | 向量模型 | sentence-transformers/all-MiniLM-L6-v2 |
| RERANK_MODEL | 重排模型 | cross-encoder/ms-marco-MiniLM-L-6-v2 |
| PROMETHEUS_PORT | Prometheus 端口 | 0（不启用） |
| MONITOR_INTERVAL | 监控间隔（秒） | 10 |

### 启动方式

```bash
# 开发模式
python -m api.main

# CLI 模式
python -m api.main --cli

# Docker 部署
docker-compose up -d
```

---

**文档版本**：v2.0.0  
**最后更新**：2026-07-19
