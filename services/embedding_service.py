"""
Knowledge Hub — Embedding Service

统一文本向量化接口。支持：
  - SentenceTransformer 本地模型（默认 all-MiniLM-L6-v2）
  - 后续可切换为 OpenAI / Voyage API

CPU-bound model inference is offloaded to a thread pool to avoid
blocking the asyncio event loop.
"""

import asyncio
import hashlib
import logging
import os
import time
from typing import Optional

logger = logging.getLogger(__name__)


class EmbeddingService:
    """
    文本 Embedding 服务 — 可插拔设计。

    默认使用 SentenceTransformer 本地模型（与 ChromaDB 内置一致）。
    支持单条/批量 embed，LRU 缓存，模型版本管理。

    所有 CPU-bound encode 操作通过 ``asyncio.to_thread`` 在默认线程池中执行，
    避免阻塞事件循环。
    """

    def __init__(self, model_name: str | None = None, device: str = "cpu"):
        self.model_name = model_name or os.getenv(
            "EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
        )
        self._model: Optional[object] = None
        self._device = device
        self._cache: dict[str, list[float]] = {}
        self._cache_hits = 0
        self._cache_misses = 0
        self.version = f"{model_name}@1.0"

    async def _load_model(self) -> None:
        """Lazy-load the model in a thread (avoids blocking startup)."""
        if self._model is not None:
            return
        logger.info(f"Loading Embedding model: {self.model_name}")
        t0 = time.monotonic()

        def _load():
            from sentence_transformers import SentenceTransformer
            return SentenceTransformer(self.model_name, device=self._device)

        self._model = await asyncio.to_thread(_load)
        logger.info(f"Model loaded ({time.monotonic() - t0:.1f}s) dim={self.dim}")

    async def _ensure_model(self) -> object:
        """Ensure the model is loaded (idempotent)."""
        await self._load_model()
        return self._model

    @property
    def dim(self) -> int:
        if self._model is None:
            return 384  # all-MiniLM-L6-v2 default dimension
        try:
            return self._model.get_embedding_dimension()
        except AttributeError:
            try:
                return self._model.get_sentence_embedding_dimension()
            except Exception:
                return 384

    async def embed(self, text: str) -> list[float]:
        """单条文本向量化（异步，带缓存）。

        CPU-bound encode is offloaded to thread pool via ``asyncio.to_thread``.
        """
        cache_key = hashlib.md5(text.encode("utf-8")).hexdigest()
        if cache_key in self._cache:
            self._cache_hits += 1
            return self._cache[cache_key]

        self._cache_misses += 1
        model = await self._ensure_model()

        def _encode():
            return model.encode(text, normalize_embeddings=True).tolist()

        vec = await asyncio.to_thread(_encode)

        # LRU eviction
        if len(self._cache) > 5000:
            for _ in range(1000):
                self._cache.pop(next(iter(self._cache)))
        self._cache[cache_key] = vec
        return vec

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """批量向量化（异步，跳过缓存 — 批量场景下文本重复概率极低）。

        CPU-bound encode is offloaded to thread pool.
        """
        if not texts:
            return []
        self._cache_misses += len(texts)
        model = await self._ensure_model()

        def _encode_batch():
            return model.encode(texts, normalize_embeddings=True).tolist()

        vecs = await asyncio.to_thread(_encode_batch)
        return [list(v) for v in vecs]

    async def close(self) -> None:
        """Release model resources (call during shutdown)."""
        if self._model is not None:
            logger.info(f"Releasing Embedding model: {self.model_name}")
            self._model = None
        self._cache.clear()

    @property
    def cache_stats(self) -> dict:
        return {
            "size": len(self._cache),
            "hits": self._cache_hits,
            "misses": self._cache_misses,
        }
