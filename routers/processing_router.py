"""
Knowledge Hub — Processing Router
"""

from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from repositories.chunk_repository import ChunkRepository
from repositories.collection_repository import CollectionRepository
from repositories.document_repository import DocumentRepository
from repositories.member_repository import MemberRepository
from routers._common import get_db, get_vector_repository, ok, paginated_ok
from schemas.processing import ProcessRequest
from services.document_service import DocumentService
from services.embedding_service import EmbeddingService
from services.processing_service import ProcessingService

router = APIRouter(prefix="/api/v1", tags=["Processing"])

_embedding_svc: EmbeddingService | None = None


def _get_embedding_service() -> EmbeddingService:
    global _embedding_svc
    if _embedding_svc is None:
        _embedding_svc = EmbeddingService()
    return _embedding_svc


# =============================================================================
# DI
# =============================================================================

def get_processing_service(db: AsyncIOMotorDatabase = Depends(get_db)) -> ProcessingService:
    doc_service = DocumentService(
        db,
        doc_repo=DocumentRepository(db),
        collection_repo=CollectionRepository(db),
        member_repo=MemberRepository(db),
    )
    return ProcessingService(
        db,
        doc_service=doc_service,
        chunk_repo=ChunkRepository(db),
        collection_repo=CollectionRepository(db),
        embedding_svc=_get_embedding_service(),
        vector_repo=get_vector_repository(),
    )


# =============================================================================
# Routes
# =============================================================================

@router.post("/documents/{document_id}/process", summary="触发文档处理流水线",
             description="执行 Parser → Cleaner → Metadata → Splitter → Save 全流程。异步处理，完成后文档 status 更新为 indexed/failed。")
async def process_document(
    document_id: str,
    body: ProcessRequest | None = None,
    svc: ProcessingService = Depends(get_processing_service),
):
    result = await svc.process_document(
        document_id,
        file_type=body.file_type if body else None,
    )
    return ok(result, "处理完成" if result["status"] == "indexed" else "处理失败")


@router.get("/documents/{document_id}/chunks", summary="查看文档 Chunks",
           description="获取文档的所有切片，按 index 排序。后续可对接 ChromaDB。")
async def get_chunks(
    document_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    svc: ProcessingService = Depends(get_processing_service),
):
    items, total = await svc.get_chunks(
        document_id, page=page, page_size=page_size,
    )
    return paginated_ok(items, page=page, page_size=page_size, total=total)
