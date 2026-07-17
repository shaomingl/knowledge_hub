"""
Knowledge Hub — Collection 模块测试

覆盖：Schema 校验 / Service 业务逻辑 / Router HTTP 端点
"""

import copy
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

# =============================================================================
# Sample Data
# =============================================================================

SAMPLE_WS = {
    "id": "665a1b2c3d4e5f6a7b8c9d0e",
    "name": "测试空间",
    "owner_id": "user_abc",
    "visibility": "private",
}

SAMPLE_COLL = {
    "_id": "665a1b2c3d4e5f6a7b8c9d10",
    "workspace_id": "665a1b2c3d4e5f6a7b8c9d0e",
    "name": "API 文档",
    "description": "接口文档",
    "icon": "📁",
    "sort": 10,
    "document_count": 3,
    "created_at": "2026-07-06T10:00:00Z",
    "updated_at": "2026-07-06T10:00:00Z",
}


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def mock_repo():
    repo = MagicMock()
    repo.create = AsyncMock(return_value=copy.deepcopy(SAMPLE_COLL))
    repo.find_by_id = AsyncMock(return_value=copy.deepcopy(SAMPLE_COLL))
    repo.update = AsyncMock(return_value=copy.deepcopy(SAMPLE_COLL))
    repo.delete = AsyncMock(return_value=True)
    repo.exists_by_name = AsyncMock(return_value=False)
    repo.find_by_workspace = AsyncMock(return_value=([copy.deepcopy(SAMPLE_COLL)], 1))
    repo.count = AsyncMock(return_value=0)
    return repo


@pytest.fixture
def mock_member_repo():
    repo = MagicMock()
    repo.find_role = AsyncMock(return_value="owner")
    repo.get_workspace_ids_by_user = AsyncMock(return_value=["665a1b2c3d4e5f6a7b8c9d0e"])
    return repo


@pytest.fixture
def mock_workspace_repo():
    repo = MagicMock()
    repo.find_by_id = AsyncMock(return_value=copy.deepcopy(SAMPLE_WS))
    return repo


@pytest.fixture
def mock_db():
    db = MagicMock()
    docs = MagicMock()
    docs.count_documents = AsyncMock(return_value=0)
    docs.delete_many = AsyncMock(return_value=MagicMock(deleted_count=0))
    db.__getitem__ = MagicMock(return_value=docs)
    db["documents"] = docs
    return db


@pytest.fixture
def service(mock_db, mock_repo, mock_member_repo, mock_workspace_repo):
    from services.collection_service import CollectionService
    return CollectionService(
        mock_db,
        collection_repo=mock_repo,
        member_repo=mock_member_repo,
        workspace_repo=mock_workspace_repo,
    )


@pytest.fixture
def client(service):
    from fastapi import FastAPI
    from routers.collection_router import (
        router, get_db, get_collection_service, get_current_user,
    )
    from api.exceptions import register_exception_handlers

    app = FastAPI(title="Test")
    register_exception_handlers(app)
    app.dependency_overrides[get_db] = lambda: MagicMock()
    app.dependency_overrides[get_collection_service] = lambda: service
    app.dependency_overrides[get_current_user] = lambda: "user_abc"
    app.include_router(router)
    return TestClient(app)


# =============================================================================
# Schema
# =============================================================================

