"""
Knowledge Hub — Processing Service
"""

import logging

from motor.motor_asyncio import AsyncIOMotorDatabase

from api.exceptions import ServiceError
from processing.pipeline import DocumentProcessingPipeline
from repositories.chunk_repository import ChunkRepository
from repositories.collection_repository import CollectionRepository
from repositories.vector_repository import VectorRepository
from services.document_service import DocumentService
from services.embedding_service import EmbeddingService

logger = logging.getLogger(__name__)


class ProcessingService:
    """文档处理服务 — 编排 Pipeline 执行。"""

    def __init__(
        self,
        db: AsyncIOMotorDatabase,
        doc_service: DocumentService,
        chunk_repo: ChunkRepository | None = None,
        pipeline: DocumentProcessingPipeline | None = None,
        collection_repo: CollectionRepository | None = None,
        embedding_svc: EmbeddingService | None = None,
        vector_repo: VectorRepository | None = None,
    ):
        self._db = db
        self._doc_service = doc_service
        self._chunk_repo = chunk_repo or ChunkRepository(db)
        self._pipeline = pipeline or DocumentProcessingPipeline()
        self._collection_repo = collection_repo or CollectionRepository(db)
        self._embedding_svc = embedding_svc
        self._vector_repo = vector_repo

    async def process_document(
        self, document_id: str, file_type: str | None = None,
    ) -> dict:
        """触发文档处理流水线。"""
        # 1. 获取文档（M2 fix: use public method）
        doc = await self._doc_service.get_document_raw(document_id)

        # 2. 更新状态 → parsing
        await self._doc_service.update_status(document_id, "parsing")

        # 3. 确定处理方式
        content = doc.get("content")
        file_name = doc.get("file_name", "") or f"{document_id}.md"
        effective_type = file_type or doc.get("file_type", "md")
        workspace_id = ""
        if self._embedding_svc is not None and self._vector_repo is not None:
            collection = await self._collection_repo.find_by_id(doc["collection_id"])
            if collection is None:
                raise ServiceError(1002, f"Collection 不存在: {doc['collection_id']}", 404)
            workspace_id = collection["workspace_id"]

        # 4. 执行流水线
        result = await self._pipeline.process(
            document_id=document_id,
            raw=None,  # 直接使用 content 文本
            content=content,
            file_name=file_name,
            file_type=effective_type,
            chunk_repo=self._chunk_repo,
            doc_service=self._doc_service,
            embedding_svc=self._embedding_svc,
            vector_repo=self._vector_repo,
            workspace_id=workspace_id,
            collection_id=doc["collection_id"],
        )

        return {
            "document_id": result.document_id,
            "status": result.status,
            "chunk_count": result.chunk_count,
            "char_count": result.char_count,
            "language": result.language,
            "error_message": result.error_message,
            "metadata": result.metadata,
        }

    async def get_chunks(
        self, document_id: str, page: int = 1, page_size: int = 50,
    ) -> tuple[list[dict], int]:
        """获取文档的 Chunk 列表。"""
        # M2 fix: validate document exists via public method
        await self._doc_service.get_document_raw(document_id)
        return await self._chunk_repo.find_by_document(
            document_id, page=page, page_size=page_size,
        )
