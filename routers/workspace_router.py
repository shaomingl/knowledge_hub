"""
Knowledge Hub — Workspace Router

RESTful API 路由。所有业务异常由全局 exception handler 统一处理。
"""

from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from api.exceptions import ServiceError
from repositories.member_repository import MemberRepository
from repositories.workspace_repository import WorkspaceRepository
from routers._common import get_db, get_current_user, get_vector_repository, ok, paginated_ok
from schemas.workspace import (
    MemberRole,
    WorkspaceCreate,
    WorkspaceMemberCreate,
    WorkspaceMemberUpdate,
    WorkspaceUpdate,
)
from services.workspace_service import WorkspaceService

router = APIRouter(prefix="/api/v1/workspaces", tags=["Workspaces"])


# =============================================================================
# DI
# =============================================================================

def get_workspace_service(db: AsyncIOMotorDatabase = Depends(get_db)) -> WorkspaceService:
    return WorkspaceService(
        db,
        workspace_repo=WorkspaceRepository(db),
        member_repo=MemberRepository(db),
        vector_repo=get_vector_repository(),
    )


# =============================================================================
# Workspace CRUD
# =============================================================================

@router.get("", summary="获取工作空间列表",
            description="返回当前用户所属的所有 Workspace。支持 keyword 搜索和 role 筛选。")
async def list_workspaces(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    keyword: str | None = Query(default=None, max_length=100),
    role: str | None = Query(default=None),
    user_id: str = Depends(get_current_user),
    svc: WorkspaceService = Depends(get_workspace_service),
):
    items, total = await svc.list_workspaces(
        user_id=user_id, page=page, page_size=page_size, keyword=keyword, role=role,
    )
    return paginated_ok(items, page=page, page_size=page_size, total=total)


@router.post("", status_code=201, summary="创建工作空间",
             description="创建新 Workspace。自动初始化默认 Collection 并将创建者设为 Owner。")
async def create_workspace(
    body: WorkspaceCreate,
    user_id: str = Depends(get_current_user),
    svc: WorkspaceService = Depends(get_workspace_service),
):
    workspace = await svc.create_workspace(
        name=body.name, owner_id=user_id,
        description=body.description, visibility=body.visibility,
    )
    return ok(workspace, "Workspace 创建成功")


@router.get("/{workspace_id}", summary="获取工作空间详情",
            description="获取 Workspace 完整信息。private 空间仅成员可访问。")
async def get_workspace(
    workspace_id: str,
    user_id: str = Depends(get_current_user),
    svc: WorkspaceService = Depends(get_workspace_service),
):
    workspace = await svc.get_workspace(workspace_id, user_id=user_id)
    return ok(workspace)


@router.put("/{workspace_id}", summary="更新工作空间",
            description="部分更新 Workspace。名称变更时检查唯一性。权限：Admin/Owner。")
async def update_workspace(
    workspace_id: str,
    body: WorkspaceUpdate,
    user_id: str = Depends(get_current_user),
    svc: WorkspaceService = Depends(get_workspace_service),
):
    update_data = body.model_dump(exclude_none=True)
    if not update_data:
        raise ServiceError(1001, "没有需要更新的字段", 400)
    workspace = await svc.update_workspace(workspace_id, user_id, update_data)
    return ok(workspace, "Workspace 已更新")


@router.delete("/{workspace_id}", summary="删除工作空间",
               description="删除 Workspace。默认拒绝非空空间，使用 ?force=true 强制删除。权限：仅 Owner。")
async def delete_workspace(
    workspace_id: str,
    force: bool = Query(default=False),
    user_id: str = Depends(get_current_user),
    svc: WorkspaceService = Depends(get_workspace_service),
):
    await svc.delete_workspace(workspace_id, user_id, force=force)
    return ok(None, "Workspace 已删除")


# =============================================================================
# Member
# =============================================================================

@router.get("/{workspace_id}/members", summary="获取成员列表",
            description="返回指定 Workspace 的所有成员。空间成员即可查看。")
async def list_members(
    workspace_id: str,
    role: str | None = Query(default=None),
    user_id: str = Depends(get_current_user),
    svc: WorkspaceService = Depends(get_workspace_service),
):
    members = await svc.list_members(workspace_id, user_id, role_filter=role)
    return ok(members)


@router.post("/{workspace_id}/members", status_code=201, summary="邀请成员",
             description="邀请新成员加入。不能邀请自己、不能设 Owner。权限：Admin/Owner。")
async def invite_member(
    workspace_id: str,
    body: WorkspaceMemberCreate,
    user_id: str = Depends(get_current_user),
    svc: WorkspaceService = Depends(get_workspace_service),
):
    member = await svc.invite_member(
        workspace_id=workspace_id,
        inviter_user_id=user_id,
        target_user_id=body.user_id,
        role=MemberRole(body.role.value),
    )
    return ok(member, "成员已邀请")


@router.put("/{workspace_id}/members/{target_user_id}", summary="修改成员角色",
            description="修改指定成员的角色。不能修改 Owner、不能设 Owner、不能自我降级。权限：Admin/Owner。")
async def update_member_role(
    workspace_id: str,
    target_user_id: str,
    body: WorkspaceMemberUpdate,
    user_id: str = Depends(get_current_user),
    svc: WorkspaceService = Depends(get_workspace_service),
):
    member = await svc.update_member_role(
        workspace_id=workspace_id,
        operator_user_id=user_id,
        target_user_id=target_user_id,
        new_role=MemberRole(body.role.value),
    )
    return ok(member, "角色已更新")


@router.delete("/{workspace_id}/members/{target_user_id}", summary="移除成员",
               description="从 Workspace 中移除成员。不能移除 Owner、不能移除自己。权限：Admin/Owner。")
async def remove_member(
    workspace_id: str,
    target_user_id: str,
    user_id: str = Depends(get_current_user),
    svc: WorkspaceService = Depends(get_workspace_service),
):
    await svc.remove_member(
        workspace_id=workspace_id,
        operator_user_id=user_id,
        target_user_id=target_user_id,
    )
    return ok(None, "成员已移除")
