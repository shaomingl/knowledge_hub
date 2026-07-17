"""
Knowledge Hub — Processing Pydantic V2 Schemas
"""

from datetime import datetime
from pydantic import BaseModel, Field, field_serializer


class ProcessRequest(BaseModel):
    """触发文档处理请求体 — file_type 可选，默认从 Document 中读取。"""

    file_type: str | None = Field(
        default=None,
        description="文件类型覆盖（md/txt/docx/pdf），不传则使用 Document 中的 file_type",
        examples=["md"],
    )

    model_config = {"json_schema_extra": {"example": {"file_type": "md"}}}


class ProcessResponse(BaseModel):
    """处理流水线执行结果。"""

    document_id: str
    status: str
    chunk_count: int = 0
    char_count: int = 0
    language: str = ""
    error_message: str = ""
    metadata: dict = Field(default_factory=dict)


class ChunkResponse(BaseModel):
    """Chunk 响应。"""

    chunk_id: str
    document_id: str
    content: str
    index: int
    char_count: int = 0
    created_at: datetime | None = None

    @field_serializer("created_at")
    def serialize_datetime(self, v: datetime | None) -> str | None:
        if v is None:
            return None
        return v.strftime("%Y-%m-%dT%H:%M:%SZ")

    model_config = {
        "json_schema_extra": {
            "example": {
                "chunk_id": "doc1_chunk_0",
                "document_id": "665a1b2c3d4e5f6a7b8c9d20",
                "content": "# Redis 配置\n\n## 安装\n...",
                "index": 0,
                "char_count": 480,
                "created_at": "2026-07-07T10:00:00Z",
            }
        }
    }
