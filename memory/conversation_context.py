"""
亮点：多轮对话上下文管理

双层上下文架构，模拟人类记忆机制：
  1. 工作记忆（Redis）—— 当前会话的最近 N 条消息，毫秒级读写
  2. 历史记忆（ChromaDB）—— 跨会话的历史对话，按语义相似度检索

关键设计：
  - 上下文构建时双层记忆融合，按重要性 + 时效性排序
  - 工作记忆超过阈值时自动压缩（LLM 摘要），防止 context 爆炸

ChromaDB I/O is offloaded to ``asyncio.to_thread`` to avoid blocking the event loop.
"""
import asyncio
import hashlib
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

import chromadb
import redis
from anthropic import AsyncAnthropic

logger = logging.getLogger(__name__)


class MsgRole(Enum):
    USER      = "user"
    ASSISTANT = "assistant"
    SYSTEM    = "system"


@dataclass
class Message:
    role:       MsgRole
    content:    str
    timestamp:  datetime = field(default_factory=datetime.now)
    metadata:   Dict[str, Any] = field(default_factory=dict)


@dataclass
class ConversationContext:
    """传给 AI Service 的完整上下文。"""
    recent_messages:  List[Message]   # 工作记忆：最近对话
    relevant_history: List[str]       # 情境记忆：语义相关的历史片段
    summary:          str             # 当前会话摘要（压缩后）

    @staticmethod
    def _clean(text: str) -> str:
        """移除 Unicode 代理字符，防止编码错误。"""
        return text.encode("utf-8", errors="ignore").decode("utf-8")

    def to_prompt_text(self) -> str:
        """将上下文格式化为 LLM 可用的文本。"""
        parts = []
        if self.summary:
            parts.append(f"[会话摘要]\n{self._clean(self.summary)}")
        if self.relevant_history:
            parts.append("[相关历史]\n" + "\n".join(f"- {self._clean(h)}" for h in self.relevant_history[:3]))
        if self.recent_messages:
            parts.append("[最近对话]")
            for m in self.recent_messages:
                parts.append(f"{m.role.value}: {self._clean(m.content)}")
        return "\n\n".join(parts)


