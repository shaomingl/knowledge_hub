"""
AI Service — 统一 LLM 调用入口

所有 LLM 调用集中通过此模块完成，便于统一管理 token、重试、降级。

核心能力：
  1. chat() —— 知识对话（上下文 + 知识检索结果 → LLM 回复）
  2. chat_stream() —— 流式知识对话（逐 token SSE）
  3. summarize() —— 文本摘要
  4. get_stats() —— 运行时统计（供 Monitor 读取）
"""
import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, AsyncGenerator, Dict, List, Optional

from anthropic import AsyncAnthropic

logger = logging.getLogger(__name__)

# ── C3 fix: timeout + retry config ────────────────────────────────────
LLM_TIMEOUT_SECONDS = 60
LLM_MAX_RETRIES = 3
LLM_RETRY_BACKOFF = 1.5  # exponential base


# ── 数据结构 ──────────────────────────────────────────────────────────────────

@dataclass
class AIServiceStats:
    """AI Service 运行时统计，供 Monitor 使用。"""
    total:     int   = 0
    success:   int   = 0
    total_ms:  float = 0.0

    @property
    def success_rate(self) -> float:
        return self.success / self.total if self.total else 1.0

    @property
    def avg_ms(self) -> float:
        return self.total_ms / self.total if self.total else 0.0


@dataclass
class AIServiceResponse:
    content:     str
    success:     bool
    latency_ms:  float = 0.0


@dataclass
class ConversationResult:
    response:    str
    latency_ms:  float = 0.0
    knowledge_used: bool = False


# ── AI Service ────────────────────────────────────────────────────────────────

