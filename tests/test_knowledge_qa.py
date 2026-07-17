"""
Knowledge Hub — Knowledge QA 模块测试

覆盖：Context Builder / Prompt Builder / Knowledge QA Service / Citation / Chat Schema
"""

import copy
from unittest.mock import AsyncMock, MagicMock

import pytest


# =============================================================================
# Sample Data
# =============================================================================

SAMPLE_ANSWER_CTX = type("AnswerContext", (), {
    "query": "Redis 哨兵怎么配？",
    "chunks": [
        {"chunk_id": "c1", "document": "Redis 哨兵模式需要配置 sentinel.conf 文件", "score": 0.95, "metadata": {"title": "Redis 配置指南"}},
        {"chunk_id": "c2", "document": "Sentinel 监控主节点 sentinel monitor mymaster 127.0.0.1 6379 2", "score": 0.88, "metadata": {"title": "Redis 集群部署"}},
        {"chunk_id": "c3", "document": "Docker Compose 编排多服务", "score": 0.35, "metadata": {"title": "Docker 入门"}},
    ],
    "citations": [
        type("Citation", (), {"model_dump": lambda self: {"chunk_id": "c1", "document_title": "Redis 配置指南", "relevance_score": 0.95, "chunk_id": "c1"}})(),
        type("Citation", (), {"model_dump": lambda self: {"chunk_id": "c2", "document_title": "Redis 集群部署", "relevance_score": 0.88, "chunk_id": "c2"}})(),
    ],
    "fusion_scores": [0.95, 0.88, 0.35],
    "reranked": True,
    "retrieval_latency_ms": 250.0,
})()


# =============================================================================
# Part 1 — Context Builder
# =============================================================================

class TestContextBuilder:
    def test_build_with_chunks(self):
        from services.context_builder import ContextBuilder
        builder = ContextBuilder(token_budget=5000)
        result = builder.build(SAMPLE_ANSWER_CTX, max_chunks=5)
        assert result.chunks_used >= 1
        assert "Redis" in result.text
        assert len(result.citations) > 0

    def test_build_empty(self):
        from services.context_builder import ContextBuilder
        empty_ctx = type("AnswerContext", (), {
            "query": "test", "chunks": [], "citations": [],
            "fusion_scores": [], "reranked": False, "retrieval_latency_ms": 0,
        })()
        builder = ContextBuilder()
        result = builder.build(empty_ctx)
        assert result.chunks_used == 0
        assert "未找到相关内容" in result.text

    def test_token_budget_truncation(self):
        from services.context_builder import ContextBuilder
        builder = ContextBuilder(token_budget=15)  # extremely small - only 1 chunk
        result = builder.build(SAMPLE_ANSWER_CTX, max_chunks=10)
        assert result.chunks_used < len(SAMPLE_ANSWER_CTX.chunks)


# =============================================================================
# Part 2 — Prompt Builder
# =============================================================================

class TestPromptBuilder:
    def test_build_qa_mode(self):
        from services.prompt_builder import PromptBuilder
        from services.context_builder import ContextBuilder

        builder = PromptBuilder(mode="qa")
        ctx = ContextBuilder().build(SAMPLE_ANSWER_CTX)

        result = builder.build(
            question="Redis 哨兵怎么配？",
            built_ctx=ctx,
            workspace_name="后端团队",
        )
        assert "知识管理助手" in result.system
        assert "Redis" in result.user
        assert result.token_estimate > 0

    def test_build_with_history(self):
        from services.prompt_builder import PromptBuilder
        from services.context_builder import ContextBuilder

        builder = PromptBuilder(mode="qa")
        ctx = ContextBuilder().build(SAMPLE_ANSWER_CTX)
        history = [
            {"role": "user", "content": "你好"},
            {"role": "assistant", "content": "你好！"},
        ]

        result = builder.build(
            question="继续",
            built_ctx=ctx,
            history=history,
        )
        assert "对话历史" in result.user

    def test_build_doc_mode(self):
        from services.prompt_builder import PromptBuilder
        from services.context_builder import ContextBuilder

        builder = PromptBuilder(mode="doc")
        ctx = ContextBuilder().build(SAMPLE_ANSWER_CTX)
        result = builder.build(question="test", built_ctx=ctx)
        assert "文档问答助手" in result.system


# =============================================================================
# Part 3 — Knowledge QA Service
# =============================================================================

@pytest.fixture
def mock_hybrid():
    svc = MagicMock()
    svc.search = AsyncMock(return_value=SAMPLE_ANSWER_CTX)
    return svc


@pytest.fixture
def mock_ai():
    from services.ai_service import AIServiceResponse
    svc = MagicMock()
    svc.chat = AsyncMock(return_value=AIServiceResponse(
        content="根据知识库文档，Redis 哨兵模式配置需要以下步骤...",
        success=True,
        latency_ms=500.0,
    ))
    svc._model = "claude-3-5-sonnet-20241022"
    return svc


@pytest.fixture
def qa_service(mock_hybrid, mock_ai):
    from services.knowledge_qa_service import KnowledgeQAService
    return KnowledgeQAService(
        hybrid_retrieval=mock_hybrid,
        ai_service=mock_ai,
    )


class TestKnowledgeQA:
    @pytest.mark.asyncio
    async def test_ask_success(self, qa_service, mock_hybrid, mock_ai):
        result = await qa_service.ask(
            question="Redis 哨兵怎么配？",
            workspace_id="665a1b2c3d4e5f6a7b8c9d0e",
            top_k=3,
        )
        assert result.answer is not None
        assert result.chunks_used >= 1
        assert result.total_tokens > 0
        assert result.retrieval_latency_ms == 250.0
        mock_hybrid.search.assert_called_once()
        mock_ai.chat.assert_called_once()

    @pytest.mark.asyncio
    async def test_ask_with_history(self, qa_service):
        history = [
            {"role": "user", "content": "你好"},
            {"role": "assistant", "content": "你好！"},
        ]
        result = await qa_service.ask(
            question="继续",
            workspace_id="ws1",
            history=history,
        )
        assert result.answer is not None


# =============================================================================
# Part 4 — Chat Schema
# =============================================================================

class TestChatSchema:
    def test_request_valid(self):
        from schemas.chat import ChatRequest
        r = ChatRequest(question="Redis 是什么？", workspace_id="665a1b2c3d4e5f6a7b8c9d9e")
        assert r.top_k == 5
        assert r.enable_rerank is True
        assert r.stream is False

    def test_request_validation(self):
        from schemas.chat import ChatRequest
        with pytest.raises(ValueError):
            ChatRequest(question="", workspace_id="short", top_k=50)

    def test_response_model(self):
        from schemas.chat import ChatResponse
        r = ChatResponse(
            conversation_id="conv1",
            answer="Redis 是一个内存数据库",
            citations=[{"chunk_id": "c1", "title": "Redis 指南"}],
            chunks_used=2,
            model="claude-3-5-sonnet",
            total_tokens=1500,
            prompt_tokens=1200,
            completion_tokens=300,
            latency_ms=520.0,
            retrieval_latency_ms=250.0,
        )
        assert r.conversation_id == "conv1"
        assert r.total_tokens == 1500
