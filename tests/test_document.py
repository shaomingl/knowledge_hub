"""
Knowledge Hub — Document 模块测试

覆盖：Schema 校验 / Service 业务逻辑 / Router HTTP 端点
"""

import copy
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

# =============================================================================
# Sample Data
# =============================================================================

SAMPLE_COLL = {
    "_id": "665a1b2c3d4e5f6a7b8c9d10",
    "id": "665a1b2c3d4e5f6a7b8c9d10",
    "workspace_id": "665a1b2c3d4e5f6a7b8c9d0e",
    "name": "API 文档",
}

SAMPLE_DOC = {
    "_id": "665a1b2c3d4e5f6a7b8c9d20",
    "id": "665a1b2c3d4e5f6a7b8c9d20",
    "collection_id": "665a1b2c3d4e5f6a7b8c9d10",
    "title": "Redis 配置指南",
    "content": "# Redis 配置\n\n## 安装\n\n```bash\nbrew install redis\n```",
    "file_name": "redis-guide.md",
    "file_type": "md",
    "file_size": 3500,
    "status": "uploaded",
    "version": 1,
    "tags": [],
    "metadata": {},
    "created_by": "user_abc",
    "created_at": "2026-07-06T10:00:00Z",
    "updated_at": "2026-07-06T10:00:00Z",
}


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def mock_doc_repo():
    repo = MagicMock()
    repo.create = AsyncMock(return_value=copy.deepcopy(SAMPLE_DOC))
    repo.find_by_id = AsyncMock(return_value=copy.deepcopy(SAMPLE_DOC))
    repo.update = AsyncMock(return_value=copy.deepcopy(SAMPLE_DOC))
    repo.update_status = AsyncMock(return_value=copy.deepcopy(SAMPLE_DOC))
    repo.delete = AsyncMock(return_value=True)
    repo.exists_by_title = AsyncMock(return_value=False)
    repo.find_by_collection = AsyncMock(return_value=([copy.deepcopy(SAMPLE_DOC)], 1))
    repo.count = AsyncMock(return_value=0)
    return repo


@pytest.fixture
def mock_collection_repo():
    repo = MagicMock()
    repo.find_by_id = AsyncMock(return_value=copy.deepcopy(SAMPLE_COLL))
    return repo


@pytest.fixture
def mock_member_repo():
    repo = MagicMock()
    repo.find_role = AsyncMock(return_value="owner")
    return repo


@pytest.fixture
def service(mock_doc_repo, mock_collection_repo, mock_member_repo):
    from services.document_service import DocumentService
    return DocumentService(
        MagicMock(),
        doc_repo=mock_doc_repo,
        collection_repo=mock_collection_repo,
        member_repo=mock_member_repo,
    )


@pytest.fixture
def client(service):
    from fastapi import FastAPI
    from routers.document_router import (
        router, get_db, get_document_service, get_current_user,
    )
    from api.exceptions import register_exception_handlers

    app = FastAPI(title="Test")
    register_exception_handlers(app)
    app.dependency_overrides[get_db] = lambda: MagicMock()
    app.dependency_overrides[get_document_service] = lambda: service
    app.dependency_overrides[get_current_user] = lambda: "user_abc"
    app.include_router(router)
    return TestClient(app)


# =============================================================================
# Schema
# =============================================================================

