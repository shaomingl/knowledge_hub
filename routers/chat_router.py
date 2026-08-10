"""
Knowledge Hub — Chat / QA Router

POST /api/v1/chat        — RAG 问答（完整响应 + Conversation Memory）
POST /api/v1/chat/stream  — RAG 问答（真正的 LLM Streaming SSE）

Uses the centralized ``AppContainer`` from ``core.dependencies`` to share
service instances with the main application lifespan.
"""

import asyncio
import json
import logging
import os
import time
import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from motor.motor_asyncio import AsyncIOMotorDatabase

from core.dependencies import get_container
from repositories.member_repository import MemberRepository
from repositories.chunk_repository import ChunkRepository
from routers._common import get_db, get_current_user, get_vector_repository, ok
from schemas.chat import ChatRequest
from services.ai_service import AIService
from services.context_builder import ContextBuilder
from services.embedding_service import EmbeddingService
from services.hybrid_retrieval import HybridRetrieval
from services.keyword_search import KeywordSearch
from services.knowledge_qa_service import KnowledgeQAService
from services.prompt_builder import PromptBuilder
from services.rerank_service import RerankService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["Chat"])

# ── Lazy singletons (shared with container when available) ────────────────
_qa_service: KnowledgeQAService | None = None


def _get_qa_service(db: AsyncIOMotorDatabase | None = None) -> KnowledgeQAService:
    """Get or create the KnowledgeQAService singleton.

    Prefers services from the AppContainer when available (server mode),
    falls back to standalone initialization (CLI / test mode).
    """
    global _qa_service
    if _qa_service is not None:
        # Inject MemberRepository per-request
        if db is not None and _qa_service._members is None:
            _qa_service._members = MemberRepository(db)
        return _qa_service

    # Try to use container services when available
    try:
        container = get_container()
        ai_svc = container.ai_service
        conversation_ctx = container.conversation_ctx
    except RuntimeError:
        # Container not initialized (standalone mode) — create from env
        cfg = _anthropic_cfg()
        ai_svc = AIService(
            api_key=cfg["api_key"],
            base_url=cfg.get("base_url"),
            model=cfg["model"],
        )
        conversation_ctx = None

    # Always create retrieval pipeline fresh (lightweight, no own connections)
    embedding_svc = EmbeddingService()
    _qa_service = KnowledgeQAService(
        hybrid_retrieval=HybridRetrieval(
            embedding_svc=embedding_svc,
            vector_repo=get_vector_repository(),
            keyword_search=KeywordSearch(),
            reranker=RerankService(),
            chunk_repo=ChunkRepository(db) if db is not None else None,
        ),
        ai_service=ai_svc,
        member_repo=None,  # injected per-request
        context_builder=ContextBuilder(),
        prompt_builder=PromptBuilder(mode="qa"),
        conversation_ctx_manager=conversation_ctx,
    )

    if db is not None:
        _qa_service._members = MemberRepository(db)

    return _qa_service


def _anthropic_cfg() -> dict:
    return {
        "api_key": os.getenv("ANTHROPIC_API_KEY", ""),
        "model": os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-20241022"),
        "base_url": os.getenv("ANTHROPIC_BASE_URL", "").strip() or None,
    }


def get_qa_service(db: AsyncIOMotorDatabase = Depends(get_db)) -> KnowledgeQAService:
    return _get_qa_service(db)


# =============================================================================
# Routes
# =============================================================================

@router.post("/chat", summary="知识问答",
             description="完整 RAG 问答：权限校验→检索→上下文组装→LLM 生成→引用来源。")
async def chat(
    body: ChatRequest,
    user_id: str = Depends(get_current_user),
    svc: KnowledgeQAService = Depends(get_qa_service),
):
    conv_id = body.conversation_id or str(uuid.uuid4())
    result = await svc.ask(
        question=body.question,
        workspace_id=body.workspace_id,
        user_id=user_id,
        top_k=body.top_k,
        enable_rerank=body.enable_rerank,
        conversation_id=conv_id,
    )
    return ok({
        "conversation_id": conv_id,
        "answer": result.answer,
        "citations": result.citations,
        "chunks_used": result.chunks_used,
        "model": result.model,
        "total_tokens": result.total_tokens,
        "prompt_tokens": result.prompt_tokens,
        "completion_tokens": result.completion_tokens,
        "latency_ms": result.latency_ms,
        "retrieval_latency_ms": result.retrieval_latency_ms,
    })


@router.post("/chat/stream", summary="流式知识问答（真正的 LLM Streaming SSE）",
             description="与 /chat 相同的检索逻辑，但通过 Server-Sent Events 逐 token 流式返回 LLM 生成内容。")
async def chat_stream(
    body: ChatRequest,
    user_id: str = Depends(get_current_user),
    svc: KnowledgeQAService = Depends(get_qa_service),
):
    async def event_generator():
        t0 = time.monotonic()
        try:
            # Workspace access control
            if svc._members and user_id:
                role = await svc._members.find_role(body.workspace_id, user_id)
                if role is None:
                    yield f"data: {json.dumps({'type': 'error', 'message': 'Permission denied'})}\n\n"
                    return

            # 1. Retrieval
            answer_ctx = await svc._hybrid.search(
                query=body.question,
                workspace_id=body.workspace_id,
                top_k=body.top_k,
                enable_rerank=body.enable_rerank,
            )

            # 2-3. Context + Prompt
            built_ctx = svc._context_builder.build(answer_ctx, max_chunks=body.top_k)
            built_prompt = svc._prompt_builder.build(
                question=body.question,
                built_ctx=built_ctx,
            )

            # Send meta first
            conv_id = body.conversation_id or str(uuid.uuid4())
            yield f"data: {json.dumps({'type': 'meta', 'conversation_id': conv_id, 'citations': built_ctx.citations, 'chunks_used': built_ctx.chunks_used})}\n\n"

            # 4. True LLM Streaming
            full_answer = ""
            async for token in svc._ai.chat_stream(
                message=built_prompt.user,
                context=built_prompt.system,
            ):
                full_answer += token
                yield f"data: {json.dumps({'type': 'token', 'content': token})}\n\n"

            latency = (time.monotonic() - t0) * 1000
            if svc._conversation and user_id:
                from memory.conversation_context import MsgRole
                await svc._conversation.add_message(user_id, conv_id, MsgRole.USER, body.question)
                await svc._conversation.add_message(user_id, conv_id, MsgRole.ASSISTANT, full_answer)
            yield f"data: {json.dumps({'type': 'done', 'latency_ms': round(latency, 1), 'model': getattr(svc._ai, '_model', 'unknown'), 'total_tokens': int(len(full_answer) / 2.5), 'answer': full_answer})}\n\n"

        except Exception as e:
            logger.error(f"Stream error: {e}")
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)[:200]})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
