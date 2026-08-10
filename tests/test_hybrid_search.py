"""
Knowledge Hub — Hybrid Retrieval 模块测试

覆盖：Embedding / BM25 / RRF Fusion / Citation
"""

from unittest.mock import AsyncMock, MagicMock

import pytest


# =============================================================================
# Sample Data
# =============================================================================

SAMPLE_DOCS = [
    {"id": "c1", "document_id": "d1", "text": "Redis 哨兵模式配置需要设置 sentinel.conf", "metadata": {"tags": ["Redis"], "status": "indexed"}},
    {"id": "c2", "document_id": "d2", "text": "Python FastAPI 依赖注入使用 Depends", "metadata": {"tags": ["FastAPI"], "status": "indexed"}},
    {"id": "c3", "document_id": "d3", "text": "Docker Compose 编排多服务容器", "metadata": {"tags": ["Docker"], "status": "indexed"}},
    {"id": "c4", "document_id": "d1", "text": "Redis 集群需要至少 3 个主节点", "metadata": {"tags": ["Redis"], "status": "indexed"}},
    {"id": "c5", "document_id": "d4", "text": "MongoDB 聚合管道使用 $lookup 关联查询", "metadata": {"tags": ["MongoDB"], "status": "indexed"}},
]


# =============================================================================
# Part 1 — Embedding
# =============================================================================

class _Encoded(list):
    def tolist(self):
        return list(self)


class _FakeEmbeddingModel:
    @staticmethod
    def encode(texts, normalize_embeddings=True):
        def encode_one(text):
            value = float((len(text) % 7) + 1) / 8.0
            return [value] * 384

        if isinstance(texts, str):
            return _Encoded(encode_one(texts))
        return _Encoded([encode_one(text) for text in texts])

    @staticmethod
    def get_embedding_dimension():
        return 384


@pytest.fixture
def embedding_service():
    from services.embedding_service import EmbeddingService

    service = EmbeddingService()
    service._model = _FakeEmbeddingModel()
    return service

class TestEmbeddingService:
    async def test_embed_single(self, embedding_service):
        vec = await embedding_service.embed("Hello world")
        assert len(vec) == 384
        assert all(isinstance(v, float) for v in vec)

    async def test_embed_cache(self, embedding_service):
        v1 = await embedding_service.embed("test cache")
        v2 = await embedding_service.embed("test cache")
        assert v1 == v2
        assert embedding_service.cache_stats["hits"] >= 1

    async def test_embed_batch(self, embedding_service):
        texts = ["hello", "world", "test"]
        vecs = await embedding_service.embed_batch(texts)
        assert len(vecs) == 3
        for v in vecs:
            assert len(v) == 384

    async def test_embed_empty(self):
        from services.embedding_service import EmbeddingService
        svc = EmbeddingService()
        vecs = await svc.embed_batch([])
        assert vecs == []

    def test_dim_property(self):
        from services.embedding_service import EmbeddingService
        svc = EmbeddingService()
        assert svc.dim == 384


# =============================================================================
# Part 2 — Keyword Search (BM25)
# =============================================================================

class TestBM25:
    async def test_search(self):
        from services.keyword_search import KeywordSearch
        ks = KeywordSearch()
        ks.index(SAMPLE_DOCS)
        results = await ks.search("Redis 哨兵", top_k=3)
        assert len(results) > 0
        assert results[0]["method"] == "keyword"

    async def test_search_no_match(self):
        from services.keyword_search import KeywordSearch
        ks = KeywordSearch()
        ks.index(SAMPLE_DOCS)
        results = await ks.search("zzzznonexistent", top_k=3)
        assert len(results) == 0

    async def test_tag_filter(self):
        from services.keyword_search import KeywordSearch
        ks = KeywordSearch()
        ks.index(SAMPLE_DOCS)
        results = await ks.search("Redis", top_k=5, tags=["Redis"])
        assert len(results) > 0
        for r in results:
            assert "Redis" in r["metadata"].get("tags", [])

    async def test_empty_index(self):
        from services.keyword_search import KeywordSearch
        ks = KeywordSearch()
        results = await ks.search("test")
        assert results == []


# =============================================================================
# Part 3 — RRF Fusion
# =============================================================================