class TestSchemaValidation:
    def test_create_valid(self):
        from schemas.collection import CollectionCreate
        c = CollectionCreate(name="API 文档", description="desc", icon="📁", sort=10)
        assert c.name == "API 文档"
        assert c.sort == 10

    def test_create_defaults(self):
        from schemas.collection import CollectionCreate
        c = CollectionCreate(name="test")
        assert c.sort == 0
        assert c.icon is None

    def test_create_name_too_short(self):
        from schemas.collection import CollectionCreate
        with pytest.raises(ValueError):
            CollectionCreate(name="A")

    def test_create_name_empty(self):
        from schemas.collection import CollectionCreate
        with pytest.raises(ValueError):
            CollectionCreate(name="   ")

    def test_update_partial(self):
        from schemas.collection import CollectionUpdate
        u = CollectionUpdate(description="new")
        assert u.description == "new"
        assert u.name is None

    def test_move_request_valid(self):
        from schemas.collection import CollectionMoveRequest
        m = CollectionMoveRequest(target_workspace_id="665a1b2c3d4e5f6a7b8c99aa")
        assert m.target_workspace_id == "665a1b2c3d4e5f6a7b8c99aa"

    def test_move_request_too_short(self):
        from schemas.collection import CollectionMoveRequest
        with pytest.raises(ValueError):
            CollectionMoveRequest(target_workspace_id="short")

    def test_response_datetime(self):
        from datetime import datetime
        from schemas.collection import CollectionResponse
        r = CollectionResponse(
            id="abc", workspace_id="ws1", name="test",
            created_at="2026-07-06T10:00:00Z", updated_at="2026-07-06T12:00:00Z",
        )
        assert isinstance(r.created_at, datetime)


# =============================================================================
# Service
# =============================================================================

class TestServiceCreate:
    @pytest.mark.asyncio
    async def test_success(self, service, mock_repo):
        result = await service.create_collection(
            name="新集合", workspace_id="ws1", user_id="user_abc",
        )
        assert result["name"] == "API 文档"
        mock_repo.exists_by_name.assert_called_once()

    @pytest.mark.asyncio
    async def test_duplicate_name(self, service, mock_repo):
        from api.exceptions import ServiceError
        mock_repo.exists_by_name.return_value = True
        with pytest.raises(ServiceError) as exc:
            await service.create_collection(name="API 文档", workspace_id="ws1", user_id="user_abc")
        assert exc.value.code == 1003

    @pytest.mark.asyncio
    async def test_workspace_not_found(self, service, mock_workspace_repo):
        from api.exceptions import WorkspaceNotFoundError
        mock_workspace_repo.find_by_id.return_value = None
        with pytest.raises(WorkspaceNotFoundError):
            await service.create_collection(name="test", workspace_id="bad_id", user_id="user_abc")


class TestServiceDelete:
    @pytest.mark.asyncio
    async def test_success(self, service, mock_repo):
        result = await service.delete_collection("col1", "user_abc")
        assert result is True

    @pytest.mark.asyncio
    async def test_not_empty_no_force(self, service, mock_db):
        from api.exceptions import ServiceError
        mock_db["documents"].count_documents = AsyncMock(return_value=5)
        with pytest.raises(ServiceError) as exc:
            await service.delete_collection("col1", "user_abc")
        assert exc.value.code == 1004

    @pytest.mark.asyncio
    async def test_not_empty_force(self, service, mock_db):
        mock_db["documents"].count_documents = AsyncMock(return_value=5)
        result = await service.delete_collection("col1", "user_abc", force=True)
        assert result is True

    @pytest.mark.asyncio
    async def test_permission_denied(self, service, mock_member_repo):
        from api.exceptions import PermissionDeniedError
        mock_member_repo.find_role = AsyncMock(return_value="viewer")
        with pytest.raises(PermissionDeniedError):
            await service.delete_collection("col1", "user_viewer")

    @pytest.mark.asyncio
    async def test_collection_not_found(self, service, mock_repo):
        from api.exceptions import CollectionNotFoundError
        mock_repo.find_by_id.return_value = None
        with pytest.raises(CollectionNotFoundError):
            await service.delete_collection("col1", "user_abc")

    @pytest.mark.asyncio
    async def test_invalid_id(self, service, mock_repo):
        from api.exceptions import InvalidObjectIdError
        # _require_collection calls repo.find_by_id which calls _to_oid.
        # Mock raising ValueError to trigger InvalidObjectIdError.
        mock_repo.find_by_id = MagicMock(side_effect=ValueError("无效的 ObjectId 格式: bad"))
        with pytest.raises(InvalidObjectIdError):
            await service.delete_collection("not-valid-oid", "user_abc")


class TestServiceList:
    @pytest.mark.asyncio
    async def test_success(self, service):
        items, total = await service.list_collections("ws1", "user_abc")
        assert total == 1
        assert items[0]["name"] == "API 文档"


