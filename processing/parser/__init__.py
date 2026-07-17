"""
Parser — 统一文档解析接口

支持: PDF (pypdf), Markdown, TXT, DOCX (python-docx)
返回统一的 DocumentContent 数据结构。
"""

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


def _detect_language(text: str) -> str:
    """检测文本语言：中文字符 > 10% → zh-CN，否则 en。"""
    chinese_chars = len(re.findall(r'[一-鿿]', text))
    return "zh-CN" if chinese_chars > len(text) * 0.1 else "en"


@dataclass
class DocumentContent:
    """解析后的统一文档结构。"""
    title: str
    content: str
    file_type: str
    page_count: int = 0
    language: str = ""
    metadata: dict = field(default_factory=dict)


# =============================================================================
# Abstract Parser
# =============================================================================

class BaseParser(ABC):
    """解析器抽象基类。"""

    @abstractmethod
    def parse(self, raw: bytes, file_name: str) -> DocumentContent:
        """解析原始字节，返回 DocumentContent。"""
        ...

    @abstractmethod
    def supports(self, file_type: str) -> bool:
        """检查是否支持该文件类型。"""
        ...


# =============================================================================
# Concrete Parsers
# =============================================================================

class MarkdownParser(BaseParser):
    """Markdown 解析器 — 原生文本，无需转换。"""

    def parse(self, raw: bytes, file_name: str) -> DocumentContent:
        text = raw.decode("utf-8", errors="ignore")
        title = file_name.rsplit(".", 1)[0] if "." in file_name else file_name
        return DocumentContent(
            title=title,
            content=text,
            file_type="md",
            page_count=1,
            language=_detect_language(text),
            metadata={"source_file": file_name},
        )

    def supports(self, file_type: str) -> bool:
        return file_type in ("md", "markdown")


class TxtParser(BaseParser):
    """TXT 解析器。"""

    def parse(self, raw: bytes, file_name: str) -> DocumentContent:
        text = raw.decode("utf-8", errors="ignore")
        title = file_name.rsplit(".", 1)[0] if "." in file_name else file_name
        chinese_chars = len(re.findall(r'[一-鿿]', text))
        return DocumentContent(
            title=title,
            content=text,
            file_type="txt",
            page_count=1,
            language="zh-CN" if chinese_chars > len(text) * 0.1 else "en",
            metadata={"source_file": file_name},
        )

    def supports(self, file_type: str) -> bool:
        return file_type in ("txt", "text")


class DocxParser(BaseParser):
    """DOCX 解析器 — 需要 python-docx。"""

    def parse(self, raw: bytes, file_name: str) -> DocumentContent:
        try:
            from io import BytesIO
            from docx import Document as DocxDocument
            doc = DocxDocument(BytesIO(raw))
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            content = "\n\n".join(paragraphs)
            title = file_name.rsplit(".", 1)[0] if "." in file_name else file_name
            return DocumentContent(
                title=title,
                content=content,
                file_type="docx",
                page_count=len(paragraphs) // 40 + 1,
                language=_detect_language(content),
                metadata={"source_file": file_name, "paragraph_count": len(paragraphs)},
            )
        except ImportError:
            raise RuntimeError("python-docx 未安装，无法解析 DOCX 文件")

    def supports(self, file_type: str) -> bool:
        return file_type in ("docx", "doc")


class PdfParser(BaseParser):
    """PDF 解析器 — 需要 pypdf。"""

    def parse(self, raw: bytes, file_name: str) -> DocumentContent:
        try:
            from io import BytesIO
            from pypdf import PdfReader
            reader = PdfReader(BytesIO(raw))
            pages = []
            for page in reader.pages:
                text = page.extract_text()
                if text:
                    pages.append(text)
            content = "\n\n".join(pages)
            title = file_name.rsplit(".", 1)[0] if "." in file_name else file_name
            return DocumentContent(
                title=title,
                content=content,
                file_type="pdf",
                page_count=len(reader.pages),
                language=_detect_language(content),
                metadata={"source_file": file_name, "page_count": len(reader.pages)},
            )
        except ImportError:
            raise RuntimeError("pypdf 未安装，无法解析 PDF 文件")

    def supports(self, file_type: str) -> bool:
        return file_type == "pdf"


# =============================================================================
# Parser Registry — 可插拔
# =============================================================================

class DocumentParser:
    """
    统一文档解析器 — 根据 file_type 自动选择 Parser。
    新增格式只需 register() 即可。
    """

    def __init__(self):
        self._parsers: list[BaseParser] = [
            MarkdownParser(),
            TxtParser(),
            DocxParser(),
            PdfParser(),
        ]

    def register(self, parser: BaseParser) -> None:
        """注册新的解析器（可插拔设计）。"""
        self._parsers.append(parser)

    def parse(self, raw: bytes, file_name: str) -> DocumentContent:
        """自动选择解析器并解析。"""
        ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else "txt"
        for parser in self._parsers:
            if parser.supports(ext):
                return parser.parse(raw, file_name)
        raise ValueError(f"不支持的文件类型: {ext}（支持: md, txt, docx, pdf）")