class TestRRFFusion:
    def test_fusion(self):
        from services.hybrid_retrieval import HybridRetrieval
        from services.embedding_service import EmbeddingService
        from repositories.vector_repository import VectorRepository

        hybrid = HybridRetrieval(
            embedding_svc=EmbeddingService(),
            vector_repo=VectorRepository(),
        )
        vector = [
            {"chunk_id": "c1", "document": "Redis 配置", "score": 0.9, "method": "vector"},
            {"chunk_id": "c3", "document": "Docker Compose", "score": 0.5, "method": "vector"},
        ]
        keyword = [
            {"chunk_id": "c1", "document": "Redis 配置", "score": 0.8, "method": "keyword"},
            {"chunk_id": "c4", "document": "Redis 集群", "score": 0.7, "method": "keyword"},
        ]
        fused = hybrid._rrf_fusion(vector, keyword)
        assert len(fused) >= 2
        # c1 should be top (appears in both)
        assert fused[0]["chunk_id"] == "c1"


class TestHybridAuthoritativeFiltering:
    @pytest.mark.asyncio
    async def test_vector_results_use_mongo_whitelist_and_tags(self):
        from services.hybrid_retrieval import HybridRetrieval

        embedding = MagicMock()
        embedding.embed = AsyncMock(return_value=[0.1, 0.2])
        vector_repo = MagicMock()
        vector_repo.search = AsyncMock(return_value=[
            {
                "chunk_id": "c1",
                "document": "stale Redis text",
                "metadata": {"tags": ["Redis"]},
                "score": 0.9,
            },
            {
                "chunk_id": "stale-or-moved",
                "document": "must not leak",
                "metadata": {"tags": ["Redis"]},
                "score": 0.99,
            },
            {
                "chunk_id": "c2",
                "document": "FastAPI text",
                "metadata": {"tags": ["FastAPI"]},
                "score": 0.8,
            },
        ])
        chunk_repo = MagicMock()
        chunk_repo.find_searchable_by_workspace = AsyncMock(return_value=[
            {
                "id": "c1",
                "document_id": "d1",
                "text": "current Redis text",
                "metadata": {"tags": ["Redis"], "status": "indexed"},
            },
            {
                "id": "c2",
                "document_id": "d2",
                "text": "current FastAPI text",
                "metadata": {"tags": ["FastAPI"], "status": "indexed"},
            },
        ])
        keyword = MagicMock()
        keyword.search_documents = AsyncMock(return_value=[])
        service = HybridRetrieval(
            embedding_svc=embedding,
            vector_repo=vector_repo,
            keyword_search=keyword,
            chunk_repo=chunk_repo,
        )

        result = await service.search("Redis", "ws1", tags=["Redis"])

        assert [item["chunk_id"] for item in result.chunks] == ["c1"]
        assert result.chunks[0]["document"] == "current Redis text"
        assert result.reranked is False


# =============================================================================
# Part 4 — Citation
# =============================================================================

class TestCitation:
    def test_citation_create(self):
        from schemas.citation import Citation
        c = Citation(
            chunk_id="c1", document_id="d1", document_title="Redis 配置指南",
            content="Redis 哨兵模式配置需要设置 sentinel.conf",
            relevance_score=0.95, index=0,
        )
        assert c.chunk_id == "c1"
        assert c.relevance_score == 0.95
        assert c.search_method == "hybrid"

    def test_answer_context(self):
        from schemas.citation import AnswerContext, Citation
        ctx = AnswerContext(
            query="Redis 哨兵",
            chunks=[{"id": "c1"}],
            citations=[Citation(chunk_id="c1", document_id="d1", document_title="test", content="hello", relevance_score=0.9, index=0)],
            fusion_scores=[0.9],
            reranked=True,
            retrieval_latency_ms=120.5,
        )
        assert ctx.reranked is True
        assert ctx.retrieval_latency_ms == 120.5


# =============================================================================
# Part 5 — Search Schema
# =============================================================================

class TestSearchSchema:
    def test_request_valid(self):
        from schemas.search import SearchRequest
        r = SearchRequest(query="Redis 哨兵", workspace_id="665a1b2c3d4e5f6a7b8c9d0e", top_k=5)
        assert r.query == "Redis 哨兵"
        assert r.enable_rerank is True

    def test_request_validation(self):
        from schemas.search import SearchRequest
        with pytest.raises(ValueError):
            SearchRequest(query="", workspace_id="short", top_k=100)
