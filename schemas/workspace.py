"""
Knowledge Hub — Workspace Pydantic V2 Schemas

对应 MongoDB `workspaces` collection 和 `members` collection。
所有时间字段统一使用 ISO 8601 UTC 格式（"2026-07-06T10:00:00Z"）。
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator


# =============================================================================
# 枚举
# =============================================================================

class Visibility(str, Enum):
    """工作空间可见性。"""
    PRIVATE = "private"  # 仅成员可见（默认）
    PUBLIC  = "public"   # 任何人可查看


class MemberRole(str, Enum):
    """工作空间成员角色 — 四级 RBAC。"""
    OWNER  = "owner"   # 创建者，完全控制权
    ADMIN  = "admin"   # 管理员，可管理成员和审核文档
    EDITOR = "editor"  # 编辑者，可创建/编辑自己的文档
    VIEWER = "viewer"  # 只读，仅查看已发布文档 + AI 问答


# =============================================================================
# Workspace — 请求体
# =============================================================================

class WorkspaceCreate(BaseModel):
    """
    创建 Workspace 请求体。

    Example:
        ```json
        {
            "name": "后端团队",
            "description": "后端服务 API 文档、架构设计和运维手册",
            "visibility": "private"
        }
        ```
    """

    name: str = Field(
        ...,
        min_length=2,
        max_length=50,
        description="空间名称，同一用户下唯一",
        examples=["后端团队", "前端技术文档", "实验室项目"],
    )
    description: Optional[str] = Field(
        default=None,
        max_length=500,
        description="空间简介，最长 500 字符",
        examples=["后端服务 API 文档、架构设计和运维手册"],
    )
    visibility: Visibility = Field(
        default=Visibility.PRIVATE,
        description="空间可见性：private=仅成员可见（默认），public=任何人可查看",
        examples=["private", "public"],
    )

    @field_validator("name")
    @classmethod
    def name_must_be_meaningful(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("name 不能为空白字符")
        if len(stripped) < 2:
            raise ValueError("name 至少需要 2 个字符")
        return stripped

    @field_validator("description")
    @classmethod
    def description_must_be_clean(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        stripped = v.strip()
        return stripped if stripped else None

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "后端团队",
                "description": "后端服务 API 文档、架构设计和运维手册",
                "visibility": "private",
            }
        }
    )


class WorkspaceUpdate(BaseModel):
    """
    更新 Workspace 请求体 — 所有字段可选，只传要更新的字段（PATCH 语义）。

    Example:
        ```json
        { "description": "更新后的空间简介" }
        ```
    """

    name: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=50,
        description="新的空间名称（2-50 字符）",
        examples=["后端服务团队"],
    )
    description: Optional[str] = Field(
        default=None,
        max_length=500,
        description="新的空间简介（最长 500 字符）",
        examples=["更新后的空间简介内容"],
    )
    visibility: Optional[Visibility] = Field(
        default=None,
        description="新的可见性设置",
        examples=["public"],
    )

    @field_validator("name")
    @classmethod
    def name_must_be_meaningful(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        stripped = v.strip()
        if not stripped or len(stripped) < 2:
            raise ValueError("name 至少需要 2 个字符")
        return stripped

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "description": "更新后的空间简介内容",
            }
        }
    )


# =============================================================================
# Workspace — 响应体
# =============================================================================

class WorkspaceResponse(BaseModel):
    """
    Workspace 详情响应（列表项 + 详情均使用此模型）。

    对应 MongoDB `workspaces` collection 的核心字段，
    列表场景额外包含 `member_count` / `document_count` 统计。

    Example:
        ```json
        {
            "id": "665a1b2c3d4e5f6a7b8c9d0e",
            "name": "前端团队",
            "description": "前端技术文档和规范",
            "owner_id": "user_abc123",
            "visibility": "private",
            "member_count": 12,
            "document_count": 45,
            "collection_count": 5,
            "collections": [
                {"id": "...", "name": "组件库", "document_count": 15}
            ],
            "created_at": "2026-06-01T10:00:00Z",
            "updated_at": "2026-07-05T14:30:00Z"
        }
        ```
    """

    id: str = Field(
        ...,
        description="MongoDB ObjectId 的字符串表示",
        examples=["665a1b2c3d4e5f6a7b8c9d0e"],
    )
    name: str = Field(
        ...,
        description="空间名称",
        examples=["前端团队"],
    )
    description: Optional[str] = Field(
        default=None,
        description="空间简介",
        examples=["前端技术文档和规范"],
    )
    owner_id: str = Field(
        ...,
        description="创建者 user_id",
        examples=["user_abc123"],
    )
    visibility: Visibility = Field(
        ...,
        description="空间可见性",
        examples=["private"],
    )
    member_count: int = Field(
        default=0,
        ge=0,
        description="成员数量（列表/详情时由后端聚合填充）",
        examples=[12],
    )
    document_count: int = Field(
        default=0,
        ge=0,
        description="文档总数（含所有状态，列表/详情时由后端聚合填充）",
        examples=[45],
    )
    collection_count: int = Field(
        default=0,
        ge=0,
        description="Collection 数量（仅详情接口填充，列表为 0）",
        examples=[5],
    )
    collections: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Collection 简要列表（仅详情接口填充，列表为空数组）",
        examples=[
            [
                {"id": "665a1b2c3d4e5f6a7b8c9d10", "name": "组件库", "document_count": 15},
                {"id": "665a1b2c3d4e5f6a7b8c9d11", "name": "开发规范", "document_count": 20},
            ]
        ],
    )
    created_at: datetime = Field(
        ...,
        description="创建时间（ISO 8601 UTC）",
        examples=["2026-06-01T10:00:00Z"],
    )
    updated_at: datetime = Field(
        ...,
        description="最后更新时间（ISO 8601 UTC）",
        examples=["2026-07-05T14:30:00Z"],
    )

    @field_serializer("created_at", "updated_at")
    def serialize_datetime(self, v: datetime) -> str:
        return v.strftime("%Y-%m-%dT%H:%M:%SZ")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": "665a1b2c3d4e5f6a7b8c9d0e",
                "name": "前端团队",
                "description": "前端技术文档和规范",
                "owner_id": "user_abc123",
                "visibility": "private",
                "member_count": 12,
                "document_count": 45,
                "collection_count": 5,
                "collections": [
                    {"id": "665a1b2c3d4e5f6a7b8c9d10", "name": "组件库", "document_count": 15},
                ],
                "created_at": "2026-06-01T10:00:00Z",
                "updated_at": "2026-07-05T14:30:00Z",
            }
        },
    )


class WorkspaceListResponse(BaseModel):
    """
    Workspace 分页列表响应。

    符合 API 规范：code=0, message="success", data={items, pagination}。
    其中 data.items 为 WorkspaceResponse 列表，pagination 为分页元信息。
    """

    code: int = Field(
        default=0,
        description="业务状态码，0=成功",
        examples=[0],
    )
    message: str = Field(
        default="success",
        description="状态描述",
        examples=["success"],
    )
    data: Dict[str, Any] = Field(
        default_factory=lambda: {"items": [], "pagination": {}},
        description="响应数据，包含 items（WorkspaceResponse 列表）和 pagination（分页信息）",
        examples=[
            {
                "items": [],
                "pagination": {"page": 1, "page_size": 20, "total": 0, "total_pages": 0},
            }
        ],
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "code": 0,
                "message": "success",
                "data": {
                    "items": [
                        {
                            "id": "665a1b2c3d4e5f6a7b8c9d0e",
                            "name": "前端团队",
                            "description": "前端技术文档和规范",
                            "owner_id": "user_abc123",
                            "visibility": "private",
                            "member_count": 12,
                            "document_count": 45,
                            "collection_count": 0,
                            "collections": [],
                            "created_at": "2026-06-01T10:00:00Z",
                            "updated_at": "2026-07-05T14:30:00Z",
                        }
                    ],
                    "pagination": {"page": 1, "page_size": 20, "total": 3, "total_pages": 1},
                },
            }
        }
    )


# =============================================================================
# Workspace — 成员
# =============================================================================

class MemberBase(BaseModel):
    """成员基础字段。"""
    workspace_id: str = Field(
        ...,
        description="所属 Workspace 的 MongoDB ObjectId",
        examples=["665a1b2c3d4e5f6a7b8c9d0e"],
    )
    user_id: str = Field(
        ...,
        description="用户标识（JWT subject）",
        examples=["user_abc123"],
    )
    role: MemberRole = Field(
        ...,
        description="成员角色",
        examples=["admin", "editor"],
    )


class WorkspaceMemberCreate(MemberBase):
    """
    邀请成员请求体。

    Example:
        ```json
        { "workspace_id": "...", "user_id": "user_xyz789", "role": "editor" }
        ```
    """

    @field_validator("role")
    @classmethod
    def role_cannot_be_owner(cls, v: MemberRole) -> MemberRole:
        if v == MemberRole.OWNER:
            raise ValueError("不能通过邀请接口设置 Owner 角色，Owner 由创建空间时自动指定")
        return v

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "workspace_id": "665a1b2c3d4e5f6a7b8c9d0e",
                "user_id": "user_xyz789",
                "role": "editor",
            }
        }
    )


class WorkspaceMemberUpdate(BaseModel):
    """
    修改成员角色请求体。

    Example:
        ```json
        { "role": "admin" }
        ```
    """

    role: MemberRole = Field(
        ...,
        description="新的成员角色",
        examples=["admin"],
    )

    @field_validator("role")
    @classmethod
    def role_cannot_be_owner(cls, v: MemberRole) -> MemberRole:
        if v == MemberRole.OWNER:
            raise ValueError("不能将成员设置为 Owner 角色")
        return v

    model_config = ConfigDict(
        json_schema_extra={
            "example": {"role": "admin"}
        }
    )


class WorkspaceMemberResponse(MemberBase):
    """
    成员信息响应。

    Example:
        ```json
        {
            "workspace_id": "665a1b2c3d4e5f6a7b8c9d0e",
            "user_id": "user_abc123",
            "role": "admin",
            "joined_at": "2026-06-01T10:00:00Z"
        }
        ```
    """

    joined_at: datetime = Field(
        ...,
        description="加入时间（ISO 8601 UTC）",
        examples=["2026-06-01T10:00:00Z"],
    )

    @field_serializer("joined_at")
    def serialize_datetime(self, v: datetime) -> str:
        return v.strftime("%Y-%m-%dT%H:%M:%SZ")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "workspace_id": "665a1b2c3d4e5f6a7b8c9d0e",
                "user_id": "user_abc123",
                "role": "admin",
                "joined_at": "2026-06-01T10:00:00Z",
            }
        },
    )


# =============================================================================
# 统一分页模型（后续所有列表接口复用）
# =============================================================================

class PaginationMeta(BaseModel):
    """分页元信息。"""
    page: int = Field(
        ...,
        ge=1,
        description="当前页码，从 1 开始",
        examples=[1],
    )
    page_size: int = Field(
        ...,
        ge=1,
        le=100,
        description="每页条数",
        examples=[20],
    )
    total: int = Field(
        ...,
        ge=0,
        description="总记录数",
        examples=[156],
    )
    total_pages: int = Field(
        ...,
        ge=0,
        description="总页数",
        examples=[8],
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {"page": 1, "page_size": 20, "total": 156, "total_pages": 8}
        }
    )
