"""
Knowledge Hub — Chat / QA Pydantic V2 Schemas
"""

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """知识问答请求。"""

    question: str = Field(
        ..., min_length=1, max_length=2000,
        description="用户问题",
        examples=["Redis 哨兵模式怎么配置？"],
    )
    workspace_id: str = Field(
        ..., min_length=24, max_length=24,
        description="限定知识空间",
    )
    conversation_id: str | None = Field(
        default=None,
        description="会话 ID（多轮对话）",
    )
    top_k: int = Field(
        default=5, ge=1, le=20,
        description="检索片段数",
    )
    enable_rerank: bool = Field(
        default=True,
        description="是否启用重排序",
    )
    stream: bool = Field(
        default=False,
        description="是否流式返回（SSE）",
    )


class ChatResponse(BaseModel):
    """知识问答响应。"""

    conversation_id: str
    answer: str
    citations: list[dict] = Field(default_factory=list)
    chunks_used: int = 0
    model: str = ""
    total_tokens: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: float = 0.0
    retrieval_latency_ms: float = 0.0
