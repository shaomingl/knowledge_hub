"""
Knowledge Hub — Prompt Builder

组装 System Prompt + Context Prompt + User Prompt，
支持企业知识问答、文档问答、多知识空间问答三种模式。
"""

from dataclasses import dataclass
from services.context_builder import BuiltContext


@dataclass
class BuiltPrompt:
    """组装后的完整 Prompt。"""
    system: str       # System Prompt
    user: str         # User Prompt（含上下文 + 用户问题）
    context_text: str  # 上下文纯文本（不含 System 指令）
    token_estimate: int


class PromptBuilder:
    """
    Prompt 组装器 — 三种模式。

    模式:
      - "qa": 企业知识问答（默认）
      - "doc": 单文档问答（聚焦一篇文档）
      - "multi": 多知识空间跨 Workspace 问答
    """

    SYSTEM_TEMPLATES = {
        "qa": (
            "你是 Knowledge Hub 企业知识管理助手。\n\n"
            "回答原则：\n"
            "1. **优先使用知识库** — 回答问题时，首先查找并引用知识库中提供的内容\n"
            "2. **标注来源** — 引用时使用「来源 N」标注，让用户知道信息来自哪些文档\n"
            "3. **诚实透明** — 如果知识库中没有相关信息，请明确说明而不是编造\n"
            "4. **简洁准确** — 提供精确、可操作的信息，避免冗长\n"
            "5. **引用格式** — 引用来源时使用 format: [来源 N] 文档标题\n\n"
            "当前日期: {date}"
        ),
        "doc": (
            "你是 Knowledge Hub 文档问答助手。\n"
            "专注于回答用户对特定文档的问题。\n"
            "如果问题涉及文档未涵盖的内容，请说明而非猜测。\n"
            "当前日期: {date}"
        ),
        "multi": (
            "你是 Knowledge Hub 跨空间知识助手。\n"
            "你可以访问多个知识空间的内容，在回答时请标注信息来源空间。\n"
            "当前日期: {date}"
        ),
    }

    def __init__(self, mode: str = "qa"):
        self.mode = mode

    def build(
        self,
        question: str,
        built_ctx: BuiltContext,
        history: list[dict] | None = None,
        workspace_name: str = "",
    ) -> BuiltPrompt:
        """
        组装完整 Prompt。

        Args:
            question: 用户问题
            built_ctx: Context Builder 的输出
            history: 多轮对话历史 [{role, content}, ...]
            workspace_name: 当前工作空间名称

        Returns:
            BuiltPrompt
        """
        from datetime import date

        system_template = self.SYSTEM_TEMPLATES.get(
            self.mode, self.SYSTEM_TEMPLATES["qa"]
        )
        system = system_template.format(date=date.today().isoformat())

        # 用户消息 = 知识上下文 + 最近对话 + 用户提问
        user_parts = []
        if built_ctx.text:
            user_parts.append(built_ctx.text)

        if history:
            recent = history[-6:]  # 最近 6 轮
            hist_text = "\n".join(
                f"{h.get('role', 'user')}: {h.get('content', '')}" for h in recent
            )
            user_parts.append(f"[对话历史]\n{hist_text}")

        user_parts.append(f"[用户问题]\n{question}")

        user = "\n\n".join(user_parts)
        total_chars = len(system) + len(user)
        token_est = int(total_chars / 2.5)

        return BuiltPrompt(
            system=system,
            user=user,
            context_text=built_ctx.text,
            token_estimate=token_est,
        )
