"""
Knowledge Hub — Processing 模块测试

覆盖：Parser / Cleaner / Splitter / Metadata / Pipeline / Router
"""

import copy
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient


# =============================================================================
# Sample Data
# =============================================================================

SAMPLE_MD = b"# Hello World\n\nThis is a **test** document.\n\n## Section 2\n\nMore content here.\n\n```python\nprint('hello')\n```"
SAMPLE_TXT = b"Plain text file content.\nLine two.\nLine three."
SAMPLE_CN = "# Redis 配置指南\n\n## 安装\n\n在 Linux 系统上安装 Redis：\n\n```bash\nbrew install redis\n```\n\n## 哨兵模式\n\nSentinel 模式下需要配置 sentinel.conf 文件，设置监控主节点。\n\n### 配置文件示例\n\n```conf\nsentinel monitor mymaster 127.0.0.1 6379 2\nsentinel down-after-milliseconds mymaster 5000\n```\n\n## 常见问题\n\n### Q: 如何查看 Redis 版本？\n\n使用 `redis-cli --version` 命令。\n\n### Q: 数据持久化如何配置？\n\nRedis 支持 RDB 和 AOF 两种持久化方式。建议同时开启。"
SAMPLE_HTML = "<html><body><h1>Hello</h1><p>This is <b>bold</b> text.</p></body></html>"

SAMPLE_DOC = {
    "_id": "665a1b2c3d4e5f6a7b8c9d20",
    "id": "665a1b2c3d4e5f6a7b8c9d20",
    "collection_id": "col1",
    "title": "Redis 配置指南",
    "content": SAMPLE_CN,
    "file_name": "redis-guide.md",
    "file_type": "md",
    "status": "uploaded",
    "version": 1,
    "metadata": {},
    "created_by": "user_abc",
}


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def mock_doc_repo():
    repo = MagicMock()
    repo.find_by_id = AsyncMock(return_value=copy.deepcopy(SAMPLE_DOC))
    repo.update = AsyncMock(return_value=copy.deepcopy(SAMPLE_DOC))
    return repo


@pytest.fixture
def mock_chunk_repo():
    repo = MagicMock()
    repo.create_chunks = AsyncMock(return_value=["c1", "c2", "c3"])
    repo.delete_by_document = AsyncMock(return_value=0)
    repo.find_by_document = AsyncMock(return_value=([
        {"chunk_id": "d1_chunk_0", "document_id": "d1", "content": "# Hello", "index": 0, "char_count": 7, "created_at": "2026-07-07T10:00:00Z"},
        {"chunk_id": "d1_chunk_1", "document_id": "d1", "content": "## Section", "index": 1, "char_count": 10, "created_at": "2026-07-07T10:00:00Z"},
    ], 2))
    repo.count = AsyncMock(return_value=2)
    return repo


@pytest.fixture
def mock_doc_service():
    svc = MagicMock()
    svc.update_status = AsyncMock()
    svc.update_metadata = AsyncMock(return_value=copy.deepcopy(SAMPLE_DOC))
    svc.get_document_raw = AsyncMock(return_value=copy.deepcopy(SAMPLE_DOC))
    svc._repo = MagicMock()
    svc._repo.find_by_id = AsyncMock(return_value=copy.deepcopy(SAMPLE_DOC))
    return svc


@pytest.fixture
def mock_db():
    db = MagicMock()
    docs = MagicMock()
    docs.delete_many = AsyncMock(return_value=MagicMock(deleted_count=0))
    db.__getitem__ = MagicMock(return_value=docs)
    db["documents"] = docs
    return db


@pytest.fixture
def processing_service(mock_db, mock_doc_service, mock_chunk_repo):
    from services.processing_service import ProcessingService
    return ProcessingService(mock_db, doc_service=mock_doc_service, chunk_repo=mock_chunk_repo)


@pytest.fixture
def client(processing_service):
    from fastapi import FastAPI
    from routers.processing_router import (
        router, get_db, get_processing_service,
    )
    from api.exceptions import register_exception_handlers

    app = FastAPI(title="Test")
    register_exception_handlers(app)
    app.dependency_overrides[get_db] = lambda: MagicMock()
    app.dependency_overrides[get_processing_service] = lambda: processing_service
    app.include_router(router)
    return TestClient(app)


# =============================================================================
# Part 1 — Parser
# =============================================================================

