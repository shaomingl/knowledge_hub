"""
Knowledge Hub — Workspace Service

业务逻辑层。所有数据库访问通过 Repository，绝不直接操作 MongoDB。
"""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from motor.motor_asyncio import AsyncIOMotorDatabase
from bson import ObjectId

from api.exceptions import (
    InvalidObjectIdError,
    PermissionDeniedError,
    ServiceError,
    WorkspaceNameConflictError,
    WorkspaceNotEmptyError,
    WorkspaceNotFoundError,
)
from repositories.member_repository import MemberRepository
from repositories.workspace_repository import WorkspaceRepository
from repositories.vector_repository import VectorRepository
from schemas.workspace import MemberRole, Visibility

logger = logging.getLogger(__name__)


class MemberRecord:
    __slots__ = ("workspace_id", "user_id", "role", "joined_at")

    def __init__(self, workspace_id: str, user_id: str, role: MemberRole,
                 joined_at: Optional[datetime] = None):
        self.workspace_id = workspace_id
        self.user_id = user_id
        self.role = role
        self.joined_at = joined_at or datetime.now(timezone.utc)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "workspace_id": self.workspace_id,
            "user_id": self.user_id,
            "role": self.role.value,
            "joined_at": self.joined_at,
        }

    @staticmethod
    def from_dict(data: Dict[str, Any]) -> "MemberRecord":
        return MemberRecord(
            workspace_id=data.get("workspace_id", ""),
            user_id=data.get("user_id", ""),
            role=MemberRole(data.get("role", "viewer")),
            joined_at=data.get("joined_at"),
        )


