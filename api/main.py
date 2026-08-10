"""
Knowledge Hub 团队知识管理平台 — FastAPI 入口

启动时打印 Knowledge Hub 标识图案。
所有核心组件在 lifespan 中通过 AppContainer 统一初始化。
"""

import asyncio
import logging
import os
import pathlib
import sys
import uuid
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

# 将项目根目录加入 sys.path，确保无论从哪里执行都能找到各模块
_ROOT = str(pathlib.Path(__file__).parent.parent.resolve())
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import uvicorn
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request, Response, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from motor.motor_asyncio import AsyncIOMotorClient
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel

load_dotenv()

# ── Centralized Logging ──────────────────────────────────────────────────────
from core.logging_config import setup_logging

setup_logging()
logger = logging.getLogger(__name__)

BANNER = r"""
    [..]  [..]  [..]
   ====================
   ===  Knowledge Hub ===
   === 团队知识管理平台 ===
   ====================
    [..]  [..]  [..]
"""

# ── Global DI container ─────────────────────────────────────────────────────
from core.dependencies import init_container, shutdown_container, get_container


# ── 请求/响应模型 ─────────────────────────────────────────────────────────────
class ConversationRequest(BaseModel):
    message:     str
    user_id:     str = "anonymous"
    conv_id:     Optional[str] = None


class ConversationResponse(BaseModel):
    conv_id:         str
    response:        str
    query_category:  str = "other"
    latency_ms:      float
    knowledge_used:  bool = False


class DocInput(BaseModel):
    """单篇文档输入。"""
    title:   str
    content: str


class BatchDocInput(BaseModel):
    """批量文档导入请求体。"""
    documents: List[DocInput]


class EvalIntentInput(BaseModel):
    """查询分析评测用例。"""
    message: str
    expected_intent: str
    context: Optional[Dict[str, Any]] = None


class EvalDialogInput(BaseModel):
    """对话质量评测用例。"""
    question: Optional[str] = None
    turns: Optional[List[str]] = None
    user_id: Optional[str] = None
    conv_id: Optional[str] = None


class EvalRunInput(BaseModel):
    """评测请求。"""
    intent_cases: Optional[List[EvalIntentInput]] = None
    dialog_cases: Optional[List[EvalDialogInput]] = None


# ── Lifespan ───────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize all services via AppContainer, start monitor, then yield."""
    print(BANNER, flush=True)

    # Initialize the centralized DI container
    container = await init_container()

    # MongoDB powers the modular /api/v1 workspace APIs. Keep the lightweight
    # knowledge routes available when MongoDB is temporarily unavailable.
    mongo_client = AsyncIOMotorClient(
        os.getenv("MONGODB_URL", "mongodb://localhost:27017"),
        serverSelectionTimeoutMS=3000,
    )
    app.state.mongo_client = mongo_client
    app.state.db = mongo_client[os.getenv("MONGODB_DB", "knowledge_hub")]
    app.state.mongo_ready = False
    app.state.mongo_indexes_ready = False
    app.state.mongo_last_check = 0.0
    app.state.mongo_readiness_lock = asyncio.Lock()
    from routers._common import refresh_mongo_readiness

    if await refresh_mongo_readiness(app, force=True):
        logger.info("MongoDB connected and indexes initialized")
    else:
        logger.warning("MongoDB unavailable; /api/v1 routes will retry automatically")

    from evaluation.evaluator import EndToEndEvaluator
    from monitor.performance_monitor import PerformanceMonitor

    # Start performance monitor (optional Prometheus)
    prom_port = int(os.getenv("PROMETHEUS_PORT", "0")) or None
    monitor = PerformanceMonitor(
        orchestrator=container.ai_service,
        tool_manager=container.tool_registry,
        interval_s=float(os.getenv("MONITOR_INTERVAL", "10")),
        webhook_url=os.getenv("ALERT_WEBHOOK_URL") or None,
        prometheus_port=prom_port,
    )
    await monitor.start()
    container.monitor = monitor

    # Initialize evaluator
    evaluator = EndToEndEvaluator(
        orchestrator=container.ai_service,
        analyzer=container.query_analyzer,
        api_key=container.config["api_key"],
        base_url=container.config.get("base_url"),
        model=container.config["model"],
        baseline_path=os.getenv("EVAL_BASELINE_PATH", "/app/data/eval/baseline.json"),
    )
    container.evaluator = evaluator

    logger.info("Knowledge Hub is ready")
    yield

    # Shutdown
    await monitor.stop()
    await shutdown_container()
    mongo_client.close()
    logger.info("Knowledge Hub shut down")


