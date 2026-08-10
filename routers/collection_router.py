"""
Knowledge Hub — Collection Router

RESTful API 路由。业务异常由全局 handler 统一处理。
"""

from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from api.exceptions import ServiceError
from repositories.collection_repository import CollectionRepository
from repositories.member_repository import MemberRepository
from repositories.workspace_repository import WorkspaceRepository
from routers._common import get_db, get_current_user, get_vector_repository, ok, paginated_ok
from schemas.collection import (
    CollectionCreate,
    CollectionMoveRequest,
    CollectionUpdate,
)
from services.collection_service import CollectionService

router = APIRouter(prefix="/api/v1", tags=["Collections"])


# =============================================================================
# DI
# =============================================================================

def get_collection_service(db: AsyncIOMotorDatabase = Depends(get_db)) -> CollectionService:
    return CollectionService(
        db,
        collection_repo=CollectionRepository(db),
        member_repo=MemberRepository(db),
        workspace_repo=WorkspaceRepository(db),
        vector_repo=get_vector_repository(),
    )


# =============================================================================
# Routes
# =============================================================================

@router.get("/workspaces/{workspace_id}/collections", summary="获取集合列表",
            description="按 Workspace 分页查询所有 Collection。支持 keyword 模糊搜索，按 sort + 创建时间排序。")
async def list_collections(
    workspace_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    keyword: str | None = Query(default=None, max_length=100),
    user_id: str = Depends(get_current_user),
    svc: CollectionService = Depends(get_collection_service),
):
    items, total = await svc.list_collections(
        workspace_id=workspace_id, user_id=user_id,
        page=page, page_size=page_size, keyword=keyword,
    )
    return paginated_ok(items, page=page, page_size=page_size, total=total)


@router.post("/workspaces/{workspace_id}/collections", status_code=201, summary="创建集合",
             description="在指定 Workspace 下创建 Collection。名称同一空间下唯一。权限：Admin/Owner。")
async def create_collection(
    workspace_id: str,
    body: CollectionCreate,
    user_id: str = Depends(get_current_user),
    svc: CollectionService = Depends(get_collection_service),
):
    coll = await svc.create_collection(
        name=body.name, workspace_id=workspace_id, user_id=user_id,
        description=body.description, icon=body.icon, sort=body.sort,
    )
    return ok(coll, "Collection 创建成功")


@router.get("/collections/{collection_id}", summary="获取集合详情",
            description="获取单个 Collection 信息，包含实时 document_count。权限：空间成员。")
async def get_collection(
    collection_id: str,
    user_id: str = Depends(get_current_user),
    svc: CollectionService = Depends(get_collection_service),
):
    coll = await svc.get_collection(collection_id, user_id=user_id)
    return ok(coll)


@router.put("/collections/{collection_id}", summary="更新集合",
            description="部分更新 Collection（PATCH 语义）。名称冲突时返回 1003。权限：Admin/Owner。")
async def update_collection(
    collection_id: str,
    body: CollectionUpdate,
    user_id: str = Depends(get_current_user),
    svc: CollectionService = Depends(get_collection_service),
):
    update_data = body.model_dump(exclude_none=True)
    if not update_data:
        raise ServiceError(1001, "没有需要更新的字段", 400)
    coll = await svc.update_collection(collection_id, user_id, update_data)
    return ok(coll, "Collection 已更新")


@router.delete("/collections/{collection_id}", summary="删除集合",
              description="删除 Collection。默认拒绝含文档的删除，使用 ?force=true 强制删除。权限：Admin/Owner。")
async def delete_collection(
    collection_id: str,
    force: bool = Query(default=False),
    user_id: str = Depends(get_current_user),
    svc: CollectionService = Depends(get_collection_service),
):
    await svc.delete_collection(collection_id, user_id, force=force)
    return ok(None, "Collection 已删除")


@router.patch("/collections/{collection_id}/move", summary="移动集合到其他空间",
              description="将 Collection 从来源 Workspace 迁移到目标 Workspace。需同时是两个空间的 Owner。")
async def move_collection(
    collection_id: str,
    body: CollectionMoveRequest,
    user_id: str = Depends(get_current_user),
    svc: CollectionService = Depends(get_collection_service),
):
    coll = await svc.move_collection(collection_id, body.target_workspace_id, user_id)
    return ok(coll, "Collection 已移动")
