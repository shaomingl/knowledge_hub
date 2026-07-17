"""
Knowledge Hub — Collection Repository

纯数据库访问层。
"""


from datetime import datetime, timezone

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase
from typing import Any
from collections.abc import Mapping


class CollectionRepository:
    """Collection 数据访问层。"""

    COLLECTION = "collections"

    def __init__(self, db: AsyncIOMotorDatabase):
        self._collection = db[self.COLLECTION]

    @classmethod
    async def create_indexes(cls, db: AsyncIOMotorDatabase) -> None:
        """在应用启动时创建所有必要索引（幂等 — 已存在的索引会被跳过）。"""
        coll = db[cls.COLLECTION]
        await coll.create_index(
            [("workspace_id", 1), ("name", 1)],
            unique=True,
            name="idx_workspace_name",
        )
        await coll.create_index(
            [("workspace_id", 1)],
            name="idx_workspace_id",
        )

    # ── 写入 ──────────────────────────────────────────────────────────────

    async def create(self, data: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        doc = {**data, "created_at": now, "updated_at": now}
        result = await self._collection.insert_one(doc)
        doc["_id"] = result.inserted_id
        return self._to_output(doc)

    async def update(
        self, collection_id: str, data: dict[str, Any]
    ) -> dict[str, Any] | None:
        oid = self._to_oid(collection_id)
        update_doc = {**data, "updated_at": datetime.now(timezone.utc)}
        result = await self._collection.find_one_and_update(
            {"_id": oid}, {"$set": update_doc}, return_document=True,
        )
        return self._to_output(result) if result else None

    async def delete(self, collection_id: str) -> bool:
        oid = self._to_oid(collection_id)
        result = await self._collection.delete_one({"_id": oid})
        return result.deleted_count > 0

    # ── 查询 ──────────────────────────────────────────────────────────────

    async def find_by_id(self, collection_id: str) -> dict[str, Any] | None:
        oid = self._to_oid(collection_id)
        doc = await self._collection.find_one({"_id": oid})
        return self._to_output(doc) if doc else None

    async def find_by_workspace(
        self,
        workspace_id: str,
        page: int = 1,
        page_size: int = 20,
        keyword: str | None = None,
        with_document_count: bool = True,
    ) -> tuple[list[dict[str, Any]], int]:
        """分页查询，支持关键词搜索 + 可选聚合 document_count（单次 aggregation 替代 N+1）。"""
        page = max(page, 1)
        page_size = max(min(page_size, 100), 1)

        match: dict[str, Any] = {"workspace_id": workspace_id}
        if keyword:
            safe_keyword = str(keyword)[:100]
            match["name"] = {"$regex": safe_keyword, "$options": "i"}

        if with_document_count:
            return await self._find_with_counts(match, page, page_size)
        else:
            return await self._find_simple(match, page, page_size)

    async def exists_by_name(self, name: str, workspace_id: str) -> bool:
        doc = await self._collection.find_one(
            {"name": name, "workspace_id": workspace_id},
            projection={"_id": 1},
        )
        return doc is not None

    async def count(self, workspace_id: str | None = None) -> int:
        query = {"workspace_id": workspace_id} if workspace_id else {}
        return await self._collection.count_documents(query)

    async def get_ids_by_workspace(self, workspace_id: str) -> list[str]:
        cursor = self._collection.find(
            {"workspace_id": workspace_id}, projection={"_id": 1}
        )
        return [str(doc["_id"]) async for doc in cursor]

    # ── 内部 ──────────────────────────────────────────────────────────────

    async def _find_with_counts(
        self, match: dict, page: int, page_size: int
    ) -> tuple[list[dict[str, Any]], int]:
        """使用 aggregation pipeline 一次性完成分页 + document_count，消除 N+1。"""
        skip = (page - 1) * page_size
        pipeline: list[dict[str, Any]] = [
            {"$match": match},
            {"$lookup": {
                "from": "documents",
                "localField": "_id",
                "foreignField": "collection_id",
                "as": "_docs",
            }},
            {"$addFields": {"document_count": {"$size": "$_docs"}}},
            {"$project": {"_docs": 0}},
            {"$sort": {"sort": -1, "created_at": -1}},
            {"$facet": {
                "items": [{"$skip": skip}, {"$limit": page_size}],
                "total": [{"$count": "count"}],
            }},
        ]
        cursor = self._collection.aggregate(pipeline)
        results = await cursor.to_list(length=1)
        if not results:
            return [], 0
        facet = results[0]
        items = [self._to_output(doc) for doc in facet.get("items", [])]
        total = facet.get("total", [{}])[0].get("count", 0) if facet.get("total") else 0
        return items, total

    async def _find_simple(
        self, match: dict, page: int, page_size: int
    ) -> tuple[list[dict[str, Any]], int]:
        """简单分页（不需要 document_count 时使用）。"""
        skip = (page - 1) * page_size
        total = await self._collection.count_documents(match)
        cursor = (
            self._collection.find(match)
            .sort([("sort", -1), ("created_at", -1)])
            .skip(skip).limit(page_size)
        )
        items = [self._to_output(doc) async for doc in cursor]
        return items, total

    @staticmethod
    def _to_oid(collection_id: str) -> ObjectId:
        try:
            return ObjectId(collection_id)
        except Exception:
            raise ValueError(f"无效的 ObjectId 格式: {collection_id}")

    @staticmethod
    def _to_output(doc: dict[str, Any]) -> dict[str, Any]:
        out = dict(doc)
        if "_id" in out:
            out["id"] = str(out.pop("_id"))
        return out
