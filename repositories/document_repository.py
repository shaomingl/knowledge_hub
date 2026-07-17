"""
Knowledge Hub — Document Repository

纯数据库访问层。
"""

from datetime import datetime, timezone

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase


class DocumentRepository:
    """Document 数据访问层。"""

    COLLECTION = "documents"

    def __init__(self, db: AsyncIOMotorDatabase):
        self._collection = db[self.COLLECTION]

    @classmethod
    async def create_indexes(cls, db: AsyncIOMotorDatabase) -> None:
        """在应用启动时创建所有必要索引（幂等）。"""
        coll = db[cls.COLLECTION]
        await coll.create_index(
            [("title", 1), ("collection_id", 1)],
            unique=True,
            name="idx_title_collection_unique",
        )
        await coll.create_index(
            [("collection_id", 1), ("status", 1)],
            name="idx_collection_status",
        )
        await coll.create_index(
            [("created_by", 1)],
            name="idx_author",
        )
        await coll.create_index(
            [("tags", 1)],
            name="idx_tags",
        )
        await coll.create_index(
            [("status", 1), ("updated_at", -1)],
            name="idx_status_updated",
        )
        await coll.create_index(
            [("title", "text")],
            name="idx_fulltext_title",
        )

    # ── 写入 ──────────────────────────────────────────────────────────────

    async def create(self, data: dict) -> dict:
        now = datetime.now(timezone.utc)
        doc = {**data, "version": 1, "created_at": now, "updated_at": now}
        result = await self._collection.insert_one(doc)
        doc["_id"] = result.inserted_id
        return self._to_output(doc)

    async def update(self, document_id: str, data: dict) -> dict | None:
        oid = self._to_oid(document_id)
        update_doc = {**data, "updated_at": datetime.now(timezone.utc)}
        # 使用 $inc 原子递增版本号，避免并发冲突
        update_doc_no_version = {k: v for k, v in update_doc.items() if k != "version"}
        update_ops: dict = {"$set": update_doc_no_version}
        if "version" in data:
            update_ops["$inc"] = {"version": 1}
        result = await self._collection.find_one_and_update(
            {"_id": oid}, update_ops, return_document=True,
        )
        return self._to_output(result) if result else None

    async def update_status(
        self, document_id: str, status: str, error_message: str | None = None,
    ) -> dict | None:
        oid = self._to_oid(document_id)
        set_fields: dict = {"status": status, "updated_at": datetime.now(timezone.utc)}
        if error_message:
            set_fields["error_message"] = error_message
        result = await self._collection.find_one_and_update(
            {"_id": oid}, {"$set": set_fields}, return_document=True,
        )
        return self._to_output(result) if result else None

    async def delete(self, document_id: str) -> bool:
        oid = self._to_oid(document_id)
        result = await self._collection.delete_one({"_id": oid})
        return result.deleted_count > 0

    # ── 查询 ──────────────────────────────────────────────────────────────

    async def find_by_id(self, document_id: str) -> dict | None:
        oid = self._to_oid(document_id)
        doc = await self._collection.find_one({"_id": oid})
        return self._to_output(doc) if doc else None

    async def find_by_collection(
        self,
        collection_id: str,
        page: int = 1,
        page_size: int = 20,
        keyword: str | None = None,
        status: str | None = None,
        author: str | None = None,
    ) -> tuple[list[dict], int]:
        query: dict = {"collection_id": collection_id}
        if keyword:
            query["title"] = {"$regex": str(keyword)[:100], "$options": "i"}
        if status:
            query["status"] = status
        if author:
            query["created_by"] = author

        page = max(page, 1)
        page_size = max(min(page_size, 100), 1)
        skip = (page - 1) * page_size

        total = await self._collection.count_documents(query)
        cursor = (
            self._collection.find(query)
            .sort("updated_at", -1)
            .skip(skip).limit(page_size)
        )
        items = [self._to_output(doc) async for doc in cursor]
        return items, total

    async def exists_by_title(self, title: str, collection_id: str) -> bool:
        doc = await self._collection.find_one(
            {"title": title, "collection_id": collection_id},
            projection={"_id": 1},
        )
        return doc is not None

    async def count(self, collection_id: str | None = None) -> int:
        query = {"collection_id": collection_id} if collection_id else {}
        return await self._collection.count_documents(query)

    # ── 内部 ──────────────────────────────────────────────────────────────

    @staticmethod
    def _to_oid(document_id: str) -> ObjectId:
        try:
            return ObjectId(document_id)
        except Exception:
            raise ValueError(f"无效的 ObjectId 格式: {document_id}")

    @staticmethod
    def _to_output(doc: dict) -> dict:
        out = dict(doc)
        if "_id" in out:
            out["id"] = str(out.pop("_id"))
        return out
