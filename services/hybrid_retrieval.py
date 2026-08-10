"""
Knowledge Hub — Hybrid Retrieval Service

融合向量检索 + BM25 关键词检索，RRF (Reciprocal Rank Fusion) 加权。

Vector search and keyword search now run in parallel via ``asyncio.gather``,
reducing end-to-end retrieval latency.
"""

import asyncio
import logging
import time

from repositories.chunk_repository import ChunkRepository
from repositories.vector_repository import VectorRepository
from schemas.citation import AnswerContext, Citation
from services.embedding_service import EmbeddingService
from services.keyword_search import KeywordSearch
from services.rerank_service import RerankService

logger = logging.getLogger(__name__)


class HybridRetrieval:
    """
    混合检索 — 向量 + 关键词。

    Flow:
      Query → [Embedding Search ‖ Keyword Search] (parallel)
           → RRF Score Fusion
           → Rerank (optional, async)
           → Top-K Chunks + Citations
    """

    RRF_K = 60  # RRF 平滑因子

    def __init__(
        self,
        embedding_svc: EmbeddingService,
        vector_repo: VectorRepository,
        keyword_search: KeywordSearch | None = None,
        reranker: RerankService | None = None,
        chunk_repo: ChunkRepository | None = None,
    ):
        self._embedding = embedding_svc
        self._vector_repo = vector_repo
        self._keyword = keyword_search or KeywordSearch()
        self._reranker = reranker
        self._chunk_repo = chunk_repo

    async def search(
        self,
        query: str,
        workspace_id: str,
        top_k: int = 5,
        tags: list[str] | None = None,
        enable_rerank: bool = True,
    ) -> AnswerContext:
        """执行混合检索 — vector + keyword in parallel."""
        t0 = time.monotonic()
        logger.info(f"Hybrid search: q='{query[:80]}' ws={workspace_id} top_k={top_k}")

        # 1. Embedding (async, thread-pooled)
        query_vec = await self._embedding.embed(query)

        # Refresh the workspace-scoped BM25 corpus from persistent chunks.
        keyword_docs = None
        if self._chunk_repo is not None:
            keyword_docs = await self._chunk_repo.find_searchable_by_workspace(workspace_id)

        # 2. Parallel: Vector + Keyword (both async)
        vector_candidates = top_k * (10 if tags else 2)
        vector_task = asyncio.create_task(
            self._vector_repo.search(
                workspace_id, query_vec, top_k=vector_candidates,
                where={"status": "indexed"},
            )
        )
        if keyword_docs is None:
            keyword_task = asyncio.create_task(
                self._keyword.search(
                    query, top_k=top_k * 2, tags=tags, status="indexed",
                )
            )
        else:
            keyword_task = asyncio.create_task(
                self._keyword.search_documents(
                    keyword_docs, query, top_k=top_k * 2,
                    tags=tags, status="indexed",
                )
            )

        vector_results, keyword_results = await asyncio.gather(
            vector_task, keyword_task
        )

        # MongoDB is authoritative for workspace membership, document status,
        # current chunk text, and tags. Chroma results must pass this whitelist
        # so stale or moved vectors can never leak into an answer.
        if keyword_docs is not None:
            authoritative = {doc["id"]: doc for doc in keyword_docs}
            filtered_vectors = []
            for item in vector_results:
                current = authoritative.get(item.get("chunk_id", ""))
                if current is None:
                    continue
                current_tags = current.get("metadata", {}).get("tags", [])
                if tags and not any(tag in current_tags for tag in tags):
                    continue
                filtered_vectors.append({
                    **item,
                    "document_id": current.get("document_id", ""),
                    "document": current.get("text", ""),
                    "metadata": {
                        **(item.get("metadata", {}) or {}),
                        **current.get("metadata", {}),
                    },
                })
            vector_results = filtered_vectors
        elif tags:
            vector_results = [
                item for item in vector_results
                if any(
                    tag in (item.get("metadata", {}) or {}).get("tags", [])
                    for tag in tags
                )
            ]

        # 3. RRF Fusion
        fused = self._rrf_fusion(vector_results, keyword_results)
        fused = fused[:top_k * 2]

        # 4. Rerank (async, thread-pooled)
        if enable_rerank and self._reranker and fused:
            fused = await self._reranker.rerank(query, fused, top_k=top_k)

        final = fused[:top_k]
        latency_ms = (time.monotonic() - t0) * 1000

        # 5. Build Citations
        citations = self._build_citations(final)

        logger.info(f"Hybrid search done: {len(final)} results in {latency_ms:.0f}ms")
        return AnswerContext(
            query=query,
            chunks=final,
            citations=citations,
            fusion_scores=[c.get("score", 0) for c in final],
            reranked=any(chunk.get("reranked", False) for chunk in final),
            retrieval_latency_ms=round(latency_ms, 1),
        )

    def _rrf_fusion(self, vector: list[dict], keyword: list[dict]) -> list[dict]:
        """RRF 融合：对两个排序列表进行加权合并。"""
        scores: dict[str, dict] = {}

        for rank, item in enumerate(vector):
            cid = item.get("chunk_id", "")
            rrf_score = 1.0 / (self.RRF_K + rank + 1)
            if cid not in scores:
                scores[cid] = {**item, "score": rrf_score * 0.6}
            else:
                scores[cid]["score"] += rrf_score * 0.6
            scores[cid]["_v_rank"] = rank

        for rank, item in enumerate(keyword):
            cid = item.get("chunk_id", "")
            rrf_score = 1.0 / (self.RRF_K + rank + 1)
            if cid not in scores:
                scores[cid] = {**item, "score": rrf_score * 0.4}
            else:
                scores[cid]["score"] += rrf_score * 0.4
            scores[cid]["_k_rank"] = rank

        fused = sorted(scores.values(), key=lambda x: -x["score"])
        # 归一化
        if fused:
            max_s = max(c["score"] for c in fused) or 1.0
            for c in fused:
                c["score"] = round(c["score"] / max_s, 4)
        return fused

    def _build_citations(self, chunks: list[dict]) -> list[Citation]:
        """从 Chunks 构建 Citation 列表。"""
        citations = []
        for c in chunks:
            meta = c.get("metadata", {}) or {}
            citations.append(Citation(
                chunk_id=c.get("chunk_id", ""),
                document_id=c.get("document_id", ""),
                document_title=meta.get("document_title", meta.get("title", c.get("document_id", ""))),
                collection_id=meta.get("collection_id", ""),
                collection_name=meta.get("collection_name", ""),
                workspace_id=meta.get("workspace_id", ""),
                content=(c.get("document", "") or "")[:200],
                index=meta.get("index", c.get("index", 0)),
                relevance_score=c.get("score", 0.0),
                search_method=c.get("_v_rank", -1) >= 0 and c.get("_k_rank", -1) >= 0 and "both" or (c.get("_v_rank", -1) >= 0 and "vector" or "keyword"),
            ))
        return citations

    def build_keyword_index(self, chunks: list[dict]) -> None:
        """为 Chunks 构建 BM25 关键词索引。"""
        self._keyword.index(chunks)