# ── FastAPI App ────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Knowledge Hub — 团队知识管理平台",
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/docs",
)

# 注册全局异常处理器
from api.exceptions import ServiceError, register_exception_handlers
register_exception_handlers(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS", "http://localhost:3000,http://localhost:5173"
        ).split(",")
        if origin.strip()
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Modular team-knowledge APIs.
from routers.chat_router import router as chat_router
from routers.collection_router import router as collection_router
from routers.document_router import router as document_router
from routers.processing_router import router as processing_router
from routers.search_router import router as search_router
from routers.workspace_router import router as workspace_router
from routers._common import require_api_access

for api_router in (
    workspace_router,
    collection_router,
    document_router,
    processing_router,
    search_router,
    chat_router,
):
    app.include_router(api_router)


# ── Helper: access container from route handlers ──────────────────────────────

def _container():
    return get_container()


# ── Routes ─────────────────────────────────────────────────────────────────────

async def _readiness_payload(request: Request) -> tuple[dict, bool]:
    from routers._common import get_vector_repository, refresh_mongo_readiness

    container = _container()
    mongo_ok = await refresh_mongo_readiness(request, force=True)
    memory = await container.conversation_ctx.health_status()
    knowledge = await container.knowledge_center.health_status()
    workspace_vectors = await get_vector_repository().health_status()
    components = {
        "ai_service": {"ok": container.ai_service is not None},
        "mongodb": {"ok": mongo_ok},
        "redis": memory["redis"],
        "conversation_chroma": memory["chroma"],
        "knowledge_chroma": knowledge,
        "workspace_vectors": workspace_vectors,
    }
    ready = all(component.get("ok", False) for component in components.values())
    return {"status": "ready" if ready else "not_ready", "components": components}, ready


@app.get("/live")
async def liveness():
    """Process liveness only; it does not imply dependency readiness."""
    return {"status": "alive"}


@app.get("/ready")
@app.get("/health")
async def readiness(request: Request):
    """Dependency-aware readiness check used by containers and load balancers."""
    payload, ready = await _readiness_payload(request)
    return JSONResponse(payload, status_code=200 if ready else 503)


@app.post("/conversation", response_model=ConversationResponse)
async def conversation(
    req: ConversationRequest,
    actor: str = Depends(require_api_access),
):
    """
    主对话接口（Knowledge Hub）。完整流程：
      上下文读取 → RAG 知识检索 → AI Service 调用 → 记忆写入
    """
    container = _container()
    if container.ai_service is None or container.conversation_ctx is None:
        raise HTTPException(503, "Service not ready")

    from memory.conversation_context import MsgRole

    conv_id = req.conv_id or str(uuid.uuid4())

    # 1. 读取上下文
    mem_ctx = await container.conversation_ctx.get_context(actor, conv_id, query=req.message)

    # 2. 构建对话历史
    history = [
        {"role": m.role.value, "content": m.content}
        for m in mem_ctx.recent_messages[-5:]
    ] if mem_ctx.recent_messages else None

    knowledge_text, knowledge_used = await _build_knowledge_context(req.message)
    context_parts = [mem_ctx.to_prompt_text()]
    if knowledge_text:
        context_parts.append(knowledge_text)
    full_context = "\n\n".join(part for part in context_parts if part)

    # 3. 执行 AI Service
    result = await container.ai_service.chat(
        message=req.message,
        context=full_context,
        history=history,
    )

    # 4. 写入记忆
    await container.conversation_ctx.add_message(actor, conv_id, MsgRole.USER, req.message)
    await container.conversation_ctx.add_message(actor, conv_id, MsgRole.ASSISTANT, result.content)

    return ConversationResponse(
        conv_id=conv_id,
        response=result.content,
        latency_ms=round(result.latency_ms, 1),
        knowledge_used=knowledge_used,
    )


# DEPRECATED: Sprint 2 移除，请使用 /conversation
@app.post("/chat", response_model=ConversationResponse, deprecated=True)
async def chat_deprecated(
    req: ConversationRequest,
    actor: str = Depends(require_api_access),
):
    """已废弃：请使用 POST /conversation"""
    return await conversation(req, actor)


