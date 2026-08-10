"""
Knowledge Hub — Vector Repository (ChromaDB)

向量存储与检索。每个 Workspace 独立 Collection，支持隔离。
"""

import asyncio
import logging
import os
from typing import Any

import chromadb
from chromadb.config import Settings

logger = logging.getLogger(__name__)


class VectorRepository:
    """
    ChromaDB 向量存储 — 按 Workspace 隔离。

    替换为其它向量数据库（Pinecone/Weaviate/Milvus）时：
    只需实现相同接口的 Repository 即可，上层代码零改动。
    """

    COLLECTION_PREFIX = "vectors_ws_"

    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        path: str | None = None,
        embedding_dim: int = 384,
    ):
        host = host or os.getenv("CHROMA_HOST", "localhost")
        port = port or int(os.getenv("CHROMA_PORT", "8000"))
        path = path or os.getenv("CHROMA_PERSIST_DIRECTORY", "./data/chroma")
        self._dim = embedding_dim
        try:
            self._client = chromadb.HttpClient(host=host, port=port)
            self._client.heartbeat()
            self._mode = "server"
            logger.info(f"VectorRepo ChromaDB 已连接: {host}:{port}")
        except Exception:
            logger.info(f"VectorRepo ChromaDB 服务不可用，使用本地模式: {path}")
            self._client = chromadb.PersistentClient(
                path=path,
                settings=Settings(anonymized_telemetry=False),
            )
            self._mode = "embedded"

    def _collection_name(self, workspace_id: str) -> str:
        return f"{self.COLLECTION_PREFIX}{workspace_id}"

    def get_or_create_collection(self, workspace_id: str):
        """按 Workspace 隔离获取/创建 Collection。"""
        name = self._collection_name(workspace_id)
        return self._client.get_or_create_collection(
            name=name,
            metadata={"workspace_id": workspace_id, "dim": str(self._dim)},
        )

    async def upsert(
        self,
        workspace_id: str,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict] | None = None,
    ) -> None:
        """Upsert 向量（存在则更新，不存在则插入）。"""
        if not ids:
            return
        def _upsert():
            coll = self.get_or_create_collection(workspace_id)
            coll.upsert(
                ids=ids,
                embeddings=embeddings,
                documents=documents,
                metadatas=metadatas or [{}] * len(ids),
            )

        await asyncio.to_thread(_upsert)

    async def delete_by_ids(self, workspace_id: str, ids: list[str]) -> None:
        """按 ID 删除向量。"""
        if not ids:
            return
        def _delete():
            self.get_or_create_collection(workspace_id).delete(ids=ids)

        try:
            await asyncio.to_thread(_delete)
        except Exception:
            logger.exception("Failed to delete vectors by ids: workspace=%s", workspace_id)
            raise

    async def delete_by_document(self, workspace_id: str, document_id: str) -> None:
        """删除文档的所有 chunks 向量。"""
        def _delete():
            self.get_or_create_collection(workspace_id).delete(
                where={"document_id": document_id}
            )

        try:
            await asyncio.to_thread(_delete)
        except Exception:
            logger.exception(
                "Failed to delete document vectors: workspace=%s document=%s",
                workspace_id,
                document_id,
            )
            raise

    async def delete_workspace(self, workspace_id: str) -> None:
        """删除整个 Workspace 的向量 Collection。"""
        name = self._collection_name(workspace_id)

        def _delete():
            names = {
                item.name if hasattr(item, "name") else str(item)
                for item in self._client.list_collections()
            }
            if name in names:
                self._client.delete_collection(name)

        try:
            await asyncio.to_thread(_delete)
        except Exception:
            logger.exception("Failed to delete workspace vectors: workspace=%s", workspace_id)
            raise

    async def health_status(self) -> dict[str, Any]:
        """Return the active Chroma mode and verify that it responds."""
        try:
            await asyncio.to_thread(self._client.heartbeat)
            return {"ok": True, "mode": self._mode}
        except Exception as ex:
            return {"ok": False, "mode": self._mode, "error": str(ex)[:200]}

    async def search(
        self,
        workspace_id: str,
        query_embedding: list[float],
        top_k: int = 10,
        where: dict | None = None,
    ) -> list[dict]:
        """Top-K 相似度检索。"""
        def _search():
            coll = self.get_or_create_collection(workspace_id)
            if coll.count() == 0:
                return None
            kwargs: dict[str, Any] = {
                "query_embeddings": [query_embedding],
                "n_results": top_k,
            }
            if where:
                kwargs["where"] = where
            return coll.query(**kwargs)

        results = await asyncio.to_thread(_search)
        if results is None:
            return []
        items = []
        if results["ids"] and results["ids"][0]:
            for i in range(len(results["ids"][0])):
                items.append({
                    "chunk_id": results["ids"][0][i],
                    "document": results["documents"][0][i] if results["documents"] else "",
                    "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                    "score": float(1.0 - results["distances"][0][i]) if results["distances"] else 0.0,
                    "method": "vector",
                })
        return items

    async def count(self, workspace_id: str) -> int:
        return await asyncio.to_thread(
            lambda: self.get_or_create_collection(workspace_id).count()
        )
