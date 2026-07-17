"""
Knowledge Hub — 全局异常处理

所有 Service 层抛出的 ServiceError 及其子类在此统一处理，
Router 层无需手动 try/except。
"""

from fastapi import Request
from fastapi.responses import JSONResponse


class ServiceError(Exception):
    """Service 层统一异常基类。"""

    def __init__(self, code: int, message: str, http_status: int = 400):
        self.code = code
        self.message = message
        self.http_status = http_status
        super().__init__(message)


class WorkspaceNotFoundError(ServiceError):
    """Workspace 不存在。"""

    def __init__(self, workspace_id: str):
        super().__init__(
            code=1002,
            message=f"Workspace 不存在: {workspace_id}",
            http_status=404,
        )


class WorkspaceNameConflictError(ServiceError):
    """Workspace 名称冲突。"""

    def __init__(self, name: str, owner_id: str):
        super().__init__(
            code=1003,
            message=f"已存在同名空间 '{name}'（owner={owner_id}）",
            http_status=409,
        )


class PermissionDeniedError(ServiceError):
    """权限不足。"""

    def __init__(self, user_id: str, required_role: str):
        super().__init__(
            code=2002,
            message=f"用户 {user_id} 无 {required_role} 权限",
            http_status=403,
        )


class WorkspaceNotEmptyError(ServiceError):
    """空间非空，无法删除。"""

    def __init__(self, workspace_id: str, document_count: int):
        super().__init__(
            code=1004,
            message=f"空间 {workspace_id} 仍有 {document_count} 篇文档，请先清空后再删除",
            http_status=422,
        )


class InvalidObjectIdError(ServiceError):
    """ObjectId 格式错误。"""

    def __init__(self, value: str):
        super().__init__(
            code=1001,
            message=f"无效的 ID 格式: {value}",
            http_status=400,
        )


class CollectionNotFoundError(ServiceError):
    """Collection 不存在。"""

    def __init__(self, collection_id: str):
        super().__init__(
            code=1002,
            message=f"Collection 不存在: {collection_id}",
            http_status=404,
        )


# =============================================================================
# 全局异常处理器 — 注册到 FastAPI app
# =============================================================================

async def service_error_handler(request: Request, exc: ServiceError) -> JSONResponse:
    """统一将 ServiceError 转为 JSON 响应。"""
    return JSONResponse(
        status_code=exc.http_status,
        content={"code": exc.code, "message": exc.message, "data": None},
    )


def register_exception_handlers(app):
    """注册所有全局异常处理器到 FastAPI app。"""
    app.add_exception_handler(ServiceError, service_error_handler)