async def _build_knowledge_context(message: str, top_k: int = 3) -> tuple[str, bool]:
    """
    为对话主链路构建 RAG 知识上下文。
    复用 ToolRegistry 的查询改写、并行召回、重排、fallback 能力。
    """
    container = _container()
    if container.tool_registry is None:
        return "", False
    if not _should_use_knowledge(message):
        return "", False
    try:
        result = await container.tool_registry.search_with_rewrite("knowledge_search", message, top_k=top_k)
        if not result.success or not isinstance(result.data, list) or not result.data:
            return "", False

        parts = ["[知识库检索结果]"]
        used = False
        for i, item in enumerate(result.data[:top_k], start=1):
            if not isinstance(item, dict):
                continue
            if item.get("fallback"):
                continue
            title = str(item.get("title", "未命名文档"))
            content = str(item.get("content", "")).strip()
            score = item.get("score", "")
            if not content:
                continue
            used = True
            parts.append(f"{i}. 标题: {title}\n   相关度: {score}\n   内容: {content[:600]}")

        if not used:
            return "", False
        parts.append("请优先依据以上知识库内容回答；如果知识库内容不足，再结合通用知识说明。")
        return "\n".join(parts), True
    except Exception as ex:
        logger.warning(f"Failed to build knowledge context: {ex}")
        return "", False


def _should_use_knowledge(message: str) -> bool:
    """跳过纯寒暄，知识类查询才检索知识库。"""
    msg = (message or "").strip().lower()
    if not msg:
        return False
    greetings = {"你好", "您好", "嗨", "hi", "hello", "hey", "早上好", "晚上好"}
    if msg in greetings:
        return False
    knowledge_keywords = [
        "文档", "配置", "部署", "API", "接口", "架构", "设计",
        "最佳实践", "规范", "流程", "方案", "选型", "对比",
        "Docker", "Redis", "数据库", "Python", "FastAPI",
        "doc", "config", "deploy", "architecture", "pattern",
    ]
    return len(msg) >= 4 or any(kw.lower() in msg for kw in knowledge_keywords)


@app.get("/monitor")
async def monitor_summary():
    """实时监控摘要。"""
    container = _container()
    if container.monitor is None:
        raise HTTPException(503, "Service not ready")
    return container.monitor.summary()


@app.get("/metrics")
async def prometheus_metrics():
    """Prometheus 指标入口。"""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/search")
async def search(
    query: str,
    top_k: int = 5,
    _actor: str = Depends(require_api_access),
):
    """演示检索优化链路：查询改写 → 并行召回 → 重排 → Top-K。"""
    container = _container()
    if container.tool_registry is None:
        raise HTTPException(503, "Service not ready")
    result = await container.tool_registry.search_with_rewrite("knowledge_search", query, top_k=top_k)
    return {"query": query, "results": result.data, "reranked": result.reranked}


@app.post("/knowledge/add", tags=["知识库"])
async def add_knowledge(
    body: BatchDocInput,
    _actor: str = Depends(require_api_access),
):
    """批量导入文档到知识库。"""
    container = _container()
    tool = container.tool_registry._tools.get("knowledge_search") if container.tool_registry else None
    if tool is None:
        raise HTTPException(503, "Knowledge base not initialized")
    kb = tool.handler.__self__
    count = await kb.add_documents([{"title": d.title, "content": d.content} for d in body.documents])
    return {"message": f"Successfully imported {count} chunks", "added_chunks": count, "total_chunks": kb.doc_count}


@app.post("/knowledge/upload", tags=["知识库"])
async def upload_knowledge(
    file: UploadFile = File(...),
    _actor: str = Depends(require_api_access),
):
    """上传文件导入知识库。支持 .txt / .md / .json，大小限制 10MB。"""
    container = _container()
    tool = container.tool_registry._tools.get("knowledge_search") if container.tool_registry else None
    if tool is None:
        raise HTTPException(503, "Knowledge base not initialized")
    kb = tool.handler.__self__

    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(413, "File size exceeds 10MB limit")

    text = content.decode("utf-8", errors="ignore")
    filename = file.filename or "unknown"

    if filename.endswith(".json"):
        import json as _json
        try:
            docs = _json.loads(text)
            if not isinstance(docs, list):
                raise HTTPException(400, "JSON file must be an array: [{title, content}, ...]")
        except _json.JSONDecodeError as e:
            raise HTTPException(400, f"JSON parse error: {e}")
    else:
        title = filename.rsplit(".", 1)[0] if "." in filename else filename
        docs = [{"title": title, "content": text}]

    count = await kb.add_documents(docs)
    return {
        "message": f"File {filename} imported successfully",
        "added_chunks": count,
        "total_chunks": kb.doc_count,
    }