class TestSchemaValidation:
    def test_create_valid(self):
        from schemas.document import DocumentCreate
        d = DocumentCreate(title="Redis 配置", content="# Hello")
        assert d.title == "Redis 配置"

    def test_create_title_too_short(self):
        from schemas.document import DocumentCreate
        with pytest.raises(ValueError):
            DocumentCreate(title="A", content="test")

    def test_create_title_too_long(self):
        from schemas.document import DocumentCreate
        with pytest.raises(ValueError):
            DocumentCreate(title="A" * 201, content="test")

    def test_create_content_over_limit(self):
        from schemas.document import DocumentCreate
        with pytest.raises(ValueError):
            DocumentCreate(title="test", content="A" * 500_001)

    def test_update_partial(self):
        from schemas.document import DocumentUpdate
        u = DocumentUpdate(title="new title")
        assert u.title == "new title"
        assert u.content is None

    def test_status_update_valid(self):
        from schemas.document import DocumentStatusUpdate, DocStatus
        s = DocumentStatusUpdate(status=DocStatus.INDEXED)
        assert s.status == DocStatus.INDEXED

    def test_doc_status_enum(self):
        from schemas.document import DocStatus
        assert DocStatus.UPLOADED.value == "uploaded"
        assert DocStatus.INDEXED.value == "indexed"

    def test_response_datetime(self):
        from datetime import datetime
        from schemas.document import DocumentResponse
        r = DocumentResponse(
            id="abc", collection_id="c1", title="t", content="c",
            created_by="u1",
            created_at="2026-07-06T10:00:00Z", updated_at="2026-07-06T12:00:00Z",
        )
        assert isinstance(r.created_at, datetime)


# =============================================================================
# Service
# =============================================================================

class TestServiceCreate:
    @pytest.mark.asyncio
    async def test_success(self, service, mock_doc_repo):
        result = await service.create_document(
            collection_id="col1", user_id="user_abc",
            title="新文档", content="# Hello",
        )
        assert result["title"] == "Redis 配置指南"
        mock_doc_repo.exists_by_title.assert_called_once()

    @pytest.mark.asyncio
    async def test_duplicate_title(self, service, mock_doc_repo):
        from api.exceptions import ServiceError
        mock_doc_repo.exists_by_title.return_value = True
        with pytest.raises(ServiceError) as exc:
            await service.create_document(
                collection_id="col1", user_id="user_abc",
                title="重复文档", content="# Test",
            )
        assert exc.value.code == 1003

    @pytest.mark.asyncio
    async def test_collection_not_found(self, service, mock_collection_repo):
        from api.exceptions import CollectionNotFoundError
        mock_collection_repo.find_by_id.return_value = None
        with pytest.raises(CollectionNotFoundError):
            await service.create_document(
                collection_id="bad_id", user_id="user_abc",
                title="test", content="# T",
            )


class TestServiceDelete:
    @pytest.mark.asyncio
    async def test_success(self, service):
        result = await service.delete_document("doc1", "user_abc")
        assert result is True

    @pytest.mark.asyncio
    async def test_not_found(self, service, mock_doc_repo):
        from api.exceptions import ServiceError
        mock_doc_repo.find_by_id.return_value = None
        with pytest.raises(ServiceError) as exc:
            await service.delete_document("bad_id", "user_abc")
        assert exc.value.code == 1002

    @pytest.mark.asyncio
    async def test_not_author(self, service, mock_member_repo):
        """非作者不能删除他人文档（非 Admin/Owner）。"""
        from api.exceptions import PermissionDeniedError
        mock_member_repo.find_role = AsyncMock(return_value="editor")
        with pytest.raises(PermissionDeniedError):
            await service.delete_document("doc1", "other_user")


class TestServiceList:
    @pytest.mark.asyncio
    async def test_success(self, service):
        items, total = await service.list_documents("col1", "user_abc")
        assert total == 1
        assert "content" not in items[0]  # 列表不返正文


