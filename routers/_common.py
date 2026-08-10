"""
Knowledge Hub — 公共 Router 工具

所有 Router 共享的 DI、辅助函数、分页工具。
避免各 Router 文件重复 ok() / paginated_ok() / get_db() / get_current_user()。
"""

import asyncio
import logging
import os
import secrets
import time

from fastapi import Header, HTTPException, Request
from motor.motor_asyncio import AsyncIOMotorDatabase

from schemas.workspace import PaginationMeta

_vector_repository = None
logger = logging.getLogger(__name__)


# =============================================================================
# 依赖注入（占位 — 由 lifespan 注入真实实例）
# =============================================================================

async def refresh_mongo_readiness(request_or_app, force: bool = False) -> bool:
    """Ping MongoDB and initialize indexes after an outage recovery."""
    app = getattr(request_or_app, "app", request_or_app)
    db = getattr(app.state, "db", None)
    if db is None:
        app.state.mongo_ready = False
        return False

    now = time.monotonic()
    last_check = getattr(app.state, "mongo_last_check", 0.0)
    if not force and now - last_check < 5.0:
        return bool(getattr(app.state, "mongo_ready", False))

    lock = getattr(app.state, "mongo_readiness_lock", None)
    if lock is None:
        lock = asyncio.Lock()
        app.state.mongo_readiness_lock = lock

    async with lock:
        now = time.monotonic()
        last_check = getattr(app.state, "mongo_last_check", 0.0)
        if not force and now - last_check < 5.0:
            return bool(getattr(app.state, "mongo_ready", False))
        app.state.mongo_last_check = now
        try:
            await db.command("ping")
            app.state.mongo_ready = True
            if not getattr(app.state, "mongo_indexes_ready", False):
                from repositories.chunk_repository import ChunkRepository
                from repositories.collection_repository import CollectionRepository
                from repositories.document_repository import DocumentRepository
                from repositories.member_repository import MemberRepository
                from repositories.workspace_repository import WorkspaceRepository

                for repository in (
                    WorkspaceRepository,
                    MemberRepository,
                    CollectionRepository,
                    DocumentRepository,
                    ChunkRepository,
                ):
                    await repository.create_indexes(db)
                app.state.mongo_indexes_ready = True
                logger.info("MongoDB indexes initialized")
            return True
        except Exception as ex:
            app.state.mongo_ready = False
            logger.warning("MongoDB readiness check failed: %s", ex)
            return False


async def get_db(request: Request) -> AsyncIOMotorDatabase:
    """获取 MongoDB，并在服务恢复后自动重新启用业务接口。"""
    db = getattr(request.app.state, "db", None)
    if db is None or not await refresh_mongo_readiness(request):
        raise HTTPException(status_code=503, detail="MongoDB service unavailable")
    return db


async def get_current_user(
    user_id: str = Header(default="default_user", alias="X-User-ID"),
) -> str:
    """读取开发环境用户标识；生产环境应替换为 JWT 身份解析。"""
    return user_id.strip() or "default_user"


async def require_api_access(
    api_key: str | None = Header(default=None, alias="X-API-Key"),
    user_id: str | None = Header(default=None, alias="X-User-ID"),
) -> str:
    """Protect legacy/root APIs with an API key outside development."""
    expected = os.getenv("API_ACCESS_KEY", "").strip()
    if expected:
        if not api_key or not secrets.compare_digest(api_key, expected):
            raise HTTPException(status_code=401, detail="Invalid API access key")
        return (user_id or "api_client").strip() or "api_client"

    if os.getenv("APP_ENV", "development").lower() in {"development", "test"}:
        if user_id and user_id.strip():
            return user_id.strip()
        raise HTTPException(status_code=401, detail="X-User-ID header required")

    raise HTTPException(status_code=503, detail="API_ACCESS_KEY is not configured")


def get_vector_repository():
    """Return the shared workspace vector repository."""
    global _vector_repository
    if _vector_repository is None:
        from repositories.vector_repository import VectorRepository
        _vector_repository = VectorRepository()
    return _vector_repository


# =============================================================================
# 统一响应
# =============================================================================

def ok(data: object = None, message: str = "success") -> dict:
    return {"code": 0, "message": message, "data": data}


def paginated_ok(items: list, page: int, page_size: int, total: int) -> dict:
    total_pages = (total + page_size - 1) // page_size if total > 0 else 0
    return {
        "code": 0, "message": "success",
        "data": {
            "items": items,
            "pagination": PaginationMeta(
                page=page, page_size=page_size, total=total, total_pages=total_pages,
            ).model_dump(),
        },
    }