class TestServiceMove:
    @pytest.mark.asyncio
    async def test_success(self, service, mock_member_repo, mock_workspace_repo):
        mock_member_repo.find_role = AsyncMock(return_value="owner")
        mock_workspace_repo.find_by_id.return_value = copy.deepcopy(SAMPLE_WS)
        result = await service.move_collection("col1", "target_ws", "user_abc")
        assert result is not None

    @pytest.mark.asyncio
    async def test_move_same_workspace(self, service):
        """移动回同一空间 → 幂等返回成功。"""
        result = await service.move_collection(
            "col1", SAMPLE_COLL["workspace_id"], "user_abc"
        )
        assert result is not None

    @pytest.mark.asyncio
    async def test_move_target_not_found(self, service, mock_member_repo, mock_workspace_repo):
        """目标空间不存在 → WorkspaceNotFoundError（非 403）。"""
        from api.exceptions import WorkspaceNotFoundError
        mock_member_repo.find_role = AsyncMock(return_value="owner")
        mock_workspace_repo.find_by_id.return_value = None  # 目标空间不存在
        with pytest.raises(WorkspaceNotFoundError):
            await service.move_collection("col1", "bad_target", "user_abc")

    @pytest.mark.asyncio
    async def test_move_name_conflict(self, service, mock_member_repo, mock_workspace_repo, mock_repo):
        """目标空间有同名集合 → ServiceError 1003。"""
        from api.exceptions import ServiceError
        mock_member_repo.find_role = AsyncMock(return_value="owner")
        mock_workspace_repo.find_by_id.return_value = copy.deepcopy(SAMPLE_WS)
        mock_repo.exists_by_name.return_value = True
        with pytest.raises(ServiceError) as exc:
            await service.move_collection("col1", "target_ws", "user_abc")
        assert exc.value.code == 1003


# =============================================================================
# Router
# =============================================================================

class TestRouterCRUD:
    def test_list(self, client):
        resp = client.get("/api/v1/workspaces/ws1/collections")
        assert resp.status_code == 200
        assert resp.json()["code"] == 0

    def test_create(self, client):
        resp = client.post(
            "/api/v1/workspaces/ws1/collections",
            json={"name": "新集合", "icon": "📁", "sort": 5},
        )
        assert resp.status_code == 201
        assert resp.json()["code"] == 0

    def test_get(self, client):
        resp = client.get("/api/v1/collections/col1")
        assert resp.status_code == 200

    def test_update(self, client):
        resp = client.put(
            "/api/v1/collections/col1",
            json={"description": "updated"},
        )
        assert resp.status_code == 200

    def test_delete(self, client):
        resp = client.delete("/api/v1/collections/col1")
        assert resp.status_code == 200

    def test_move(self, client):
        resp = client.patch(
            "/api/v1/collections/col1/move",
            json={"target_workspace_id": "665a1b2c3d4e5f6a7b8c99aa"},
        )
        assert resp.status_code == 200

    def test_list_with_params(self, client):
        resp = client.get("/api/v1/workspaces/ws1/collections?page=2&page_size=5&keyword=API")
        assert resp.status_code == 200


class TestRouterValidation:
    def test_create_empty_name(self, client):
        resp = client.post("/api/v1/workspaces/ws1/collections", json={"name": "   "})
        assert resp.status_code == 422

    def test_create_name_too_short(self, client):
        resp = client.post("/api/v1/workspaces/ws1/collections", json={"name": "A"})
        assert resp.status_code == 422

    def test_update_empty_body(self, client):
        resp = client.put("/api/v1/collections/col1", json={})
        assert resp.status_code == 400
        assert resp.json()["code"] == 1001

    def test_move_missing_target(self, client):
        resp = client.patch("/api/v1/collections/col1/move", json={})
        assert resp.status_code == 422  # Pydantic validation now with CollectionMoveRequest

    def test_move_target_too_short(self, client):
        resp = client.patch(
            "/api/v1/collections/col1/move",
            json={"target_workspace_id": "short"},
        )
        assert resp.status_code == 422

    def test_page_size_over_limit(self, client):
        resp = client.get("/api/v1/workspaces/ws1/collections?page_size=101")
        assert resp.status_code == 422
