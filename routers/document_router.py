"""
Knowledge Hub — Document Router

RESTful API 路由。业务异常由全局 handler 统一处理。
"""

from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase

from api.exceptions import ServiceError
from repositories.collection_repository import CollectionRepository
from repositories.document_repository import DocumentRepository
from repositories.member_repository import MemberRepository
from routers._common import get_db, get_current_user, get_vector_repository, ok, paginated_ok
from schemas.document import (
    DocumentCreate,
    DocumentStatusUpdate,
    DocumentUpdate,
)
from services.document_service import DocumentService

router = APIRouter(prefix="/api/v1", tags=["Documents"])


# =============================================================================
# DI
# =============================================================================

def get_document_service(db: AsyncIOMotorDatabase = Depends(get_db)) -> DocumentService:
    return DocumentService(
        db,
        doc_repo=DocumentRepository(db),
        collection_repo=CollectionRepository(db),
        member_repo=MemberRepository(db),
        vector_repo=get_vector_repository(),
    )


# =============================================================================
# Routes
# =============================================================================

@router.get("/collections/{collection_id}/documents", summary="获取文档列表",
            description="按 Collection 分页查询所有 Document。支持 keyword/status/author 筛选。权限：空间成员。")
async def list_documents(
    collection_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    keyword: str | None = Query(default=None, max_length=100),
    status: str | None = Query(default=None),
    author: str | None = Query(default=None),
    user_id: str = Depends(get_current_user),
    svc: DocumentService = Depends(get_document_service),
):
    items, total = await svc.list_documents(
        collection_id=collection_id, user_id=user_id,
        page=page, page_size=page_size,
        keyword=keyword, status=status, author=author,
    )
    return paginated_ok(items, page=page, page_size=page_size, total=total)


@router.post("/collections/{collection_id}/documents", status_code=201, summary="创建文档",
             description="在指定 Collection 下创建文档。标题同一集合下唯一。权限：Editor/Admin/Owner。")
async def create_document(
    collection_id: str,
    body: DocumentCreate,
    user_id: str = Depends(get_current_user),
    svc: DocumentService = Depends(get_document_service),
):
    doc = await svc.create_document(
        collection_id=collection_id, user_id=user_id,
        title=body.title, content=body.content,
        file_name=body.file_name, file_type=body.file_type,
        file_size=body.file_size,
    )
    return ok(doc, "Document 创建成功")


@router.get("/documents/{document_id}", summary="获取文档详情",
            description="获取单个 Document 完整信息（含正文）。权限：空间成员。")
async def get_document(
    document_id: str,
    user_id: str = Depends(get_current_user),
    svc: DocumentService = Depends(get_document_service),
):
    doc = await svc.get_document(document_id, user_id=user_id)
    return ok(doc)


@router.put("/documents/{document_id}", summary="更新文档",
            description="部分更新 Document（PATCH 语义）。版本号自动 +1。权限：作者/Admin/Owner。")
async def update_document(
    document_id: str,
    body: DocumentUpdate,
    user_id: str = Depends(get_current_user),
    svc: DocumentService = Depends(get_document_service),
):
    update_data = body.model_dump(exclude_none=True)
    if not update_data:
        raise ServiceError(1001, "没有需要更新的字段", 400)
    doc = await svc.update_document(document_id, user_id, update_data)
    return ok(doc, "Document 已更新")


@router.delete("/documents/{document_id}", summary="删除文档",
              description="删除 Document。权限：作者/Admin/Owner。")
async def delete_document(
    document_id: str,
    user_id: str = Depends(get_current_user),
    svc: DocumentService = Depends(get_document_service),
):
    await svc.delete_document(document_id, user_id)
    return ok(None, "Document 已删除")


@router.patch("/documents/{document_id}/status", summary="更新文档处理状态",
              description="更新文档处理状态：uploaded → parsing → indexed / failed。供 Parser 模块调用。")
async def update_document_status(
    document_id: str,
    body: DocumentStatusUpdate,
    svc: DocumentService = Depends(get_document_service),
):
    doc = await svc.update_status(
        document_id, body.status.value,
        error_message=body.error_message,
    )
    return ok(doc, "状态已更新")
