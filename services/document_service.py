"""
Knowledge Hub — Document Service

业务逻辑层。所有数据库访问通过 Repository。
"""

import logging

from api.exceptions import (
    CollectionNotFoundError,
    InvalidObjectIdError,
    PermissionDeniedError,
    ServiceError,
)
from repositories.collection_repository import CollectionRepository
from repositories.document_repository import DocumentRepository
from repositories.member_repository import MemberRepository
from repositories.vector_repository import VectorRepository
from schemas.document import DocStatus
from schemas.workspace import MemberRole
from services._permissions import PermissionChecker

logger = logging.getLogger(__name__)

# 合法的状态流转映射（Matrix）
VALID_STATUS_TRANSITIONS: dict[str, set[str]] = {
    DocStatus.UPLOADED.value: {DocStatus.PARSING.value, DocStatus.FAILED.value},
    DocStatus.PARSING.value:  {DocStatus.INDEXED.value, DocStatus.FAILED.value},
    DocStatus.INDEXED.value:  set(),                                   # 终端状态
    DocStatus.FAILED.value:   {DocStatus.UPLOADED.value},              # 重试
}


class DocumentService:
    """Document 业务逻辑层。"""

    _WRITE_ROLES = [MemberRole.EDITOR, MemberRole.ADMIN, MemberRole.OWNER]

    def __init__(
        self,
        db,
        doc_repo: DocumentRepository | None = None,
        collection_repo: CollectionRepository | None = None,
        member_repo: MemberRepository | None = None,
        vector_repo: VectorRepository | None = None,
    ):
        self._db = db
        self._repo = doc_repo or DocumentRepository(db)
        self._collections = collection_repo or CollectionRepository(db)
        self._members = PermissionChecker(member_repo or MemberRepository(db))
        self._vector_repo = vector_repo

    # ═══════════════════════════════════════════════════════════════════
    # CRUD
    # ═══════════════════════════════════════════════════════════════════

    async def create_document(
        self, collection_id: str, user_id: str,
        title: str, content: str,
        file_name: str | None = None, file_type: str | None = None,
        file_size: int | None = None,
    ) -> dict:
        coll = await self._require_collection(collection_id)
        await self._members.require_role(coll["workspace_id"], user_id, self._WRITE_ROLES)

        if await self._repo.exists_by_title(title, collection_id):
            raise ServiceError(1003, f"文档 '{title}' 已存在", 409)

        logger.info(f"创建 Document: title='{title}' collection={collection_id} by={user_id}")

        doc = await self._repo.create({
            "collection_id": collection_id,
            "title": title,
            "content": content,
            "file_name": file_name,
            "file_type": file_type,
            "file_size": file_size or len(content.encode("utf-8")),
            "status": DocStatus.UPLOADED.value,
            "created_by": user_id,
            "tags": [],
            "metadata": {},
        })
        return doc

    async def update_document(
        self, document_id: str, user_id: str, data: dict,
    ) -> dict:
        doc = await self._require_document(document_id)
        coll = await self._require_collection(doc["collection_id"])
        await self._members.require_role(coll["workspace_id"], user_id, self._WRITE_ROLES)

        # 仅作者/Admin/Owner 可编辑他人文档
        role = await self._members.get_role(coll["workspace_id"], user_id)
        if doc.get("created_by") != user_id and role not in (MemberRole.ADMIN, MemberRole.OWNER):
            raise PermissionDeniedError(user_id, "作者 / Admin / Owner")

        new_title = data.get("title")
        if new_title and new_title != doc.get("title"):
            if await self._repo.exists_by_title(new_title, doc["collection_id"]):
                raise ServiceError(1003, f"文档 '{new_title}' 已存在", 409)

        # 内容变更 → 需要重新解析（C2 修复）
        if "content" in data:
            data["status"] = DocStatus.UPLOADED.value

        data["version"] = doc.get("version", 0) + 1

        logger.info(f"更新 Document: id={document_id} fields={list(data.keys())} by={user_id}")

        content_changed = "content" in data
        updated = await self._repo.update(document_id, data)
        if not updated:
            raise ServiceError(1002, f"Document 不存在: {document_id}", 404)

        if content_changed:
            await self._db["chunks"].delete_many({"document_id": document_id})
            if self._vector_repo is not None:
                await self._vector_repo.delete_by_document(
                    coll["workspace_id"], document_id
                )
        return updated

    async def delete_document(self, document_id: str, user_id: str) -> bool:
        doc = await self._require_document(document_id)
        coll = await self._require_collection(doc["collection_id"])
        await self._members.require_role(coll["workspace_id"], user_id, self._WRITE_ROLES)

        role = await self._members.get_role(coll["workspace_id"], user_id)
        if doc.get("created_by") != user_id and role not in (MemberRole.ADMIN, MemberRole.OWNER):
            raise PermissionDeniedError(user_id, "作者 / Admin / Owner")

        logger.info(f"删除 Document: id={document_id} by={user_id}")
        deleted = await self._repo.delete(document_id)
        if deleted and self._vector_repo is not None:
            await self._db["chunks"].delete_many({"document_id": document_id})
            await self._vector_repo.delete_by_document(coll["workspace_id"], document_id)
        return deleted

    async def get_document(self, document_id: str, user_id: str) -> dict:
        doc = await self._require_document(document_id)
        coll = await self._require_collection(doc["collection_id"])
        await self._members.require_member(coll["workspace_id"], user_id)
        return doc

    async def list_documents(
        self, collection_id: str, user_id: str,
        page: int = 1, page_size: int = 20,
        keyword: str | None = None, status: str | None = None,
        author: str | None = None,
    ) -> tuple[list[dict], int]:
        coll = await self._require_collection(collection_id)
        await self._members.require_member(coll["workspace_id"], user_id)

        items, total = await self._repo.find_by_collection(
            collection_id, page=page, page_size=page_size,
            keyword=keyword, status=status, author=author,
        )
        # 列表不返回正文，减少 payload
        for item in items:
            item.pop("content", None)

        logger.info(f"查询 Document 列表: collection={collection_id} total={total}")
        return items, total

    async def update_status(
        self, document_id: str, status: str,
        error_message: str | None = None,
    ) -> dict:
        """更新文档处理状态（带流转校验）。"""
        doc = await self._require_document(document_id)
        current_status = doc.get("status", "")
        target_status = status

        # 验证目标状态合法
        valid_targets = VALID_STATUS_TRANSITIONS.get(current_status, set())
        if target_status not in valid_targets:
            allowed = ", ".join(sorted(valid_targets)) if valid_targets else "(终端状态)"
            raise ServiceError(
                1004,
                f"状态不可从 '{current_status}' 流转到 '{target_status}'，允许: {allowed}",
                422,
            )

        logger.info(
            f"更新 Document 状态: id={document_id} {current_status}→{target_status}"
            + (f" error={error_message}" if error_message else "")
        )

        updated = await self._repo.update_status(document_id, target_status, error_message)
        if not updated:
            raise ServiceError(1002, f"Document 不存在: {document_id}", 404)
        return updated

    async def update_metadata(self, document_id: str, metadata: dict) -> dict:
        """更新文档的 AI 元数据（供 Pipeline 调用，不暴露 _repo）。"""
        updated = await self._repo.update(document_id, {"metadata": metadata})
        if not updated:
            raise ServiceError(1002, f"Document 不存在: {document_id}", 404)
        return updated

    async def get_document_raw(self, document_id: str) -> dict:
        """获取文档原始数据（内部调用，无权限校验 — 供 ProcessingService/Pipeline 使用）。"""
        doc = await self._repo.find_by_id(document_id)
        if doc is None:
            raise ServiceError(1002, f"Document 不存在: {document_id}", 404)
        return doc

    # ═══════════════════════════════════════════════════════════════════
    # Internal
    # ═══════════════════════════════════════════════════════════════════

    async def _require_collection(self, collection_id: str) -> dict:
        try:
            coll = await self._collections.find_by_id(collection_id)
        except ValueError as e:
            raise InvalidObjectIdError(str(e))
        if coll is None:
            raise CollectionNotFoundError(collection_id)
        return coll

    async def _require_document(self, document_id: str) -> dict:
        try:
            doc = await self._repo.find_by_id(document_id)
        except ValueError as e:
            raise InvalidObjectIdError(str(e))
        if doc is None:
            raise ServiceError(1002, f"Document 不存在: {document_id}", 404)
        return doc
