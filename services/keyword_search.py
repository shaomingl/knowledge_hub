"""
Knowledge Hub — Keyword Search Service

BM25 + Metadata Filter + Tag Filter

CPU-bound BM25 scoring is offloaded to ``asyncio.to_thread`` to avoid
blocking the asyncio event loop.
"""

import asyncio
import logging
import re
from collections import defaultdict
from math import log

logger = logging.getLogger(__name__)


class BM25Scorer:
    """纯 Python BM25 实现 — 零外部依赖。"""

    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self._docs: list[list[str]] = []
        self._doc_len: list[int] = []
        self._avgdl: float = 0.0
        self._df: dict[str, int] = defaultdict(int)
        self._f: list[dict[str, int]] = []
        self._N: int = 0

    def fit(self, documents: list[str]) -> None:
        """训练 BM25 模型 — 构建倒排索引。"""
        self._docs = [self._tokenize(d) for d in documents]
        self._doc_len = [len(d) for d in self._docs]
        self._N = len(self._docs)
        self._avgdl = sum(self._doc_len) / self._N if self._N else 0.0
        self._df.clear()
        self._f.clear()
        for tokens in self._docs:
            freq: dict[str, int] = defaultdict(int)
            for t in tokens:
                freq[t] += 1
            self._f.append(freq)
            for t in set(tokens):
                self._df[t] += 1

    def search(self, query: str, top_k: int = 10) -> list[tuple[int, float]]:
        """搜索，返回 [(doc_index, score), ...] 按分降序。"""
        if self._N == 0:
            return []
        query_tokens = self._tokenize(query)
        scores: list[float] = [0.0] * self._N
        for token in query_tokens:
            df = self._df.get(token, 0)
            if df == 0:
                continue
            idf = log((self._N - df + 0.5) / (df + 0.5) + 1.0)
            for i in range(self._N):
                tf = self._f[i].get(token, 0)
                if tf == 0:
                    continue
                doc_len = self._doc_len[i]
                score = idf * (tf * (self.k1 + 1)) / (tf + self.k1 * (1 - self.b + self.b * doc_len / self._avgdl))
                scores[i] += score
        ranked = sorted(enumerate(scores), key=lambda x: -x[1])
        return [(idx, s) for idx, s in ranked if s > 0][:top_k]

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        """中英文混合分词。"""
        tokens = []
        # 提取英文单词
        en_words = re.findall(r'[a-zA-Z0-9_]+', text.lower())
        tokens.extend(en_words)
        # 提取中文字符
        cn_chars = re.findall(r'[一-鿿]', text)
        tokens.extend(cn_chars)
        # 中文 bigram
        for i in range(len(cn_chars) - 1):
            tokens.append(cn_chars[i] + cn_chars[i + 1])
        return tokens


class KeywordSearch:
    """关键词搜索 — BM25 + Metadata Filter。

    CPU-bound BM25 scoring is offloaded to ``asyncio.to_thread``.
    """

    def __init__(self):
        self._bm25: BM25Scorer | None = None
        self._documents: list[dict] = []  # [{id, text, metadata}, ...]

    def index(self, documents: list[dict]) -> None:
        """构建索引。documents: [{id, text, metadata}, ...]"""
        self._documents = documents
        self._bm25 = BM25Scorer()
        self._bm25.fit([d["text"] for d in documents])
        logger.info(f"BM25 index built: {len(documents)} documents")

    def _search_sync(
        self,
        query: str,
        top_k: int = 10,
        tags: list[str] | None = None,
        status: str | None = None,
    ) -> list[dict]:
        """Synchronous search (called from thread pool)."""
        if self._bm25 is None or self._bm25._N == 0:
            return []

        ranked = self._bm25.search(query, top_k=top_k)
        results = []
        for idx, score in ranked:
            doc = self._documents[idx]
            # Metadata filter
            if tags and not any(t in doc.get("metadata", {}).get("tags", []) for t in tags):
                continue
            if status and doc.get("metadata", {}).get("status") != status:
                continue
            results.append({
                "chunk_id": doc["id"],
                "document_id": doc.get("document_id", ""),
                "document": doc["text"],
                "score": round(score / (1.0 + score), 4),  # 归一化到 [0, 1]
                "metadata": doc.get("metadata", {}),
                "method": "keyword",
            })
        return results[:top_k]

    async def search(
        self,
        query: str,
        top_k: int = 10,
        tags: list[str] | None = None,
        status: str | None = None,
    ) -> list[dict]:
        """异步搜索 — offloads BM25 scoring to thread pool.

        This prevents the CPU-bound scoring loop from blocking the event loop.
        """
        return await asyncio.to_thread(
            self._search_sync, query, top_k, tags, status
        )

    async def search_documents(
        self,
        documents: list[dict],
        query: str,
        top_k: int = 10,
        tags: list[str] | None = None,
        status: str | None = None,
    ) -> list[dict]:
        """Search an isolated corpus without mutating the shared BM25 index."""
        def _search():
            isolated = KeywordSearch()
            isolated.index(documents)
            return isolated._search_sync(query, top_k, tags, status)

        return await asyncio.to_thread(_search)
