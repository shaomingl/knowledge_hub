"""
Knowledge Hub — Collection Pydantic V2 Schemas

对应 MongoDB `collections` collection。
所有时间字段统一使用 ISO 8601 UTC 格式。
"""

from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator


# =============================================================================
# Collection — 请求体
# =============================================================================

class CollectionCreate(BaseModel):
    """创建 Collection 请求体。"""

    name: str = Field(
        ...,
        min_length=2,
        max_length=50,
        description="集合名称，同一 Workspace 下唯一",
        examples=["API 文档", "组件库", "开发规范"],
    )
    description: str | None = Field(
        default=None,
        max_length=500,
        description="集合简介",
        examples=["后端 API 接口文档"],
    )
    icon: str | None = Field(
        default=None,
        max_length=10,
        description="图标（emoji 或图标名）",
        examples=["📁", "🔌"],
    )
    sort: int = Field(
        default=0,
        ge=0,
        description="排序权重，越大越靠前",
        examples=[10],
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

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "API 文档",
                "description": "后端 API 接口文档",
                "icon": "🔌",
                "sort": 10,
            }
        }
    )


class CollectionUpdate(BaseModel):
    """更新 Collection 请求体 — 所有字段可选。"""

    name: str | None = Field(
        default=None, min_length=2, max_length=50,
        description="集合名称",
    )
    description: str | None = Field(
        default=None, max_length=500,
        description="集合简介",
    )
    icon: str | None = Field(
        default=None, max_length=10,
        description="图标",
    )
    sort: int | None = Field(
        default=None, ge=0,
        description="排序权重",
    )

    model_config = ConfigDict(
        json_schema_extra={"example": {"description": "更新后的描述"}}
    )


class CollectionMoveRequest(BaseModel):
    """移动 Collection 到另一 Workspace 的请求体。"""

    target_workspace_id: str = Field(
        ...,
        min_length=24,
        max_length=24,
        description="目标 Workspace 的 24 字符 ObjectId",
        examples=["665a1b2c3d4e5f6a7b8c99"],
    )

    model_config = ConfigDict(
        json_schema_extra={"example": {"target_workspace_id": "665a1b2c3d4e5f6a7b8c99"}}
    )


# =============================================================================
# Collection — 响应体
# =============================================================================

class CollectionResponse(BaseModel):
    """Collection 详情/列表响应。"""

    id: str = Field(..., description="MongoDB ObjectId")
    workspace_id: str = Field(..., description="所属 Workspace ID")
    name: str = Field(..., description="集合名称")
    description: str | None = Field(default=None, description="集合简介")
    icon: str | None = Field(default=None, description="图标")
    sort: int = Field(default=0, description="排序权重")
    document_count: int = Field(default=0, ge=0, description="文档数量（聚合填充）")
    created_at: datetime = Field(...)
    updated_at: datetime = Field(...)

    @field_serializer("created_at", "updated_at")
    def serialize_datetime(self, v: datetime) -> str:
        return v.strftime("%Y-%m-%dT%H:%M:%SZ")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": "665a1b2c3d4e5f6a7b8c9d10",
                "workspace_id": "665a1b2c3d4e5f6a7b8c9d0e",
                "name": "API 文档",
                "description": "后端 API 接口文档",
                "icon": "🔌",
                "sort": 10,
                "document_count": 15,
                "created_at": "2026-06-01T10:00:00Z",
                "updated_at": "2026-07-05T14:30:00Z",
            }
        }
    )
