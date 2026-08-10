"""
Knowledge Hub — Member Repository

Member 数据库访问层。
纯 CRUD，不包含业务逻辑或权限校验。
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase


class MemberRepository:
    """Member 数据访问层。"""

    COLLECTION = "members"

    def __init__(self, db: AsyncIOMotorDatabase):
        self._collection = db[self.COLLECTION]

    @classmethod
    async def create_indexes(cls, db: AsyncIOMotorDatabase) -> None:
        coll = db[cls.COLLECTION]
        await coll.create_index(
            [("workspace_id", 1), ("user_id", 1)],
            unique=True,
            name="idx_workspace_user_unique",
        )
        await coll.create_index(
            [("user_id", 1), ("role", 1)],
            name="idx_user_role",
        )

    async def find_role(
        self, workspace_id: str, user_id: str
    ) -> Optional[str]:
        """按 workspace_id + user_id 查角色，非成员返回 None。"""
        doc = await self._collection.find_one(
            {"workspace_id": workspace_id, "user_id": user_id},
            projection={"role": 1},
        )
        return doc.get("role") if doc else None

    async def insert(
        self, record: Dict[str, Any]
    ) -> str:
        """插入成员记录，返回 inserted_id。"""
        if "joined_at" not in record:
            record["joined_at"] = datetime.now(timezone.utc)
        result = await self._collection.insert_one(record)
        return str(result.inserted_id)

    async def update_role(
        self, workspace_id: str, user_id: str, new_role: str
    ) -> Optional[Dict[str, Any]]:
        """更新角色并返回新文档。"""
        result = await self._collection.find_one_and_update(
            {"workspace_id": workspace_id, "user_id": user_id},
            {"$set": {"role": new_role}},
            return_document=True,
        )
        if result and "_id" in result:
            result.pop("_id")
        return result

    async def delete(
        self, workspace_id: str, user_id: str
    ) -> bool:
        """删除成员记录。"""
        result = await self._collection.delete_one({
            "workspace_id": workspace_id,
            "user_id": user_id,
        })
        return result.deleted_count > 0

    async def delete_all_in_workspace(self, workspace_id: str) -> int:
        """删除空间下所有成员，返回删除数。"""
        result = await self._collection.delete_many(
            {"workspace_id": workspace_id}
        )
        return result.deleted_count

    async def find_all(
        self,
        workspace_id: str,
        role_filter: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """获取成员列表，按加入时间排序。"""
        query: Dict[str, Any] = {"workspace_id": workspace_id}
        if role_filter:
            query["role"] = role_filter

        cursor = self._collection.find(query).sort("joined_at", 1)
        members = []
        async for doc in cursor:
            if "_id" in doc:
                del doc["_id"]
            members.append(doc)
        return members

    async def count(self, workspace_id: str) -> int:
        """统计空间成员数量。"""
        return await self._collection.count_documents(
            {"workspace_id": workspace_id}
        )

    async def get_workspace_ids_by_user(self, user_id: str, role: Optional[str] = None) -> List[str]:
        """获取用户加入的所有 workspace_id。"""
        query: Dict[str, Any] = {"user_id": user_id}
        if role:
            query["role"] = role
        cursor = self._collection.find(query, projection={"workspace_id": 1})
        ids = []
        async for doc in cursor:
            wid = doc.get("workspace_id")
            if wid:
                ids.append(wid)
        return ids
