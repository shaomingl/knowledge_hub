"""
Metadata Extractor — 从文档中提取结构化元数据

可插拔：内置基础提取器，后续可接入 AI 摘要和标签推荐。
"""

import re
from dataclasses import dataclass, field


@dataclass
class DocumentMetadata:
    """提取后的元数据。"""
    title: str
    char_count: int
    language: str = ""
    keywords: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    summary: str = ""
    extra: dict = field(default_factory=dict)


class MetadataExtractor:
    """元数据提取器 — 策略可插拔。"""

    def __init__(self):
        self._extractors: list[callable] = [
            self._extract_char_count,
            self._extract_language,
            self._extract_keywords,
        ]

    def extract(self, title: str, content: str, file_type: str = "") -> DocumentMetadata:
        """依次执行所有提取策略。"""
        meta = DocumentMetadata(title=title, char_count=len(content))
        for ext in self._extractors:
            ext(meta, content)
        meta.extra["file_type"] = file_type
        return meta

    def add_extractor(self, f: callable) -> None:
        """注册新的提取器（可插拔设计）。"""
        self._extractors.append(f)

    # ── 内置策略 ──────────────────────────────────────────────────────

    @staticmethod
    def _extract_char_count(meta: DocumentMetadata, content: str) -> None:
        meta.char_count = len(content)

    @staticmethod
    def _extract_language(meta: DocumentMetadata, content: str) -> None:
        chinese = len(re.findall(r'[一-鿿]', content))
        meta.language = "zh-CN" if chinese > len(content) * 0.1 else "en"

    @staticmethod
    def _extract_keywords(meta: DocumentMetadata, content: str) -> None:
        """基于 TF 的简单关键词提取（非 AI）。"""
        # 提取 Markdown 标题中的术语
        headers = re.findall(r'^#+\s*(.+)$', content, re.MULTILINE)
        code_terms = re.findall(r'`([a-zA-Z_./-]+)`', content)
        keywords = list(dict.fromkeys(headers[:5] + code_terms[:5]))
        meta.keywords = keywords[:10]

    def extract_tags_from_content(self, content: str) -> list[str]:
        """从内容中提取标签候选（代码块语言、技术栈关键词等）。"""
        langs = re.findall(r'```(\w+)', content)
        tech = re.findall(r'\b(Redis|Docker|Kubernetes|Python|FastAPI|MongoDB|PostgreSQL|React|Vue|Node\.js)\b', content, re.IGNORECASE)
        return list(dict.fromkeys(langs + [t.lower() for t in tech]))[:8]