class TestParser:
    def test_parse_markdown(self):
        from processing.parser import DocumentParser
        parser = DocumentParser()
        result = parser.parse(SAMPLE_MD, "test.md")
        assert result.title == "test"
        assert "# Hello World" in result.content
        assert result.file_type == "md"

    def test_parse_txt(self):
        from processing.parser import DocumentParser
        result = DocumentParser().parse(SAMPLE_TXT, "notes.txt")
        assert result.file_type == "txt"
        assert "Plain text" in result.content

    def test_parse_chinese_detection(self):
        from processing.parser import DocumentParser
        result = DocumentParser().parse(SAMPLE_CN.encode(), "guide.md")
        assert result.language == "zh-CN"

    def test_parse_unsupported_type(self):
        from processing.parser import DocumentParser
        with pytest.raises(ValueError, match="不支持的文件类型"):
            DocumentParser().parse(b"{}", "data.json")

    def test_register_custom_parser(self):
        from processing.parser import BaseParser, DocumentContent, DocumentParser

        class JsonParser(BaseParser):
            def parse(self, raw, file_name):
                import json
                data = json.loads(raw)
                return DocumentContent(
                    title=file_name,
                    content=str(data),
                    file_type="json",
                )

            def supports(self, ft): return ft == "json"

        parser = DocumentParser()
        parser.register(JsonParser())
        result = parser.parse(b'{"key":"value"}', "data.json")
        assert result.file_type == "json"
        assert "key" in result.content


# =============================================================================
# Part 2 — Cleaner
# =============================================================================

class TestCleaner:
    def test_clean_html(self):
        from processing.cleaner import TextCleaner
        result = TextCleaner().clean(SAMPLE_HTML)
        assert "<html>" not in result.content
        assert "Hello" in result.content
        assert "bold" in result.content

    def test_clean_blank_lines(self):
        from processing.cleaner import TextCleaner
        result = TextCleaner().clean("line1\n\n\n\n\nline2")
        assert "\n\n\n\n\n" not in result.content
        assert result.cleaned_length < result.original_length

    def test_clean_unicode(self):
        from processing.cleaner import TextCleaner
        result = TextCleaner().clean("café́")  # é + combining accent
        assert len(result.content) <= 5

    def test_clean_empty(self):
        from processing.cleaner import TextCleaner
        result = TextCleaner().clean("")
        assert result.content == ""

    def test_add_custom_filter(self):
        from processing.cleaner import TextCleaner
        cleaner = TextCleaner()
        cleaner.add_filter(lambda t: t.replace("foo", "bar"))
        result = cleaner.clean("hello foo world")
        assert "bar" in result.content


# =============================================================================
# Part 3 — Splitter
# =============================================================================

class TestSplitter:
    def test_recursive_split(self):
        from processing.splitter import ChunkSplitter
        splitter = ChunkSplitter(strategy="recursive", chunk_size=200, chunk_overlap=0)
        chunks = splitter.split(SAMPLE_CN, "doc1")
        assert len(chunks) >= 2
        for c in chunks:
            assert c.document_id == "doc1"

    def test_fixed_size_split(self):
        from processing.splitter import ChunkSplitter
        splitter = ChunkSplitter(strategy="fixed", chunk_size=100, chunk_overlap=0)
        chunks = splitter.split("A" * 350, "doc1")
        assert len(chunks) >= 3

    def test_sentence_split(self):
        from processing.splitter import ChunkSplitter
        text = "你好。这是第二句。这是第三句。"
        splitter = ChunkSplitter(strategy="sentence", chunk_size=50, chunk_overlap=0)
        chunks = splitter.split(text, "doc1")
        assert len(chunks) >= 1

    def test_markdown_split(self):
        from processing.splitter import ChunkSplitter
        splitter = ChunkSplitter(strategy="markdown", chunk_size=150, chunk_overlap=0)
        chunks = splitter.split(SAMPLE_CN, "doc1")
        assert len(chunks) >= 2
        # 按 Markdown 标题切分的段落不会跨标题
        for c in chunks:
            assert c.document_id == "doc1"

    def test_overlap(self):
        from processing.splitter import ChunkSplitter
        splitter = ChunkSplitter(strategy="fixed", chunk_size=200, chunk_overlap=100)
        chunks = splitter.split("A" * 500, "doc1")
        assert len(chunks) >= 3

    def test_empty_text(self):
        from processing.splitter import ChunkSplitter
        chunks = ChunkSplitter().split("", "doc1")
        assert len(chunks) == 0


# =============================================================================
# Part 4 — Metadata Extractor
# =============================================================================

