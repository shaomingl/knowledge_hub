"""
Chunk Splitter — 文档切片策略

支持: Fixed Size / Recursive / Markdown Header / Sentence
默认: Recursive Character Splitter
"""

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class Chunk:
    """文档切片。"""
    chunk_id: str
    document_id: str
    content: str
    index: int
    start_offset: int
    end_offset: int
    metadata: dict = field(default_factory=dict)


class BaseSplitter(ABC):
    """切片器抽象基类。"""

    def __init__(self, chunk_size: int = 500, chunk_overlap: int = 50):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    @abstractmethod
    def split(self, text: str, document_id: str) -> list[Chunk]:
        ...

    def _make_chunks(self, segments: list[str], document_id: str) -> list[Chunk]:
        """将字符串列表转为 Chunk 列表（含 offset 计算和 overlap）。"""
        chunks = []
        offset = 0
        for i, segment in enumerate(segments):
            chunks.append(Chunk(
                chunk_id=f"{document_id}_chunk_{i}",
                document_id=document_id,
                content=segment,
                index=i,
                start_offset=offset,
                end_offset=offset + len(segment),
                metadata={"char_count": len(segment)},
            ))
            offset += len(segment) - self.chunk_overlap if self.chunk_overlap > 0 else len(segment)
        return chunks


class FixedSizeSplitter(BaseSplitter):
    """固定大小切片（按字符数硬切）。"""

    def split(self, text: str, document_id: str) -> list[Chunk]:
        segments = [
            text[i:i + self.chunk_size]
            for i in range(0, len(text), self.chunk_size - self.chunk_overlap)
        ]
        return self._make_chunks(segments, document_id)


class RecursiveSplitter(BaseSplitter):
    """
    递归切片器（默认）— 按分隔符优先级逐步切分：
      \n\n → \n → 。→ . → 空格 → 字符
    """

    SEPARATORS = ["\n\n", "\n", "。", ". ", "? ", "! ", " ", ""]

    def split(self, text: str, document_id: str) -> list[Chunk]:
        segments = self._recursive_split(text, self.SEPARATORS)
        return self._make_chunks(segments, document_id)

    def _recursive_split(self, text: str, separators: list[str]) -> list[str]:
        sep = separators[0]
        next_seps = separators[1:]

        if not sep:
            # 最后兜底：按字符硬切
            return [text[i:i + self.chunk_size] for i in range(0, len(text), self.chunk_size - self.chunk_overlap)]

        splits = text.split(sep) if sep != " " else [text]
        result: list[str] = []
        current = ""
        for part in splits:
            if len(current) + len(part) <= self.chunk_size:
                current += (sep + part if current else part)
            else:
                if current:
                    result.append(current)
                if len(part) > self.chunk_size:
                    result.extend(self._recursive_split(part, next_seps))
                    current = ""
                else:
                    current = part
        if current:
            result.append(current)
        return result


class SentenceSplitter(BaseSplitter):
    """按句子边界切分。"""

    _SENTENCE_RE = re.compile(r'(?<=[。！？.!?\n])\s*')

    def split(self, text: str, document_id: str) -> list[Chunk]:
        sentences = [s.strip() for s in self._SENTENCE_RE.split(text) if s.strip()]
        segments: list[str] = []
        current = ""
        for sent in sentences:
            if len(current) + len(sent) <= self.chunk_size:
                current += sent
            else:
                if current:
                    segments.append(current)
                current = sent
        if current:
            segments.append(current)
        return self._make_chunks(segments, document_id)


class MarkdownSplitter(BaseSplitter):
    """Markdown 标题层级切片 — 以 # 标题为边界。"""

    _HEADER_RE = re.compile(r'(?=^#{1,6}\s)', re.MULTILINE)

    def split(self, text: str, document_id: str) -> list[Chunk]:
        sections = [s.strip() for s in self._HEADER_RE.split(text) if s.strip()]
        segments: list[str] = []
        current = ""
        for section in sections:
            if len(current) + len(section) <= self.chunk_size:
                current += ("\n\n" + section if current else section)
            else:
                if current:
                    segments.append(current)
                if len(section) > self.chunk_size:
                    # 超大 section → 递归子切片
                    sub = RecursiveSplitter(self.chunk_size, self.chunk_overlap)
                    segments.extend([c.content for c in sub.split(section, document_id)])
                    current = ""
                else:
                    current = section
        if current:
            segments.append(current)
        return self._make_chunks(segments, document_id)


# =============================================================================
# ChunkSplitter — 统一入口（可插拔）
# =============================================================================

class ChunkSplitter:
    """
    统一切片器 — 默认使用 RecursiveSplitter。
    可通过 strategy 参数切换策略。
    """

    STRATEGIES = {
        "recursive": RecursiveSplitter,
        "fixed": FixedSizeSplitter,
        "sentence": SentenceSplitter,
        "markdown": MarkdownSplitter,
    }

    def __init__(self, strategy: str = "recursive", chunk_size: int = 500, chunk_overlap: int = 50):
        splitter_cls = self.STRATEGIES.get(strategy, RecursiveSplitter)
        self._splitter = splitter_cls(chunk_size=chunk_size, chunk_overlap=chunk_overlap)

    def split(self, text: str, document_id: str) -> list[Chunk]:
        return self._splitter.split(text, document_id)