@app.get("/knowledge/stats", tags=["知识库"])
async def knowledge_stats():
    """查看知识库统计信息。"""
    container = _container()
    tool = container.tool_registry._tools.get("knowledge_search") if container.tool_registry else None
    if tool is None:
        raise HTTPException(503, "Knowledge base not initialized")
    kb = tool.handler.__self__
    return {"total_chunks": kb.doc_count}


@app.post("/eval/run")
async def run_eval(
    body: Optional[EvalRunInput] = None,
    _actor: str = Depends(require_api_access),
):
    """运行内置评测用例，返回评测报告。"""
    container = _container()
    if container.evaluator is None:
        raise HTTPException(503, "Service not ready")
    from evaluation.evaluator import DEFAULT_DIALOG_CASES, DEFAULT_INTENT_CASES, IntentTestCase

    if body and body.intent_cases is not None:
        intent_cases = [
            IntentTestCase(
                message=c.message,
                expected_intent=c.expected_intent,
                context=c.context,
            )
            for c in body.intent_cases
        ]
    else:
        intent_cases = DEFAULT_INTENT_CASES

    if body and body.dialog_cases is not None:
        dialog_cases = [
            c.model_dump(exclude_none=True)
            for c in body.dialog_cases
        ]
    else:
        dialog_cases = DEFAULT_DIALOG_CASES

    report = await container.evaluator.run(
        intent_cases=intent_cases,
        dialog_cases=dialog_cases,
    )
    return {
        "pass_rate":       report.pass_rate,
        "total":           report.total,
        "passed":          report.passed,
        "avg_scores":      report.avg_scores,
        "regressions":     report.regressions,
        "recommendations": report.recommendations,
        "results": [
            {
                "test_id": r.test_id,
                "passed": r.passed,
                "scores": r.scores,
                "detail": r.detail,
                "metadata": r.metadata,
            }
            for r in report.results
        ],
    }


# ── 交互式 CLI ────────────────────────────────────────────────────────────────

async def _cli():
    print(BANNER)
    print("Knowledge Hub CLI — Type 'quit' to exit\n")

    from services.ai_service import AIService
    from memory.conversation_context import ConversationContextManager, MsgRole

    cfg = _anthropic_cfg_cli()
    ai_svc = AIService(api_key=cfg["api_key"], base_url=cfg.get("base_url"), model=cfg["model"])
    ctx_mgr = ConversationContextManager(
        redis_url=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
        chroma_host=os.getenv("CHROMA_HOST", "localhost"),
        chroma_port=int(os.getenv("CHROMA_PORT", "8000")),
        chroma_path=os.getenv("CHROMA_PERSIST_DIRECTORY", "/tmp/chroma"),
        api_key=cfg["api_key"],
        base_url=cfg.get("base_url"),
        model=cfg["model"],
    )

    user_id, conv_id = "cli_user", str(uuid.uuid4())

    while True:
        try:
            msg = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye ʕ•ᴥ•ʔ")
            break
        if not msg or msg.lower() in ("quit", "exit", "退出"):
            print("Bye ʕ•ᴥ•ʔ")
            break

        ctx = await ctx_mgr.get_context(user_id, conv_id, query=msg)
        history = [
            {"role": m.role.value, "content": m.content}
            for m in ctx.recent_messages[-5:]
        ] if ctx.recent_messages else None
        result = await ai_svc.chat(message=msg, context=ctx.to_prompt_text(), history=history)

        await ctx_mgr.add_message(user_id, conv_id, MsgRole.USER, msg)
        await ctx_mgr.add_message(user_id, conv_id, MsgRole.ASSISTANT, result.content)

        print(f"\nKnowledge Hub: {result.content}\n")


def _anthropic_cfg_cli() -> Dict[str, Any]:
    """CLI mode config parser (standalone, doesn't use container)."""
    key = os.getenv("ANTHROPIC_API_KEY", "")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY not set")
    cfg: Dict[str, Any] = {
        "api_key": key,
        "model": os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-20241022"),
    }
    base_url = os.getenv("ANTHROPIC_BASE_URL", "").strip()
    if base_url:
        cfg["base_url"] = base_url
    return cfg


if __name__ == "__main__":
    if "--cli" in sys.argv:
        asyncio.run(_cli())
    else:
        uvicorn.run(
            "api.main:app",
            host=os.getenv("API_HOST", "0.0.0.0"),
            port=int(os.getenv("API_PORT", "8000")),
            reload=os.getenv("APP_ENV") == "development",
        )