class TestMetadataExtractor:
    def test_extract_language(self):
        from processing.extractor import MetadataExtractor
        meta = MetadataExtractor().extract("test", SAMPLE_CN)
        assert meta.language == "zh-CN"

    def test_extract_english(self):
        from processing.extractor import MetadataExtractor
        meta = MetadataExtractor().extract("test", "Hello world. This is a test document.")
        assert meta.language == "en"

    def test_extract_keywords(self):
        from processing.extractor import MetadataExtractor
        meta = MetadataExtractor().extract("test", SAMPLE_CN)
        assert len(meta.keywords) > 0

    def test_extract_tags_from_content(self):
        from processing.extractor import MetadataExtractor
        tags = MetadataExtractor().extract_tags_from_content(SAMPLE_CN)
        assert "bash" in tags

    def test_add_custom_extractor(self):
        from processing.extractor import MetadataExtractor, DocumentMetadata
        extractor = MetadataExtractor()
        extractor.add_extractor(lambda m, c: m.extra.update({"custom": "value"}))
        meta = extractor.extract("test", "hello")
        assert meta.extra.get("custom") == "value"


# =============================================================================
# Part 5 — Pipeline
# =============================================================================

class TestPipeline:
    @pytest.mark.asyncio
    async def test_process_markdown(self, mock_chunk_repo, mock_doc_service):
        from processing.pipeline import DocumentProcessingPipeline
        pipeline = DocumentProcessingPipeline()
        result = await pipeline.process(
            document_id="doc1",
            content=SAMPLE_CN,
            file_name="guide.md",
            file_type="md",
            chunk_repo=mock_chunk_repo,
            doc_service=mock_doc_service,
        )
        assert result.status == "indexed"
        assert result.chunk_count > 0
        assert result.language == "zh-CN"
        assert mock_doc_service.update_status.called
        assert mock_chunk_repo.create_chunks.called

    @pytest.mark.asyncio
    async def test_process_failure_handling(self, mock_chunk_repo, mock_doc_service):
        from processing.pipeline import DocumentProcessingPipeline

        # 注入一个会失败的 post_step
        async def failing_step(doc_id, chunks, meta):
            raise RuntimeError("Simulated failure")

        pipeline = DocumentProcessingPipeline()
        pipeline.add_post_step(failing_step)

        result = await pipeline.process(
            document_id="doc1",
            content=SAMPLE_CN,
            file_name="guide.md",
            file_type="md",
            chunk_repo=mock_chunk_repo,
            doc_service=mock_doc_service,
        )
        assert result.status == "failed"
        assert "Simulated failure" in result.error_message

    @pytest.mark.asyncio
    async def test_pre_step(self, mock_chunk_repo, mock_doc_service):
        from processing.pipeline import DocumentProcessingPipeline

        def add_prefix(raw, content):
            return raw, ("[PREFIX] " + (content or ""))

        pipeline = DocumentProcessingPipeline()
        pipeline.add_pre_step(add_prefix)

        result = await pipeline.process(
            document_id="doc1",
            content="hello world",
            file_name="test.md",
            file_type="md",
            chunk_repo=mock_chunk_repo,
            doc_service=mock_doc_service,
        )
        assert result.status == "indexed"


# =============================================================================
# Part 6 — Service
# =============================================================================

class TestProcessingService:
    @pytest.mark.asyncio
    async def test_process_success(self, processing_service, mock_doc_service):
        result = await processing_service.process_document("doc1")
        assert result["status"] == "indexed"
        assert result["chunk_count"] > 0
        mock_doc_service.update_status.assert_any_call("doc1", "parsing")

    @pytest.mark.asyncio
    async def test_process_not_found(self, processing_service, mock_doc_service):
        from api.exceptions import ServiceError
        mock_doc_service.get_document_raw = AsyncMock(side_effect=ServiceError(1002, "Document 不存在: bad_id", 404))
        with pytest.raises(ServiceError) as exc:
            await processing_service.process_document("bad_id")
        assert exc.value.code == 1002

    @pytest.mark.asyncio
    async def test_get_chunks(self, processing_service):
        items, total = await processing_service.get_chunks("doc1")
        assert total == 2
        assert items[0]["chunk_id"] == "d1_chunk_0"


# =============================================================================
# Part 7 — Router
# =============================================================================

class TestRouterProcessing:
    def test_process(self, client):
        resp = client.post("/api/v1/documents/doc1/process", json={"file_type": "md"})
        assert resp.status_code == 200
        assert resp.json()["code"] == 0

    def test_process_no_body(self, client):
        resp = client.post("/api/v1/documents/doc1/process")
        assert resp.status_code == 200

    def test_get_chunks(self, client):
        resp = client.get("/api/v1/documents/doc1/chunks")
        assert resp.status_code == 200
        data = resp.json()
        assert data["code"] == 0
        assert len(data["data"]["items"]) == 2

    def test_get_chunks_with_pagination(self, client):
        resp = client.get("/api/v1/documents/doc1/chunks?page=1&page_size=10")
        assert resp.status_code == 200
