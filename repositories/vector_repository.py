"""
Knowledge Hub — Vector Repository (ChromaDB)

向量存储与检索。每个 Workspace 独立 Collection，支持隔离。
"""

import logging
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
        host: str = "localhost",
        port: int = 8000,
        path: str = "./data/chroma",
        embedding_dim: int = 384,
    ):
        self._dim = embedding_dim
        try:
            self._client = chromadb.HttpClient(host=host, port=port)
            self._client.heartbeat()
            logger.info(f"VectorRepo ChromaDB 已连接: {host}:{port}")
        except Exception:
            logger.info(f"VectorRepo ChromaDB 服务不可用，使用本地模式: {path}")
            self._client = chromadb.PersistentClient(
                path=path,
                settings=Settings(anonymized_telemetry=False),
            )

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
        coll = self.get_or_create_collection(workspace_id)
        # M1 fix: use ChromaDB native upsert (atomic)
        coll.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas or [{}] * len(ids),
        )

    async def delete_by_ids(self, workspace_id: str, ids: list[str]) -> None:
        """按 ID 删除向量。"""
        if not ids:
            return
        coll = self.get_or_create_collection(workspace_id)
        try:
            coll.delete(ids=ids)
        except Exception:
            pass

    async def delete_by_document(self, workspace_id: str, document_id: str) -> None:
        """删除文档的所有 chunks 向量。"""
        coll = self.get_or_create_collection(workspace_id)
        try:
            coll.delete(where={"document_id": document_id})
        except Exception:
            pass

    async def delete_workspace(self, workspace_id: str) -> None:
        """删除整个 Workspace 的向量 Collection。"""
        name = self._collection_name(workspace_id)
        try:
            self._client.delete_collection(name)
        except Exception:
            pass

    async def search(
        self,
        workspace_id: str,
        query_embedding: list[float],
        top_k: int = 10,
        where: dict | None = None,
    ) -> list[dict]:
        """Top-K 相似度检索。"""
        coll = self.get_or_create_collection(workspace_id)
        if coll.count() == 0:
            return []

        kwargs: dict[str, Any] = {
            "query_embeddings": [query_embedding],
            "n_results": top_k,
        }
        if where:
            kwargs["where"] = where

        results = coll.query(**kwargs)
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
        coll = self.get_or_create_collection(workspace_id)
        return coll.count()
