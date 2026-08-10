"""
Knowledge Hub — Chunk Repository

纯数据库访问层。当前存 MongoDB，后续可替换为 ChromaDB。
"""

from datetime import datetime, timezone

from motor.motor_asyncio import AsyncIOMotorDatabase


class ChunkRepository:
    """Chunk 数据访问层 — 预留 ChromaDB 替换接口。"""

    COLLECTION = "chunks"

    def __init__(self, db: AsyncIOMotorDatabase):
        self._db = db
        self._collection = db[self.COLLECTION]

    @classmethod
    async def create_indexes(cls, db: AsyncIOMotorDatabase) -> None:
        """创建必要索引。"""
        coll = db[cls.COLLECTION]
        await coll.create_index(
            [("document_id", 1), ("index", 1)],
            unique=True,
            name="idx_document_index_unique",
        )
        await coll.create_index(
            [("document_id", 1)],
            name="idx_document_id",
        )

    async def create_chunks(self, chunks: list) -> list[str]:
        """批量插入 chunks。"""
        if not chunks:
            return []
        now = datetime.now(timezone.utc)
        docs = [
            {
                "chunk_id": c.chunk_id,
                "document_id": c.document_id,
                "content": c.content,
                "index": c.index,
                "start_offset": c.start_offset,
                "end_offset": c.end_offset,
                "char_count": len(c.content),
                "metadata": c.metadata,
                "created_at": now,
            }
            for c in chunks
        ]
        result = await self._collection.insert_many(docs)
        return [str(oid) for oid in result.inserted_ids]

    async def delete_by_document(self, document_id: str) -> int:
        """删除文档的所有 chunks。"""
        r = await self._collection.delete_many({"document_id": document_id})
        return r.deleted_count

    async def find_by_document(
        self, document_id: str, page: int = 1, page_size: int = 50,
    ) -> tuple[list[dict], int]:
        """按 document_id 分页查询 chunks。"""
        page = max(page, 1)
        page_size = max(min(page_size, 100), 1)
        skip = (page - 1) * page_size

        query = {"document_id": document_id}
        total = await self._collection.count_documents(query)
        cursor = (
            self._collection.find(query)
            .sort("index", 1)
            .skip(skip).limit(page_size)
        )
        items = []
        async for doc in cursor:
            if "_id" in doc:
                del doc["_id"]
            items.append(doc)
        return items, total

    async def count(self, document_id: str | None = None) -> int:
        query = {"document_id": document_id} if document_id else {}
        return await self._collection.count_documents(query)

    async def find_searchable_by_workspace(self, workspace_id: str) -> list[dict]:
        """Return indexed chunks in KeywordSearch's input format."""
        collection_ids = [
            str(doc["_id"])
            async for doc in self._db["collections"].find(
                {"workspace_id": workspace_id}, {"_id": 1, "name": 1}
            )
        ]
        if not collection_ids:
            return []

        documents = {}
        cursor = self._db["documents"].find(
            {"collection_id": {"$in": collection_ids}, "status": "indexed"},
            {"_id": 1, "title": 1, "collection_id": 1, "tags": 1},
        )
        async for doc in cursor:
            documents[str(doc["_id"])] = doc
        if not documents:
            return []

        items = []
        cursor = self._collection.find({"document_id": {"$in": list(documents)}})
        async for chunk in cursor:
            doc = documents[chunk["document_id"]]
            items.append({
                "id": chunk.get("chunk_id", ""),
                "document_id": chunk["document_id"],
                "text": chunk.get("content", ""),
                "metadata": {
                    "document_title": doc.get("title", ""),
                    "collection_id": doc.get("collection_id", ""),
                    "workspace_id": workspace_id,
                    "tags": doc.get("tags", []),
                    "index": chunk.get("index", 0),
                    "status": "indexed",
                },
            })
        return items
