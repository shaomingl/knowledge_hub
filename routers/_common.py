"""
Knowledge Hub — 公共 Router 工具

所有 Router 共享的 DI、辅助函数、分页工具。
避免各 Router 文件重复 ok() / paginated_ok() / get_db() / get_current_user()。
"""

from motor.motor_asyncio import AsyncIOMotorDatabase

from schemas.workspace import PaginationMeta


# =============================================================================
# 依赖注入（占位 — 由 lifespan 注入真实实例）
# =============================================================================

def get_db():
    """获取 MongoDB 数据库实例。由 FastAPI lifespan 注入 app.state.db。"""
    raise NotImplementedError("get_db 需由 lifespan 注入 app.state.db")


async def get_current_user() -> str:
    """提取当前请求用户 ID。Sprint 2 占位，后续集成 JWT。"""
    return "default_user"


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