class WorkspaceService:
    _ROLE_LEVEL: Dict[MemberRole, int] = {
        MemberRole.VIEWER: 0, MemberRole.EDITOR: 1,
        MemberRole.ADMIN: 2, MemberRole.OWNER: 3,
    }

    DEFAULT_COLLECTION_NAME = "General"
    DEFAULT_COLLECTION_ICON = "📁"

    def __init__(self, db: AsyncIOMotorDatabase,
                 workspace_repo: Optional[WorkspaceRepository] = None,
                 member_repo: Optional[MemberRepository] = None,
                 vector_repo: Optional[VectorRepository] = None):
        self._db = db
        self._workspace_repo = workspace_repo or WorkspaceRepository(db)
        self._members = member_repo or MemberRepository(db)
        self._collections = db["collections"]
        self._vector_repo = vector_repo

    # ═══════════════════════════════════════════════════════════════════
    # Workspace CRUD
    # ═══════════════════════════════════════════════════════════════════

    async def create_workspace(self, name: str, owner_id: str,
                               description: Optional[str] = None,
                               visibility: Visibility = Visibility.PRIVATE,
                               ) -> Dict[str, Any]:
        exists = await self._workspace_repo.exists_by_name(name, owner_id)
        if exists:
            raise WorkspaceNameConflictError(name, owner_id)

        logger.info(f"创建 Workspace: name='{name}' owner={owner_id}")

        workspace = await self._workspace_repo.create({
            "name": name, "description": description,
            "owner_id": owner_id, "visibility": visibility.value,
        })
        wid = workspace["id"]

        try:
            await self._create_default_collection(wid)
            await self._members.insert(
                MemberRecord(wid, owner_id, MemberRole.OWNER).to_dict()
            )
        except Exception:
            logger.exception("Workspace initialization failed; rolling back: id=%s", wid)
            await self._rollback_workspace_creation(wid)
            raise

        workspace["member_count"] = 1
        workspace["document_count"] = 0
        workspace["collection_count"] = 1
        workspace["collections"] = await self._get_collections_brief(wid)

        logger.info(f"Workspace 创建成功: id={wid}")
        return workspace

    async def update_workspace(self, workspace_id: str, user_id: str,
                               data: Dict[str, Any]) -> Dict[str, Any]:
        workspace = await self._require_workspace(workspace_id)
        await self._require_role(workspace_id, user_id, [MemberRole.ADMIN, MemberRole.OWNER])

        new_name = data.get("name")
        if new_name and new_name != workspace.get("name"):
            if await self._workspace_repo.exists_by_name(new_name, workspace["owner_id"]):
                raise WorkspaceNameConflictError(new_name, workspace["owner_id"])

        logger.info(f"更新 Workspace: id={workspace_id} fields={list(data.keys())} by={user_id}")

        updated = await self._workspace_repo.update(workspace_id, data)
        if not updated:
            raise WorkspaceNotFoundError(workspace_id)

        updated["member_count"] = await self._members.count(workspace_id)
        updated["document_count"] = await self._count_documents(workspace_id)
        updated["collection_count"] = await self._count_collections(workspace_id)
        updated["collections"] = await self._get_collections_brief(workspace_id)
        return updated

    async def delete_workspace(self, workspace_id: str, user_id: str,
                               force: bool = False) -> bool:
        workspace = await self._require_workspace(workspace_id)

        role = await self._get_role(workspace_id, user_id)
        if role != MemberRole.OWNER:
            raise PermissionDeniedError(user_id, "Owner")

        if not force:
            doc_count = await self._count_documents(workspace_id)
            if doc_count > 0:
                raise WorkspaceNotEmptyError(workspace_id, doc_count)

        logger.info(f"删除 Workspace: id={workspace_id} by={user_id} force={force}")

        if self._vector_repo is not None:
            collection_ids = [
                str(doc["_id"])
                async for doc in self._collections.find(
                    {"workspace_id": workspace_id}, {"_id": 1}
                )
            ]
            if collection_ids:
                document_ids = [
                    str(doc["_id"])
                    async for doc in self._db["documents"].find(
                        {"collection_id": {"$in": collection_ids}}, {"_id": 1}
                    )
                ]
                if document_ids:
                    await self._db["chunks"].delete_many(
                        {"document_id": {"$in": document_ids}}
                    )
                await self._db["documents"].delete_many(
                    {"collection_id": {"$in": collection_ids}}
                )
            await self._vector_repo.delete_workspace(workspace_id)

        await self._members.delete_all_in_workspace(workspace_id)
        await self._collections.delete_many({"workspace_id": workspace_id})

        deleted = await self._workspace_repo.delete(workspace_id)
        if deleted:
            logger.info(f"Workspace 已删除: id={workspace_id}")
        return deleted

    async def get_workspace(self, workspace_id: str,
                            user_id: Optional[str] = None) -> Dict[str, Any]:
        workspace = await self._require_workspace(workspace_id)

        if workspace.get("visibility") == "private":
            if not user_id or not await self._is_member(workspace_id, user_id):
                raise PermissionDeniedError(user_id or "anonymous", "member（空间不可访问）")

        workspace["member_count"] = await self._members.count(workspace_id)
        workspace["document_count"] = await self._count_documents(workspace_id)
        workspace["collection_count"] = await self._count_collections(workspace_id)
        workspace["collections"] = await self._get_collections_brief(workspace_id)
        return workspace

    async def list_workspaces(self, user_id: str, page: int = 1, page_size: int = 20,
                              keyword: Optional[str] = None,
                              role: Optional[str] = None,
                              ) -> Tuple[List[Dict[str, Any]], int]:
        workspace_ids = await self._members.get_workspace_ids_by_user(user_id, role)
        if not workspace_ids:
            return [], 0

        oids = []
        for wid in workspace_ids:
            try:
                oids.append(ObjectId(wid))
            except Exception:
                continue

        query: Dict[str, Any] = {"_id": {"$in": oids}}
        if keyword:
            query["name"] = {"$regex": keyword, "$options": "i"}

        page = max(page, 1)
        page_size = max(min(page_size, 100), 1)
        skip = (page - 1) * page_size

        total = await self._db["workspaces"].count_documents(query)
        cursor = (self._db["workspaces"].find(query)
                  .sort("created_at", -1).skip(skip).limit(page_size))
        items = [WorkspaceRepository._to_output(doc) async for doc in cursor]

        for item in items:
            wid = item["id"]
            item["member_count"] = await self._members.count(wid)
            item["document_count"] = await self._count_documents(wid)
            item["collection_count"] = 0
            item["collections"] = []

        logger.info(f"查询 Workspace 列表: user={user_id} total={total} page={page}")
        return items, total

    # ═══════════════════════════════════════════════════════════════════
    # Member Management
    # ═══════════════════════════════════════════════════════════════════

    async def invite_member(self, workspace_id: str, inviter_user_id: str,
                            target_user_id: str, role: MemberRole) -> Dict[str, Any]:
        await self._require_workspace(workspace_id)
        await self._require_role(workspace_id, inviter_user_id,
                                 [MemberRole.ADMIN, MemberRole.OWNER])

        if inviter_user_id == target_user_id:
            raise ServiceError(1004, "不能邀请自己", 422)
        if role == MemberRole.OWNER:
            raise ServiceError(1004, "不能通过邀请设置 Owner 角色", 422)

        existing = await self._get_role(workspace_id, target_user_id)
        if existing:
            raise ServiceError(1003, f"用户 {target_user_id} 已是空间成员（{existing.value}）", 409)

        logger.info(f"邀请成员: workspace={workspace_id} target={target_user_id} role={role.value} by={inviter_user_id}")

        record = MemberRecord(workspace_id, target_user_id, role)
        await self._members.insert(record.to_dict())
        return record.to_dict()

    async def update_member_role(self, workspace_id: str, operator_user_id: str,
                                 target_user_id: str, new_role: MemberRole,
                                 ) -> Dict[str, Any]:
        await self._require_workspace(workspace_id)
        await self._require_role(workspace_id, operator_user_id,
                                 [MemberRole.ADMIN, MemberRole.OWNER])

        current_role = await self._require_member(workspace_id, target_user_id)

        if current_role == MemberRole.OWNER:
            raise ServiceError(1004, "不能修改 Owner 成员的角色", 422)
        if new_role == MemberRole.OWNER:
            raise ServiceError(1004, "不能将成员设置为 Owner 角色", 422)
        if operator_user_id == target_user_id:
            if self._ROLE_LEVEL.get(new_role, 0) < self._ROLE_LEVEL.get(current_role, 0):
                raise ServiceError(1004, "不能自我降级", 422)

        logger.info(f"修改成员角色: workspace={workspace_id} target={target_user_id} "
                    f"{current_role.value}→{new_role.value} by={operator_user_id}")

        result = await self._members.update_role(workspace_id, target_user_id, new_role.value)
        return MemberRecord.from_dict(result).to_dict() if result else {}

    async def remove_member(self, workspace_id: str, operator_user_id: str,
                            target_user_id: str) -> bool:
        await self._require_workspace(workspace_id)
        await self._require_role(workspace_id, operator_user_id,
                                 [MemberRole.ADMIN, MemberRole.OWNER])

        target_role = await self._require_member(workspace_id, target_user_id)

        if target_role == MemberRole.OWNER:
            raise ServiceError(1004, "不能移除 Owner 成员", 422)
        if operator_user_id == target_user_id:
            raise ServiceError(1004, "不能移除自己，请让其他 Admin 操作", 422)

        logger.info(f"移除成员: workspace={workspace_id} target={target_user_id} "
                    f"role={target_role.value} by={operator_user_id}")

        return await self._members.delete(workspace_id, target_user_id)

    async def list_members(self, workspace_id: str, user_id: str,
                           role_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        await self._require_workspace(workspace_id)
        await self._require_role(workspace_id, user_id,
                                 [MemberRole.VIEWER, MemberRole.EDITOR,
                                  MemberRole.ADMIN, MemberRole.OWNER])

        return await self._members.find_all(workspace_id, role_filter)

    # ═══════════════════════════════════════════════════════════════════
    # Internal — Init
    # ═══════════════════════════════════════════════════════════════════

    async def _create_default_collection(self, workspace_id: str) -> str:
        now = datetime.now(timezone.utc)
        result = await self._collections.insert_one({
            "workspace_id": workspace_id,
            "name": self.DEFAULT_COLLECTION_NAME,
            "description": "默认知识集合",
            "icon": self.DEFAULT_COLLECTION_ICON,
            "created_at": now, "updated_at": now,
        })
        return str(result.inserted_id)

    async def _rollback_workspace_creation(self, workspace_id: str) -> None:
        """Best-effort compensation for standalone MongoDB deployments."""
        cleanup_steps = (
            ("members", lambda: self._members.delete_all_in_workspace(workspace_id)),
            ("collections", lambda: self._collections.delete_many({"workspace_id": workspace_id})),
            ("workspace", lambda: self._workspace_repo.delete(workspace_id)),
        )
        for resource, operation_factory in cleanup_steps:
            try:
                await operation_factory()
            except Exception:
                logger.exception(
                    "Workspace rollback failed: id=%s resource=%s",
                    workspace_id,
                    resource,
                )

    # ═══════════════════════════════════════════════════════════════════
    # Internal — Auth helpers
    # ═══════════════════════════════════════════════════════════════════

    async def _get_role(self, workspace_id: str, user_id: str) -> Optional[MemberRole]:
        role_str = await self._members.find_role(workspace_id, user_id)
        if role_str:
            try:
                return MemberRole(role_str)
            except ValueError:
                return None
        return None

    async def _is_member(self, workspace_id: str, user_id: str) -> bool:
        return await self._get_role(workspace_id, user_id) is not None

    async def _require_member(self, workspace_id: str, user_id: str) -> MemberRole:
        role = await self._get_role(workspace_id, user_id)
        if role is None:
            raise PermissionDeniedError(user_id, "member")
        return role

    async def _require_role(self, workspace_id: str, user_id: str,
                            allowed_roles: List[MemberRole]) -> MemberRole:
        role = await self._require_member(workspace_id, user_id)
        if role not in allowed_roles:
            required = " / ".join(r.value for r in allowed_roles)
            raise PermissionDeniedError(user_id, required)
        return role

    # ═══════════════════════════════════════════════════════════════════
    # Internal — Stats
    # ═══════════════════════════════════════════════════════════════════

    async def _count_collections(self, workspace_id: str) -> int:
        return await self._collections.count_documents({"workspace_id": workspace_id})

    async def _count_documents(self, workspace_id: str) -> int:
        coll_ids = []
        cursor = self._collections.find({"workspace_id": workspace_id}, projection={"_id": 1})
        async for c in cursor:
            coll_ids.append(str(c["_id"]))
        if not coll_ids:
            return 0
        return await self._db["documents"].count_documents({"collection_id": {"$in": coll_ids}})

    async def _get_collections_brief(self, workspace_id: str) -> List[Dict[str, Any]]:
        cursor = self._collections.find({"workspace_id": workspace_id}).sort("created_at", 1)
        collections = []
        async for c in cursor:
            coll_id = str(c["_id"])
            doc_count = await self._db["documents"].count_documents({"collection_id": coll_id})
            collections.append({"id": coll_id, "name": c.get("name", ""), "document_count": doc_count})
        return collections

    async def _require_workspace(self, workspace_id: str) -> Dict[str, Any]:
        try:
            workspace = await self._workspace_repo.find_by_id(workspace_id)
        except ValueError as e:
            raise InvalidObjectIdError(str(e))
        if workspace is None:
            raise WorkspaceNotFoundError(workspace_id)
        return workspace
