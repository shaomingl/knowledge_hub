"""
Knowledge Hub — Collection Service

业务逻辑层。所有数据库访问通过 Repository。
"""

import logging

from api.exceptions import (
    CollectionNotFoundError,
    InvalidObjectIdError,
    PermissionDeniedError,
    ServiceError,
    WorkspaceNotFoundError,
)
from repositories.collection_repository import CollectionRepository
from repositories.member_repository import MemberRepository
from repositories.workspace_repository import WorkspaceRepository
from repositories.vector_repository import VectorRepository
from schemas.workspace import MemberRole

logger = logging.getLogger(__name__)


class CollectionService:
    """Collection 业务逻辑层。"""

    def __init__(
        self,
        db,
        collection_repo: CollectionRepository | None = None,
        member_repo: MemberRepository | None = None,
        workspace_repo: WorkspaceRepository | None = None,
        vector_repo: VectorRepository | None = None,
    ):
        self._db = db
        self._repo = collection_repo or CollectionRepository(db)
        self._members = member_repo or MemberRepository(db)
        self._workspace_repo = workspace_repo or WorkspaceRepository(db)
        self._vector_repo = vector_repo

    # ═══════════════════════════════════════════════════════════════════
    # CRUD
    # ═══════════════════════════════════════════════════════════════════

    async def create_collection(
        self, name: str, workspace_id: str, user_id: str,
        description: str | None = None, icon: str | None = None,
        sort: int = 0,
    ) -> dict:
        await self._require_workspace(workspace_id)
        await self._require_role(workspace_id, user_id, [MemberRole.ADMIN, MemberRole.OWNER])

        if await self._repo.exists_by_name(name, workspace_id):
            raise ServiceError(1003, f"集合 '{name}' 已存在", 409)

        logger.info(f"创建 Collection: name='{name}' workspace={workspace_id} by={user_id}")

        coll = await self._repo.create({
            "workspace_id": workspace_id,
            "name": name,
            "description": description,
            "icon": icon,
            "sort": sort,
        })
        coll["document_count"] = 0
        return coll

    async def update_collection(
        self, collection_id: str, user_id: str, data: dict,
    ) -> dict:
        coll = await self._require_collection(collection_id)
        await self._require_role(coll["workspace_id"], user_id, [MemberRole.ADMIN, MemberRole.OWNER])

        new_name = data.get("name")
        if new_name and new_name != coll.get("name"):
            if await self._repo.exists_by_name(new_name, coll["workspace_id"]):
                raise ServiceError(1003, f"集合 '{new_name}' 已存在", 409)

        logger.info(f"更新 Collection: id={collection_id} fields={list(data.keys())} by={user_id}")

        updated = await self._repo.update(collection_id, data)
        if not updated:
            raise CollectionNotFoundError(collection_id)

        updated["document_count"] = await self._count_documents(collection_id)
        return updated

    async def delete_collection(
        self, collection_id: str, user_id: str, force: bool = False,
    ) -> bool:
        coll = await self._require_collection(collection_id)
        await self._require_role(coll["workspace_id"], user_id, [MemberRole.ADMIN, MemberRole.OWNER])

        if not force:
            doc_count = await self._count_documents(collection_id)
            if doc_count > 0:
                raise ServiceError(
                    1004,
                    f"集合仍有 {doc_count} 篇文档，使用 ?force=true 强制删除",
                    422,
                )

        logger.info(f"删除 Collection: id={collection_id} by={user_id} force={force}")
        if self._vector_repo is not None:
            cursor = self._db["documents"].find(
                {"collection_id": collection_id}, {"_id": 1}
            )
            document_ids = [str(doc["_id"]) async for doc in cursor]
            if document_ids:
                await self._db["chunks"].delete_many(
                    {"document_id": {"$in": document_ids}}
                )
                for document_id in document_ids:
                    await self._vector_repo.delete_by_document(
                        coll["workspace_id"], document_id
                    )
        # 级联删除关联文档（M4 修复）
        deleted_docs = await self._db["documents"].delete_many({"collection_id": collection_id})
        logger.info(f"级联删除 {deleted_docs.deleted_count} 篇关联文档")
        return await self._repo.delete(collection_id)

    async def get_collection(
        self, collection_id: str, user_id: str,
    ) -> dict:
        coll = await self._require_collection(collection_id)
        await self._require_member(coll["workspace_id"], user_id)

        coll["document_count"] = await self._count_documents(collection_id)
        return coll

    async def list_collections(
        self, workspace_id: str, user_id: str,
        page: int = 1, page_size: int = 20,
        keyword: str | None = None,
    ) -> tuple[list[dict], int]:
        await self._require_workspace(workspace_id)
        await self._require_member(workspace_id, user_id)

        items, total = await self._repo.find_by_workspace(
            workspace_id, page=page, page_size=page_size, keyword=keyword,
            with_document_count=True,
        )
        logger.info(f"查询 Collection 列表: workspace={workspace_id} total={total}")
        return items, total

    async def move_collection(
        self, collection_id: str, target_workspace_id: str, user_id: str,
    ) -> dict:
        """将集合移动到另一个 Workspace。需要两个空间的 Owner 权限。"""
        coll = await self._require_collection(collection_id)
        source_ws_id = coll["workspace_id"]

        # 幂等：移回同一空间直接返回
        if target_workspace_id == source_ws_id:
            return coll

        # 先验证目标空间存在（避免 403 误导）
        await self._require_workspace(target_workspace_id)

        if await self._get_role(source_ws_id, user_id) != MemberRole.OWNER:
            raise PermissionDeniedError(user_id, "Owner（来源空间）")
        if await self._get_role(target_workspace_id, user_id) != MemberRole.OWNER:
            raise PermissionDeniedError(user_id, "Owner（目标空间）")

        if await self._repo.exists_by_name(coll["name"], target_workspace_id):
            raise ServiceError(1003, f"目标空间已存在同名集合 '{coll['name']}'", 409)

        logger.info(f"移动 Collection: id={collection_id} {source_ws_id}→{target_workspace_id} by={user_id}")

        updated = await self._repo.update(collection_id, {
            "workspace_id": target_workspace_id,
        })
        if updated:
            updated["document_count"] = await self._count_documents(collection_id)
        return updated or coll

    # ═══════════════════════════════════════════════════════════════════
    # Internal
    # ═══════════════════════════════════════════════════════════════════

    async def _count_documents(self, collection_id: str) -> int:
        return await self._db["documents"].count_documents(
            {"collection_id": collection_id}
        )

    async def _get_role(self, workspace_id: str, user_id: str):
        role_str = await self._members.find_role(workspace_id, user_id)
        if role_str:
            try:
                return MemberRole(role_str)
            except ValueError:
                return None
        return None

    async def _require_member(self, workspace_id: str, user_id: str) -> MemberRole:
        role = await self._get_role(workspace_id, user_id)
        if role is None:
            raise PermissionDeniedError(user_id, "member")
        return role

    async def _require_role(
        self, workspace_id: str, user_id: str, allowed: list[MemberRole],
    ) -> MemberRole:
        role = await self._require_member(workspace_id, user_id)
        if role not in allowed:
            raise PermissionDeniedError(user_id, " / ".join(r.value for r in allowed))
        return role

    async def _require_collection(self, collection_id: str) -> dict:
        try:
            coll = await self._repo.find_by_id(collection_id)
        except ValueError as e:
            raise InvalidObjectIdError(str(e))
        if coll is None:
            raise CollectionNotFoundError(collection_id)
        return coll

    async def _require_workspace(self, workspace_id: str) -> dict:
        try:
            ws = await self._workspace_repo.find_by_id(workspace_id)
        except ValueError as e:
            raise InvalidObjectIdError(str(e))
        if ws is None:
            raise WorkspaceNotFoundError(workspace_id)
        return ws
