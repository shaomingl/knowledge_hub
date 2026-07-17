"""
Text Cleaner — 文本清洗与标准化
"""

import re
import unicodedata
from dataclasses import dataclass


@dataclass
class CleanText:
    """清洗后的文本。"""
    content: str
    original_length: int
    cleaned_length: int


class TextCleaner:
    """文本清洗器 — 策略可插拔。"""

    def __init__(self):
        self._filters: list[callable] = [
            self._normalize_unicode,
            self._remove_html_tags,
            self._remove_control_chars,
            self._normalize_line_endings,
            self._compress_blank_lines,
            self._strip_whitespace,
        ]

    def clean(self, text: str) -> CleanText:
        """依次执行所有清洗策略。"""
        original_len = len(text)
        result = text
        for f in self._filters:
            result = f(result)
        return CleanText(
            content=result,
            original_length=original_len,
            cleaned_length=len(result),
        )

    def add_filter(self, f: callable) -> None:
        """注册新的清洗策略（可插拔设计）。"""
        self._filters.append(f)

    # ── 内置策略 ──────────────────────────────────────────────────────

    @staticmethod
    def _normalize_unicode(text: str) -> str:
        """Unicode NFC 标准化。"""
        return unicodedata.normalize("NFC", text)

    @staticmethod
    def _remove_html_tags(text: str) -> str:
        """移除 HTML/XML 标签。"""
        return re.sub(r'<[^>]+>', '', text)

    @staticmethod
    def _remove_control_chars(text: str) -> str:
        """移除非打印控制字符（保留换行和制表符）。"""
        return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)

    @staticmethod
    def _normalize_line_endings(text: str) -> str:
        """统一换行符为 \n。"""
        return text.replace('\r\n', '\n').replace('\r', '\n')

    @staticmethod
    def _compress_blank_lines(text: str) -> str:
        """压缩连续空行（>2 个换行 → 2 个换行）。"""
        return re.sub(r'\n{3,}', '\n\n', text)

    @staticmethod
    def _strip_whitespace(text: str) -> str:
        """去除首尾空白 + 压缩行内多余空格。"""
        return re.sub(r'[ \t]+', ' ', text).strip()