class AIService:
    """
    统一 LLM 调用入口。

    替代旧 EchoMind 的多 Agent 编排器。去掉了：
      - AgentType 枚举（4 种客服 Agent）
      - 意图路由表（_INTENT_ROUTING）
      - 并行协作（run_parallel）
      - 升级检测（_needs_escalation）
      - 路由惩罚反馈（update_routing_penalties）

    保留：
      - LLM 调用核心（_call_llm）
      - 上下文注入逻辑
      - 运行时统计
    """

    SYSTEM_PROMPT = (
        "你是 Knowledge Hub 知识管理助手。基于提供的知识库内容，"
        "准确、简洁地回答团队成员的问题。"
        "如果知识库中没有相关信息，请如实说明并提供获取信息的建议。"
        "回答时应引用知识库中的具体内容来源。"
    )

    def __init__(
        self,
        api_key:  str,
        base_url: Optional[str] = None,
        model:    str = "claude-3-5-sonnet-20241022",
    ):
        kwargs: Dict[str, Any] = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url
        self._client = AsyncAnthropic(**kwargs)
        self._model  = model
        self.stats   = AIServiceStats()

    # ── 主入口 ────────────────────────────────────────────────────────────────

    async def chat(
        self,
        message: str,
        context: str = "",
        history: Optional[List[Dict[str, str]]] = None,
    ) -> AIServiceResponse:
        """
        知识对话：将用户消息 + 上下文 + 历史 → LLM 回复。

        context: 来自 ConversationContextManager 的格式化上下文
        history: 最近的对话历史（可选）
        """
        t0 = time.monotonic()
        self.stats.total += 1
        try:
            content = await self._call_llm(message, context, history)
            ms = (time.monotonic() - t0) * 1000
            self.stats.success += 1
            self.stats.total_ms += ms
            return AIServiceResponse(
                content=content,
                success=True,
                latency_ms=ms,
            )
        except Exception as ex:
            ms = (time.monotonic() - t0) * 1000
            self.stats.total_ms += ms
            logger.error(f"AI Service 调用失败: {ex}")
            return AIServiceResponse(
                content="抱歉，处理您的请求时出现问题，请稍后重试。",
                success=False,
                latency_ms=ms,
            )

    async def summarize(self, text: str, max_tokens: int = 256) -> str:
        """对文本生成摘要。"""
        text = self._clean_text(text)
        prompt = self._clean_text(f"用 2-3 句话总结以下内容的关键信息：\n{text}")
        try:
            resp = await self._client.messages.create(
                model=self._model,
                max_tokens=max_tokens,
                temperature=0.0,
                messages=[{"role": "user", "content": prompt}],
            )
            return self._clean_text(resp.content[0].text).strip()
        except Exception as ex:
            logger.warning(f"摘要生成失败: {ex}")
            return f"内容包含 {len(text)} 个字符（摘要生成失败）"

    async def chat_stream(
        self,
        message: str,
        context: str = "",
        history: Optional[List[Dict[str, str]]] = None,
    ) -> AsyncGenerator[str, None]:
        """流式知识对话：逐 token 返回 LLM 回复（C2 fix: true streaming）。"""
        messages = self._build_messages(message, context, history)
        try:
            async with self._client.messages.stream(
                model=self._model,
                max_tokens=1024,
                system=self.SYSTEM_PROMPT,
                messages=messages,
            ) as stream:
                async for text in stream.text_stream:
                    yield text
        except Exception as ex:
            logger.error(f"Stream 错误: {ex}")
            yield f"\n\n[错误: {str(ex)[:200]}]"

    # ── LLM 调用 ──────────────────────────────────────────────────────────────

    async def _call_llm_with_retry(
        self, messages: List[Dict[str, str]],
    ) -> str:
        """带超时+重试的 LLM 调用（C3 fix）。"""
        last_error = None
        for attempt in range(LLM_MAX_RETRIES):
            try:
                resp = await asyncio.wait_for(
                    self._client.messages.create(
                        model=self._model,
                        max_tokens=1024,
                        system=self.SYSTEM_PROMPT,
                        messages=messages,
                    ),
                    timeout=LLM_TIMEOUT_SECONDS,
                )
                return resp.content[0].text
            except asyncio.TimeoutError:
                last_error = f"超时 (>{LLM_TIMEOUT_SECONDS}s)"
                wait = LLM_RETRY_BACKOFF ** attempt
                logger.warning(f"LLM 超时 attempt={attempt+1}, retry in {wait:.1f}s")
                await asyncio.sleep(wait)
            except Exception as e:
                last_error = str(e)[:200]
                if attempt < LLM_MAX_RETRIES - 1:
                    wait = LLM_RETRY_BACKOFF ** attempt
                    logger.warning(f"LLM 失败 attempt={attempt+1}, retry in {wait:.1f}s: {last_error}")
                    await asyncio.sleep(wait)
                else:
                    raise

        raise RuntimeError(f"LLM 调用失败（{LLM_MAX_RETRIES} 次重试后）: {last_error}")

    async def _call_llm(
        self,
        message: str,
        context: str = "",
        history: Optional[List[Dict[str, str]]] = None,
    ) -> str:
        """核心 LLM 调用：构建 messages → 调用 API（含重试+超时）→ 返回文本。"""
        messages = self._build_messages(message, context, history)
        try:
            return await self._call_llm_with_retry(messages)
        except Exception as ex:
            logger.error(f"LLM 调用最终失败: {ex}")
            raise

    def _build_messages(
        self,
        message: str,
        context: str = "",
        history: Optional[List[Dict[str, str]]] = None,
    ) -> List[Dict[str, str]]:
        """构建 messages 列表（供 chat 和 chat_stream 共享）。"""
        messages: List[Dict[str, str]] = []

        if context:
            messages.append({"role": "user", "content": f"[背景信息]\n{self._clean_text(context)}"})
            messages.append({"role": "assistant", "content": "好的，我已了解背景信息。"})

        if history:
            for h in history[-6:]:
                role = h.get("role", "user")
                content = self._clean_text(h.get("content", ""))
                messages.append({"role": role, "content": content})

        messages.append({"role": "user", "content": self._clean_text(message)})
        return messages

    # ── 统计（供 Monitor 读取）────────────────────────────────────────────────

    def get_stats(self) -> Dict[str, Any]:
        return {
            "ai_service": {
                "total":        self.stats.total,
                "success_rate": round(self.stats.success_rate, 3),
                "avg_ms":       round(self.stats.avg_ms, 1),
            }
        }

    # ── 工具方法 ──────────────────────────────────────────────────────────────

    @staticmethod
    def _clean_text(value: str) -> str:
        """移除 Unicode 代理字符，防止 HTTP 客户端编码崩溃。"""
        if value is None:
            return ""
        if not isinstance(value, str):
            value = str(value)
        return value.encode("utf-8", errors="ignore").decode("utf-8")
