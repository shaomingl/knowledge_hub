"""
Knowledge Hub — Search Router

POST /api/v1/search — 混合检索
"""

import logging

from fastapi import APIRouter, Depends
from motor.motor_asyncio import AsyncIOMotorDatabase

from repositories.chunk_repository import ChunkRepository
from repositories.member_repository import MemberRepository
from repositories.vector_repository import VectorRepository
from routers._common import get_db, get_current_user, ok
from schemas.search import SearchRequest
from services.embedding_service import EmbeddingService
from services.hybrid_retrieval import HybridRetrieval
from services.keyword_search import KeywordSearch
from services.rerank_service import RerankService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["Search"])

# ── 全局单例（lazy init）─────────────────────────────────────────────
_embedding_svc: EmbeddingService | None = None
_hybrid: HybridRetrieval | None = None


def _get_embedding() -> EmbeddingService:
    global _embedding_svc
    if _embedding_svc is None:
        _embedding_svc = EmbeddingService()
    return _embedding_svc


def _get_hybrid(db: AsyncIOMotorDatabase) -> HybridRetrieval:
    global _hybrid
    if _hybrid is None:
        chunk_repo = ChunkRepository(db)
        _hybrid = HybridRetrieval(
            embedding_svc=_get_embedding(),
            vector_repo=VectorRepository(),
            keyword_search=KeywordSearch(),
            reranker=RerankService(),
            chunk_repo=chunk_repo,
        )
    return _hybrid


def get_search_service(db: AsyncIOMotorDatabase = Depends(get_db)) -> HybridRetrieval:
    return _get_hybrid(db)


# =============================================================================
# Routes
# =============================================================================

@router.post("/search", summary="混合检索（Hybrid Search）",
             description="融合向量检索 + BM25 关键词检索 → RRF 融合 → Cross-Encoder 重排 → Top-K + Citation。")
async def hybrid_search(
    body: SearchRequest,
    db: AsyncIOMotorDatabase = Depends(get_db),
    svc: HybridRetrieval = Depends(get_search_service),
):
    result = await svc.search(
        query=body.query,
        workspace_id=body.workspace_id,
        top_k=body.top_k,
        tags=body.tags,
        enable_rerank=body.enable_rerank,
    )

    return ok({
        "query": result.query,
        "chunks": result.chunks,
        "citations": [c.model_dump() for c in result.citations],
        "fusion_scores": result.fusion_scores,
        "reranked": result.reranked,
        "retrieval_latency_ms": result.retrieval_latency_ms,
    })