class TestServiceStatus:
    @pytest.mark.asyncio
    async def test_update_to_parsing(self, service):
        """uploaded → parsing 合法流转。"""
        result = await service.update_status("doc1", "parsing")
        assert result is not None

    @pytest.mark.asyncio
    async def test_update_failed(self, service):
        """uploaded → failed 合法流转。"""
        result = await service.update_status("doc1", "failed", error_message="Parse error")
        assert result is not None

    @pytest.mark.asyncio
    async def test_invalid_transition(self, service):
        """uploaded → indexed 非法流转（跳过了 parsing）。"""
        from api.exceptions import ServiceError
        with pytest.raises(ServiceError) as exc:
            await service.update_status("doc1", "indexed")
        assert exc.value.code == 1004

    @pytest.mark.asyncio
    async def test_terminal_no_transition(self, service, mock_doc_repo):
        """indexed 是终端状态，不可再流转。"""
        from api.exceptions import ServiceError
        indexed_doc = {**SAMPLE_DOC, "status": "indexed"}
        mock_doc_repo.find_by_id = AsyncMock(return_value=copy.deepcopy(indexed_doc))
        with pytest.raises(ServiceError) as exc:
            await service.update_status("doc1", "failed")
        assert exc.value.code == 1004

    @pytest.mark.asyncio
    async def test_retry_from_failed(self, service, mock_doc_repo):
        """failed → uploaded 合法流转（重试）。"""
        failed_doc = {**SAMPLE_DOC, "status": "failed"}
        mock_doc_repo.find_by_id = AsyncMock(return_value=copy.deepcopy(failed_doc))
        result = await service.update_status("doc1", "uploaded")
        assert result is not None


class TestServiceUpdate:
    @pytest.mark.asyncio
    async def test_content_change_invalidates_chunks_and_vectors(
        self, mock_doc_repo, mock_collection_repo, mock_member_repo,
    ):
        from services.document_service import DocumentService

        chunks = MagicMock()
        chunks.delete_many = AsyncMock(return_value=MagicMock(deleted_count=2))
        db = MagicMock()
        db.__getitem__.return_value = chunks
        vector_repo = MagicMock()
        vector_repo.delete_by_document = AsyncMock()
        service = DocumentService(
            db,
            doc_repo=mock_doc_repo,
            collection_repo=mock_collection_repo,
            member_repo=mock_member_repo,
            vector_repo=vector_repo,
        )

        await service.update_document("doc1", "user_abc", {"content": "new body"})

        update = mock_doc_repo.update.call_args.args[1]
        assert update["status"] == "uploaded"
        chunks.delete_many.assert_awaited_once_with({"document_id": "doc1"})
        vector_repo.delete_by_document.assert_awaited_once_with(
            SAMPLE_COLL["workspace_id"], "doc1"
        )


# =============================================================================
# Router
# =============================================================================

class TestRouterCRUD:
    def test_list(self, client):
        resp = client.get("/api/v1/collections/col1/documents")
        assert resp.status_code == 200
        assert resp.json()["code"] == 0

    def test_list_with_filters(self, client):
        resp = client.get(
            "/api/v1/collections/col1/documents?page=1&page_size=10&keyword=Redis&status=uploaded"
        )
        assert resp.status_code == 200

    def test_create(self, client):
        resp = client.post(
            "/api/v1/collections/col1/documents",
            json={"title": "新文档", "content": "# Hello"},
        )
        assert resp.status_code == 201
        assert resp.json()["code"] == 0

    def test_get(self, client):
        resp = client.get("/api/v1/documents/doc1")
        assert resp.status_code == 200

    def test_update(self, client):
        resp = client.put(
            "/api/v1/documents/doc1",
            json={"title": "updated"},
        )
        assert resp.status_code == 200

    def test_delete(self, client):
        resp = client.delete("/api/v1/documents/doc1")
        assert resp.status_code == 200

    def test_update_status(self, client):
        resp = client.patch(
            "/api/v1/documents/doc1/status",
            json={"status": "parsing"},
        )
        assert resp.status_code == 200


class TestRouterValidation:
    def test_create_empty_title(self, client):
        resp = client.post(
            "/api/v1/collections/col1/documents",
            json={"title": "A", "content": "test"},
        )
        assert resp.status_code == 422

    def test_create_empty_body(self, client):
        resp = client.post("/api/v1/collections/col1/documents", json={})
        assert resp.status_code == 422

    def test_update_empty_body(self, client):
        resp = client.put("/api/v1/documents/doc1", json={})
        assert resp.status_code == 400
        assert resp.json()["code"] == 1001

    def test_page_size_over_limit(self, client):
        resp = client.get("/api/v1/collections/col1/documents?page_size=101")
        assert resp.status_code == 422
