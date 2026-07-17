"""
Knowledge Hub — Citation Schema
"""

from pydantic import BaseModel, Field


class Citation(BaseModel):
    """RAG 引用来源 — 可从 Chunk 追溯到 Document → Collection → Workspace。"""

    chunk_id: str = Field(..., description="Chunk ID")
    document_id: str = Field(..., description="所属 Document ID")
    document_title: str = Field(..., description="文档标题")
    collection_id: str = Field(default="", description="所属 Collection ID")
    collection_name: str = Field(default="", description="集合名称")
    workspace_id: str = Field(default="", description="所属 Workspace ID")
    content: str = Field(..., description="Chunk 正文摘要（前 200 字符）")
    index: int = Field(default=0, description="Chunk 序号")
    relevance_score: float = Field(default=0.0, ge=0.0, le=1.0, description="相关度评分")
    search_method: str = Field(default="hybrid", description="检索方式: vector / keyword / hybrid")


class AnswerContext(BaseModel):
    """检索上下文 — 传给 AI Service 的完整上下文。"""

    query: str = Field(..., description="原始查询")
    chunks: list[dict] = Field(default_factory=list, description="Top-K Chunks")
    citations: list[Citation] = Field(default_factory=list, description="引用来源列表")
    fusion_scores: list[float] = Field(default_factory=list, description="融合后评分")
    reranked: bool = Field(default=False, description="是否经过了重排序")
    retrieval_latency_ms: float = Field(default=0.0, description="检索耗时（毫秒）")
