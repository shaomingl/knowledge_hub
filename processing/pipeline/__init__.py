"""
Document Processing Pipeline — 可插拔流水线编排

执行流程:
  Parser → Cleaner → Metadata → Splitter → Save → Update Status
"""

import logging
from dataclasses import dataclass, field
from typing import Any

# 单次处理最大内容大小（字节），防止大文件撑爆内存
MAX_CONTENT_BYTES = 5 * 1024 * 1024  # 5MB

from processing.parser import DocumentContent, DocumentParser
from processing.cleaner import CleanText, TextCleaner
from processing.splitter import Chunk, ChunkSplitter
from processing.extractor import DocumentMetadata, MetadataExtractor

logger = logging.getLogger(__name__)


@dataclass
class ProcessingResult:
    """流水线处理结果。"""
    document_id: str
    status: str
    metadata: dict = field(default_factory=dict)
    chunk_count: int = 0
    char_count: int = 0
    language: str = ""
    error_message: str = ""


class DocumentProcessingPipeline:
    """
    文档处理流水线 — 可插拔设计。

    后续可在此插入:
      - EmbeddingStep (向量化)
      - SummaryStep (AI 摘要)
      - OCRStep (图片识别)
    而不修改主流程代码。
    """

    def __init__(
        self,
        parser: DocumentParser | None = None,
        cleaner: TextCleaner | None = None,
        splitter: ChunkSplitter | None = None,
        extractor: MetadataExtractor | None = None,
    ):
        self.parser = parser or DocumentParser()
        self.cleaner = cleaner or TextCleaner()
        self.splitter = splitter or ChunkSplitter(strategy="recursive", chunk_size=500, chunk_overlap=50)
        self.extractor = extractor or MetadataExtractor()
        self._pre_steps: list[callable] = []
        self._post_steps: list[callable] = []

    def add_pre_step(self, step: callable) -> None:
        """在 Parser 前插入步骤（如文件类型检测）。"""
        self._pre_steps.append(step)

    def add_post_step(self, step: callable) -> None:
        """在保存后插入步骤（如 Embedding、Summary）。"""
        self._post_steps.append(step)

    async def process(
        self,
        document_id: str,
        raw: bytes | None = None,
        content: str | None = None,
        file_name: str = "",
        file_type: str = "",
        chunk_repo: Any = None,
        doc_service: Any = None,
        embedding_svc: Any = None,
        vector_repo: Any = None,
        workspace_id: str = "",
        collection_id: str = "",
    ) -> ProcessingResult:
        """
        执行完整处理流水线。

        Args:
            document_id: MongoDB Document ID
            raw: 原始文件字节（文件上传场景）
            content: 已解析的文本（直接创建文档场景）
            file_name: 原始文件名
            file_type: 文件类型
            chunk_repo: ChunkRepository 实例
            doc_service: DocumentService 实例（用于更新 status 和 metadata）

        Returns:
            ProcessingResult
        """
        logger.info(f"Pipeline 开始: document_id={document_id} file_type={file_type}")

        try:
            # 0. Size check (M3 fix)
            if raw and len(raw) > MAX_CONTENT_BYTES:
                raise ValueError(
                    f"文件过大 ({len(raw) / 1024 / 1024:.1f}MB)，"
                    f"最大支持 {MAX_CONTENT_BYTES / 1024 / 1024:.0f}MB"
                )
            if content and len(content.encode("utf-8")) > MAX_CONTENT_BYTES:
                raise ValueError(
                    f"文档过大 ({len(content) / 1024:.0f} 字符)，"
                    f"最大支持 {MAX_CONTENT_BYTES / 1024 / 1024:.0f}MB"
                )

            # 1. Pre-steps
            for step in self._pre_steps:
                raw, content = step(raw, content)

            # 2. Parse（有 raw → 解析 / 无 raw → 直接用 content）
            if raw:
                parsed = self.parser.parse(raw, file_name or f"{document_id}.txt")
            else:
                content = content or ""
                parsed = DocumentContent(
                    title=file_name or document_id,
                    content=content,
                    file_type=file_type or "md",
                    page_count=1,
                    language="zh-CN" if any('一' <= c <= '鿿' for c in content[:500]) else "en",
                )

            # 3. Clean
            cleaned = self.cleaner.clean(parsed.content)
            logger.info(f"  清洗完成: {cleaned.original_length} → {cleaned.cleaned_length} 字符")

            # 4. Extract Metadata
            meta = self.extractor.extract(parsed.title, cleaned.content, parsed.file_type)
            meta.tags = self.extractor.extract_tags_from_content(cleaned.content)
            logger.info(f"  元数据提取完成: {len(meta.keywords)} 关键词, {len(meta.tags)} 标签")

            # 5. Split into Chunks
            chunks = self.splitter.split(cleaned.content, document_id)
            logger.info(f"  切片完成: {len(chunks)} 个 chunk")

            # 6. Save Chunks（预留 ChromaDB 替换点）
            if chunk_repo:
                await chunk_repo.delete_by_document(document_id)
                await chunk_repo.create_chunks(chunks)

            # 7. Generate embeddings and update the workspace vector index.
            if embedding_svc and vector_repo and workspace_id and chunks:
                await vector_repo.delete_by_document(workspace_id, document_id)
                embeddings = await embedding_svc.embed_batch([c.content for c in chunks])
                await vector_repo.upsert(
                    workspace_id=workspace_id,
                    ids=[c.chunk_id for c in chunks],
                    embeddings=embeddings,
                    documents=[c.content for c in chunks],
                    metadatas=[
                        {
                            "document_id": document_id,
                            "document_title": parsed.title,
                            "collection_id": collection_id,
                            "workspace_id": workspace_id,
                            "index": c.index,
                            "status": "indexed",
                        }
                        for c in chunks
                    ],
                )

            # 8. Post-steps must complete before the document becomes searchable.
            for step in self._post_steps:
                await step(document_id, chunks, meta)

            # 9. Update Document metadata + status (M1 fix: use update_metadata)
            if doc_service:
                metadata_payload = {
                    "summary": meta.summary,
                    "keywords": meta.keywords,
                    "char_count": meta.char_count,
                    "chunk_count": len(chunks),
                    "language": meta.language,
                    "parser_version": "1.0.0",
                }
                await doc_service.update_metadata(document_id, metadata_payload)
                await doc_service.update_status(document_id, "indexed")

            logger.info(f"Pipeline 完成: document_id={document_id} chunks={len(chunks)}")
            return ProcessingResult(
                document_id=document_id,
                status="indexed",
                metadata={
                    "summary": meta.summary,
                    "keywords": meta.keywords,
                    "tags": meta.tags,
                    "char_count": meta.char_count,
                    "chunk_count": len(chunks),
                    "language": meta.language,
                },
                chunk_count=len(chunks),
                char_count=meta.char_count,
                language=meta.language,
            )

        except Exception as e:
            logger.error(f"Pipeline 失败: document_id={document_id} error={e}", exc_info=True)
            if doc_service:
                await doc_service.update_status(document_id, "failed", error_message=str(e)[:500])
            return ProcessingResult(
                document_id=document_id,
                status="failed",
                error_message=str(e)[:500],
            )