class ConversationContextManager:
    """
    双层上下文管理器。

    工作记忆存 Redis（TTL 24h），历史记忆存 ChromaDB（持久化）。
    Redis 不可用时降级为内存字典。
    ChromaDB I/O is offloaded to ``asyncio.to_thread``.
    """

    WORKING_MAX   = 20    # 工作记忆最大条数，超过则触发压缩
    COMPRESS_AT   = 15    # 达到此条数时压缩，保留摘要 + 最近 5 条
    HISTORY_TOP_K = 5     # 历史记忆检索返回条数

    def __init__(
        self,
        redis_url:    str = "redis://localhost:6379/0",
        chroma_host:  str = "localhost",
        chroma_port:  int = 8000,
        chroma_path:  str = "./data/chroma",
        api_key:      str = "",
        base_url:     Optional[str] = None,
        model:        str = "claude-3-5-sonnet-20241022",
    ):
        kwargs: Dict[str, Any] = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url
        self._client = AsyncAnthropic(**kwargs)
        self._model  = model

        # Redis：优先连接服务，连不上则降级为内存字典
        self._redis = None
        self._memory_store: Dict[str, Any] = {}
        try:
            self._redis = redis.from_url(redis_url, decode_responses=True)
            self._redis.ping()
            logger.info(f"Redis connected: {redis_url}")
        except Exception:
            self._redis = None
            logger.info(f"Redis service unavailable, using in-memory dict mode")

        # ChromaDB：优先连接独立服务，连不上则降级为本地嵌入式
        try:
            chroma = chromadb.HttpClient(host=chroma_host, port=chroma_port)
            chroma.heartbeat()
            self._chroma_mode = "server"
            logger.info(f"ChromaDB connected: {chroma_host}:{chroma_port}")
        except Exception:
            logger.info(f"ChromaDB service unavailable, using local embedded mode: {chroma_path}")
            chroma = chromadb.PersistentClient(
                path=chroma_path,
                settings=chromadb.Settings(anonymized_telemetry=False),
            )
            self._chroma_mode = "embedded"

        self._chroma_client = chroma

        # 历史记忆：存储历史对话片段
        self._history = chroma.get_or_create_collection("episodic")

    async def health_status(self) -> Dict[str, Any]:
        """Check the working-memory and episodic-memory backends."""
        if self._redis is None:
            redis_status = {"ok": False, "mode": "memory"}
        else:
            try:
                await asyncio.to_thread(self._redis.ping)
                redis_status = {"ok": True, "mode": "redis"}
            except Exception as ex:
                redis_status = {
                    "ok": False,
                    "mode": "redis",
                    "error": str(ex)[:200],
                }

        try:
            await asyncio.to_thread(self._chroma_client.heartbeat)
            chroma_status = {"ok": True, "mode": self._chroma_mode}
        except Exception as ex:
            chroma_status = {
                "ok": False,
                "mode": self._chroma_mode,
                "error": str(ex)[:200],
            }
        return {"redis": redis_status, "chroma": chroma_status}

    # ── 写入 ──────────────────────────────────────────────────────────────────

    async def add_message(
        self,
        user_id: str,
        conv_id: str,
        role:    MsgRole,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """将一条消息写入工作记忆，超阈值时自动压缩。"""
        user_id = self._safe_text(user_id)
        conv_id = self._safe_text(conv_id)
        clean_metadata = {
            self._safe_text(k): self._safe_metadata_value(v)
            for k, v in (metadata or {}).items()
        }
        msg = Message(role=role, content=self._safe_text(content), metadata=clean_metadata)
        key = self._wm_key(user_id, conv_id)

        msg_json = json.dumps({
            "role":      msg.role.value,
            "content":   msg.content,
            "ts":        msg.timestamp.isoformat(),
            "metadata":  msg.metadata,
        })
        if self._redis:
            self._redis.lpush(key, msg_json)
            self._redis.expire(key, 86400)
            if self._redis.llen(key) >= self.COMPRESS_AT:
                await self._compress(user_id, conv_id)
        else:
            if key not in self._memory_store:
                self._memory_store[key] = []
            self._memory_store[key].insert(0, msg_json)
            if len(self._memory_store[key]) >= self.COMPRESS_AT:
                await self._compress(user_id, conv_id)

    # ── 读取 ──────────────────────────────────────────────────────────────────

    async def get_context(self, user_id: str, conv_id: str, query: str = "") -> ConversationContext:
        """
        构建完整的上下文。

        query 用于从历史记忆中检索语义相关的历史片段。
        """
        user_id = self._safe_text(user_id)
        conv_id = self._safe_text(conv_id)
        query = self._safe_text(query)

        recent = await self._get_working_memory(user_id, conv_id)

        # 历史记忆（跨会话语义检索）
        history = await self._search_history(user_id, query or (recent[-1].content if recent else ""))

        # 会话摘要
        skey = self._summary_key(user_id, conv_id)
        if self._redis:
            summary = self._redis.get(skey) or ""
        else:
            summary = self._memory_store.get(skey, "")

        return ConversationContext(
            recent_messages=recent,
            relevant_history=history,
            summary=summary,
        )

    # ── 压缩（防止 context 爆炸）─────────────────────────────────────────────

    async def _compress(self, user_id: str, conv_id: str) -> None:
        """
        工作记忆压缩：
          1. 用 LLM 对旧消息生成摘要
          2. 摘要存 Redis（覆盖旧摘要）
          3. 旧消息存入历史记忆（ChromaDB）供跨会话检索
          4. 工作记忆只保留最近 5 条
        """
        messages = await self._get_working_memory(user_id, conv_id)
        if len(messages) < self.COMPRESS_AT:
            return

        to_compress = messages[:-5]   # 保留最近 5 条
        keep        = messages[-5:]

        # LLM 摘要
        text = self._safe_text("\n".join(f"{m.role.value}: {m.content}" for m in to_compress))
        prompt = self._safe_text(f"用 2-3 句话总结以下对话的关键信息：\n{text}")
        try:
            resp = await self._client.messages.create(
                model=self._model, max_tokens=256, temperature=0.0,
                messages=[{"role": "user", "content": prompt}],
            )
            summary = self._safe_text(resp.content[0].text).strip()
        except Exception:
            summary = f"对话包含 {len(to_compress)} 条消息（摘要生成失败）"

        # 存摘要
        skey = self._summary_key(user_id, conv_id)
        if self._redis:
            old_summary = self._redis.get(skey) or ""
            new_summary = self._safe_text(f"{old_summary}\n{summary}").strip()
            self._redis.setex(skey, 86400, new_summary)
        else:
            old_summary = self._memory_store.get(skey, "")
            new_summary = self._safe_text(f"{old_summary}\n{summary}").strip()
            self._memory_store[skey] = new_summary

        # 旧消息存入历史记忆
        await self._store_history(user_id, conv_id, text, summary)

        # 重置工作记忆为最近 5 条
        key = self._wm_key(user_id, conv_id)
        if self._redis:
            self._redis.delete(key)
            for m in reversed(keep):
                self._redis.lpush(key, json.dumps({
                    "role": m.role.value, "content": m.content,
                    "ts": m.timestamp.isoformat(), "metadata": m.metadata,
                }))
            self._redis.expire(key, 86400)
        else:
            keep_json = [json.dumps({
                "role": m.role.value, "content": m.content,
                "ts": m.timestamp.isoformat(), "metadata": m.metadata,
            }) for m in reversed(keep)]
            self._memory_store[key] = keep_json
        logger.info(f"Working memory compressed: {user_id}/{conv_id}, summary {len(summary)} chars")

    # ── 内部辅助 ──────────────────────────────────────────────────────────────

    async def _get_working_memory(self, user_id: str, conv_id: str) -> List[Message]:
        key  = self._wm_key(user_id, conv_id)
        msgs = []
        if self._redis:
            raws = self._redis.lrange(key, 0, self.WORKING_MAX - 1)
        else:
            raws = self._memory_store.get(key, [])[:self.WORKING_MAX]
        for raw in reversed(raws):
            d = json.loads(raw)
            msgs.append(Message(
                role=MsgRole(d["role"]),
                content=d["content"],
                timestamp=datetime.fromisoformat(d["ts"]),
                metadata=d.get("metadata", {}),
            ))
        return msgs

    async def _search_history(self, user_id: str, query: str) -> List[str]:
        """语义检索历史记忆（异步，ChromaDB query offloaded to thread pool）。"""
        query_text = self._safe_text(query).strip()
        if not query_text:
            return []
        try:
            def _query():
                return self._history.query(
                    query_texts=[query_text],
                    n_results=self.HISTORY_TOP_K,
                    where={"user_id": self._safe_text(user_id)},
                )

            results = await asyncio.to_thread(_query)
            docs = results["documents"][0] if results["documents"] else []
            return [self._safe_text(doc) for doc in docs if isinstance(doc, str) and doc.strip()]
        except Exception as ex:
            logger.warning(f"History memory search failed: {ex}")
            return []

    async def _store_history(self, user_id: str, conv_id: str, text: str, summary: str) -> None:
        """将压缩后的对话片段存入历史记忆（异步，ChromaDB write offloaded to thread pool）。"""
        try:
            user_id = self._safe_text(user_id)
            conv_id = self._safe_text(conv_id)
            text = self._safe_text(text)
            summary = self._safe_text(summary)
            doc_id = hashlib.md5(f"{user_id}{conv_id}{time.time()}".encode()).hexdigest()

            def _add():
                self._history.add(
                    ids=[doc_id],
                    documents=[summary],
                    metadatas=[{"user_id": user_id, "conv_id": conv_id,
                                "ts": datetime.now().isoformat(), "full_text": self._safe_text(text[:500])}],
                )

            await asyncio.to_thread(_add)
        except Exception as ex:
            logger.warning(f"Store history memory failed: {ex}")

    @staticmethod
    def _wm_key(user_id: str, conv_id: str) -> str:
        return f"wm:{user_id}:{conv_id}"

    @staticmethod
    def _summary_key(user_id: str, conv_id: str) -> str:
        return f"summary:{user_id}:{conv_id}"

    @staticmethod
    def _safe_text(value: Any) -> str:
        """转成 ChromaDB 可接受的普通 UTF-8 字符串。"""
        if value is None:
            return ""
        if not isinstance(value, str):
            value = str(value)
        return value.encode("utf-8", errors="ignore").decode("utf-8")

    @classmethod
    def _safe_metadata_value(cls, value: Any) -> Any:
        """递归清洗 metadata，避免 Redis/ChromaDB 后续读写遇到非法 UTF-8。"""
        if isinstance(value, str):
            return cls._safe_text(value)
        if isinstance(value, dict):
            return {cls._safe_text(k): cls._safe_metadata_value(v) for k, v in value.items()}
        if isinstance(value, list):
            return [cls._safe_metadata_value(v) for v in value]
        return value
