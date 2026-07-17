"""
Knowledge Hub — Context Builder

接收 Hybrid Retrieval 返回的 AnswerContext，根据 Token Budget 和 Score
组装 LLM-ready 的上下文文本，自动截断以适配模型上下文窗口。
"""

import logging
from dataclasses import dataclass, field

from schemas.citation import AnswerContext

logger = logging.getLogger(__name__)

# 默认 token 预算（Claude 3.5 Sonnet: 200K，给 Context 分配 60%）
DEFAULT_TOKEN_BUDGET = 120_000


@dataclass
class BuiltContext:
    """组装后的上下文。"""
    text: str                                    # 格式化后的完整上下文文本
    chunks_used: int                             # 实际使用的 chunk 数量
    tokens_estimated: int                        # 估算 token 数（字符/2.5）
    truncated: bool = False                      # 是否发生了截断
    citations: list[dict] = field(default_factory=list)  # 保留引用信息


class ContextBuilder:
    """
    上下文组装器 — 截断策略 + Token Budget 控制。

    截断优先级（从低到高）：
      1. 超过 token_budget → 按 score 降序保留 Top-N chunks
      2. 单个 chunk 超过 max_chunk_chars → 截断到 500 字符
      3. citations 始终保留（用于前端展示）
    """

    MAX_CHUNK_CHARS = 800   # 单个 chunk 最大字符数

    def __init__(self, token_budget: int = DEFAULT_TOKEN_BUDGET):
        self.token_budget = token_budget

    def build(self, answer_ctx: AnswerContext, max_chunks: int = 10) -> BuiltContext:
        """
        从 AnswerContext 构建 LLM 上下文。

        Args:
            answer_ctx: Hybrid Retrieval 返回的完整上下文
            max_chunks: 最多使用多少个 chunks

        Returns:
            BuiltContext — 可直接注入 System Prompt 的文本
        """
        chunks = answer_ctx.chunks[:max_chunks]
        citations = [c.model_dump() for c in answer_ctx.citations[:max_chunks]]

        if not chunks:
            return BuiltContext(
                text="（知识库中未找到相关内容，请基于通用知识回答）",
                chunks_used=0,
                tokens_estimated=10,
                citations=citations,
            )

        parts = ["[知识库检索结果]"]
        used = 0
        total_chars = 0

        for i, chunk in enumerate(chunks):
            content = (chunk.get("document", "") or "")[:self.MAX_CHUNK_CHARS]
            score = chunk.get("score", 0)
            meta = chunk.get("metadata", {}) or {}

            if not content.strip():
                continue

            # M4 fix: 统一使用 /2.5 估算 token（中英混合经验常数）
            estimated_tokens = (total_chars + len(content)) / 2.5
            if estimated_tokens > self.token_budget * 0.8:
                break

            parts.append(
                f"### 来源 {i + 1} (相关度: {score:.2f})\n"
                f"标题: {meta.get('title', meta.get('document_title', '未知'))}\n"
                f"内容: {content}\n"
            )
            used += 1
            total_chars += len(content)

        parts.append(
            "请优先依据以上知识库内容回答用户问题。"
            "如果知识库内容不足以回答问题，请如实说明并建议用户查阅哪些文档。"
            "回答时引用具体来源编号（如「来源 1」）。"
        )

        text = "\n".join(parts)
        tokens_est = int(total_chars / 2.5)
        truncated = used < len(chunks)

        logger.info(
            f"Context 构建: {used}/{len(chunks)} chunks, "
            f"~{tokens_est} tokens, truncated={truncated}"
        )
        return BuiltContext(
            text=text,
            chunks_used=used,
            tokens_estimated=tokens_est,
            truncated=truncated,
            citations=citations,
        )
