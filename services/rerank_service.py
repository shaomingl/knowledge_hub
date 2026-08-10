"""
Knowledge Hub — Rerank Service

重排序：对 Top-K 召回结果用 Cross-Encoder 重新打分。
支持可替换接口（后续可切换为 LLM Reranker）。

CPU-bound Cross-Encoder inference is offloaded to ``asyncio.to_thread``.
"""

import asyncio
import logging
import math
import os
from typing import Optional

logger = logging.getLogger(__name__)


class RerankService:
    """
    Cross-Encoder 重排序。

    输入: query + chunk_texts
    输出: 重新排序后的 (index, score) 列表

    All CPU-bound model calls are offloaded to a thread pool via
    ``asyncio.to_thread`` to avoid blocking the event loop.
    """

    def __init__(self, model_name: str | None = None):
        self.model_name = model_name or os.getenv(
            "RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2"
        )
        self._model: Optional[object] = None

    async def _load_model(self) -> None:
        """Lazy-load Cross-Encoder in a thread."""
        if self._model is not None:
            return
        logger.info(f"Loading Rerank model: {self.model_name}")

        def _load():
            from sentence_transformers import CrossEncoder
            return CrossEncoder(self.model_name)

        self._model = await asyncio.to_thread(_load)

    async def _ensure_model(self) -> object:
        await self._load_model()
        return self._model

    async def rerank(self, query: str, chunks: list[dict], top_k: int = 5) -> list[dict]:
        """
        对 chunks 重新排序（异步）。

        Args:
            query: 用户查询
            chunks: [{chunk_id, document, score, ...}, ...]
            top_k: 返回 Top-K

        Returns:
            重新排序后的 chunks（含 rerank_score）
        """
        if not chunks:
            return []

        try:
            await self._ensure_model()

            def _predict():
                pairs = [(query, c.get("document", "")[:500]) for c in chunks]
                scores = self._model.predict(pairs).tolist()
                if isinstance(scores, float):
                    scores = [scores]
                return scores

            scores = await asyncio.to_thread(_predict)

            for i, c in enumerate(chunks):
                c["original_score"] = c.get("score", 0)
                raw = float(scores[i]) if i < len(scores) else 0.0
                # Sigmoid normalize Cross-Encoder score (-10~10 → 0~1)
                c["score"] = round(1.0 / (1.0 + math.exp(-raw)), 4)
                c["reranked"] = True

            ranked = sorted(chunks, key=lambda x: -x.get("score", 0))
            return ranked[:top_k]
        except Exception as e:
            logger.warning(f"Rerank failed, returning original order: {e}")
            return chunks[:top_k]

    async def close(self) -> None:
        """Release model resources."""
        if self._model is not None:
            logger.info(f"Releasing Rerank model: {self.model_name}")
            self._model = None
