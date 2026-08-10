"""
Knowledge Hub — Knowledge QA Service

完整 RAG 问答链路编排：
  Question → Workspace Auth → Hybrid Retrieval → Context Builder → Prompt Builder → LLM → Response + Citation
"""

import logging
import time
from dataclasses import dataclass, field

from api.exceptions import PermissionDeniedError
from repositories.member_repository import MemberRepository
from schemas.citation import AnswerContext, Citation
from services.context_builder import BuiltContext, ContextBuilder
from services.prompt_builder import BuiltPrompt, PromptBuilder
from schemas.workspace import MemberRole

logger = logging.getLogger(__name__)


@dataclass
class QAResponse:
    """Knowledge QA 完整响应。"""
    answer: str
    citations: list[dict] = field(default_factory=list)
    chunks_used: int = 0
    tokens_estimated: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    model: str = ""
    latency_ms: float = 0.0
    retrieval_latency_ms: float = 0.0


class KnowledgeQAService:
    """
    RAG 问答编排器。

    依赖注入: HybridRetrieval + ContextBuilder + PromptBuilder + AIService + MemberRepository
    """

    def __init__(
        self,
        hybrid_retrieval,
        ai_service,
        member_repo: MemberRepository | None = None,
        context_builder: ContextBuilder | None = None,
        prompt_builder: PromptBuilder | None = None,
        conversation_ctx_manager=None,
    ):
        self._hybrid = hybrid_retrieval
        self._ai = ai_service
        self._members = member_repo
        self._context_builder = context_builder or ContextBuilder()
        self._prompt_builder = prompt_builder or PromptBuilder(mode="qa")
        self._conversation = conversation_ctx_manager

    async def ask(
        self,
        question: str,
        workspace_id: str,
        user_id: str = "",
        top_k: int = 5,
        history: list[dict] | None = None,
        enable_rerank: bool = True,
        conversation_id: str = "qa_session",
    ) -> QAResponse:
        """执行完整 RAG 问答（含 Workspace 访问控制）。"""
        t0 = time.monotonic()

        # 0. Workspace 访问控制（C1 fix）
        if self._members and user_id:
            role = await self._members.find_role(workspace_id, user_id)
            if role is None:
                raise PermissionDeniedError(user_id, "member（空间不可访问）")

        # 0b. Conversation Memory (M1 fix)
        if self._conversation and user_id:
            conv_ctx = await self._conversation.get_context(
                user_id, conversation_id, query=question,
            )
            if not history:
                history = [
                    {"role": m.role.value, "content": m.content}
                    for m in conv_ctx.recent_messages[-6:]
                ]

        # 1. Hybrid Retrieval
        answer_ctx = await self._hybrid.search(
            query=question,
            workspace_id=workspace_id,
            top_k=top_k,
            enable_rerank=enable_rerank,
        )

        # 2. Context Builder
        built_ctx = self._context_builder.build(answer_ctx, max_chunks=top_k)

        # 3. Prompt Builder
        built_prompt = self._prompt_builder.build(
            question=question,
            built_ctx=built_ctx,
            history=history,
        )

        # 4. LLM Call
        response = await self._ai.chat(
            message=built_prompt.user,
            context=built_prompt.system,
            history=history,
        )

        latency_ms = (time.monotonic() - t0) * 1000

        # 5. Token estimate
        content_chars = len(response.content)
        prompt_chars = len(built_prompt.system) + len(built_prompt.user)
        prompt_tokens = int(prompt_chars / 2.5)
        completion_tokens = max(1, int(content_chars / 2.5))

        # 6. Write to Conversation Memory (M1 fix)
        if self._conversation and user_id:
            from memory.conversation_context import MsgRole
            try:
                await self._conversation.add_message(user_id, conversation_id, MsgRole.USER, question)
                await self._conversation.add_message(user_id, conversation_id, MsgRole.ASSISTANT, response.content)
            except Exception:
                pass

        logger.info(
            f"QA 完成: q='{question[:50]}...' "
            f"chunks={built_ctx.chunks_used} "
            f"tokens~{prompt_tokens + completion_tokens} "
            f"latency={latency_ms:.0f}ms"
        )

        return QAResponse(
            answer=response.content,
            citations=built_ctx.citations,
            chunks_used=built_ctx.chunks_used,
            tokens_estimated=built_ctx.tokens_estimated + completion_tokens,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            model=getattr(self._ai, "_model", "unknown"),
            latency_ms=round(latency_ms, 1),
            retrieval_latency_ms=answer_ctx.retrieval_latency_ms,
        )
