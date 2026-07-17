"""
Knowledge Hub — Search Pydantic V2 Schemas
"""

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    """混合检索请求体。"""

    query: str = Field(
        ..., min_length=1, max_length=500,
        description="搜索查询（自然语言）",
        examples=["Redis 哨兵模式怎么配置？"],
    )
    workspace_id: str = Field(
        ..., min_length=24, max_length=24,
        description="限定 Workspace",
    )
    top_k: int = Field(
        default=5, ge=1, le=20,
        description="返回结果数",
    )
    tags: list[str] | None = Field(
        default=None,
        description="按标签过滤",
    )
    enable_rerank: bool = Field(
        default=True,
        description="是否启用 Cross-Encoder 重排序",
    )


class SearchResponse(BaseModel):
    """混合检索响应。"""

    query: str
    workspace_id: str
    chunks: list[dict]
    citations: list[dict]
    fusion_scores: list[float]
    reranked: bool
    retrieval_latency_ms: float
