"""
Knowledge Hub — Document Pydantic V2 Schemas

对应 MongoDB `documents` collection。
所有时间字段统一使用 ISO 8601 UTC 格式。
"""

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator


class DocStatus(str, Enum):
    """文档处理状态。"""
    UPLOADED = "uploaded"   # 已上传，待解析
    PARSING  = "parsing"    # 解析中
    INDEXED  = "indexed"    # 已切片+向量化，可检索
    FAILED   = "failed"     # 解析/索引失败


# =============================================================================
# 请求体
# =============================================================================

class DocumentCreate(BaseModel):
    """创建 Document 请求体。"""

    title: str = Field(
        ..., min_length=2, max_length=200,
        description="文档标题",
        examples=["Redis 缓存配置指南"],
    )
    content: str = Field(
        ...,
        max_length=500_000,
        description="文档正文（Markdown），最长 500KB",
        examples=["# Redis 配置\n\n## 安装\n\n```bash\nbrew install redis\n```\n\n"],
    )
    file_name: str | None = Field(
        default=None, max_length=255,
        description="原始文件名（上传时填写）",
    )
    file_type: str | None = Field(
        default=None,
        description="文件类型：md / txt / json",
        examples=["md"],
    )
    file_size: int | None = Field(
        default=None, ge=0,
        description="原始文件大小（字节）",
    )

    @field_validator("title")
    @classmethod
    def title_must_be_meaningful(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped or len(stripped) < 2:
            raise ValueError("title 至少需要 2 个字符")
        return stripped

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "title": "Redis 缓存配置指南",
                "content": "# Redis 配置\n\n## 安装\n",
                "file_name": "redis-guide.md",
                "file_type": "md",
                "file_size": 3500,
            }
        }
    )


class DocumentUpdate(BaseModel):
    """更新 Document 请求体 — 所有字段可选。"""

    title: str | None = Field(default=None, min_length=2, max_length=200)
    content: str | None = Field(default=None, max_length=500_000)
    file_name: str | None = Field(default=None, max_length=255)
    file_type: str | None = Field(default=None)

    @field_validator("title")
    @classmethod
    def title_must_be_meaningful(cls, v: str | None) -> str | None:
        if v is None:
            return None
        stripped = v.strip()
        if not stripped or len(stripped) < 2:
            raise ValueError("title 至少需要 2 个字符")
        return stripped

    model_config = ConfigDict(
        json_schema_extra={"example": {"title": "更新后的标题"}}
    )


class DocumentStatusUpdate(BaseModel):
    """更新 Document 处理状态的请求体。"""

    status: DocStatus = Field(..., description="目标状态", examples=["indexed"])
    error_message: str | None = Field(
        default=None, max_length=1000,
        description="状态为 failed 时的错误信息",
    )

    model_config = ConfigDict(
        json_schema_extra={"example": {"status": "indexed"}}
    )


# =============================================================================
# 响应体
# =============================================================================

class DocumentResponse(BaseModel):
    """Document 详情/列表响应。"""

    id: str = Field(..., description="MongoDB ObjectId")
    collection_id: str = Field(..., description="所属 Collection ID")
    title: str = Field(..., description="文档标题")
    content: str | None = Field(default=None, description="文档正文（详情接口返回）")
    file_name: str | None = Field(default=None)
    file_type: str | None = Field(default=None)
    file_size: int | None = Field(default=None)
    status: DocStatus = Field(default=DocStatus.UPLOADED, description="处理状态")
    version: int = Field(default=1, ge=1, description="版本号")
    tags: list[Any] = Field(default_factory=list, description="关联标签列表")
    metadata: dict = Field(
        default_factory=dict,
        description="AI 元数据：summary / keywords / chunk_count / language / parser_version / embedding_model",
    )
    created_by: str = Field(..., description="作者 user_id")
    created_at: datetime = Field(...)
    updated_at: datetime = Field(...)

    @field_serializer("created_at", "updated_at")
    def serialize_datetime(self, v: datetime) -> str:
        return v.strftime("%Y-%m-%dT%H:%M:%SZ")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": "665a1b2c3d4e5f6a7b8c9d20",
                "collection_id": "665a1b2c3d4e5f6a7b8c9d10",
                "title": "Redis 缓存配置指南",
                "content": "# Redis 配置\n## 安装\n...",
                "file_name": "redis-guide.md",
                "file_type": "md",
                "file_size": 3500,
                "status": "indexed",
                "version": 1,
                "tags": [{"name": "Redis"}, {"name": "缓存"}],
                "created_by": "user_abc123",
                "created_at": "2026-06-01T10:00:00Z",
                "updated_at": "2026-07-05T14:30:00Z",
            }
        }
    )
