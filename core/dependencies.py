"""
Knowledge Hub — Centralized Dependency Injection Container

All service singletons are created and managed here. Modules import ``get_container()``
to access shared instances instead of creating their own duplicates.

Usage::

    from core.dependencies import get_container

    container = get_container()
    result = await container.ai_service.chat(message="hello")
"""

import logging
import os
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

# ── Sentinel ────────────────────────────────────────────────────────────────────
_CONTAINER: Optional["AppContainer"] = None


@dataclass
class AppContainer:
    """Holds all shared service instances. Created once at startup."""

    # LLM
    ai_service: Any = None          # AIService
    query_analyzer: Any = None      # QueryAnalyzer

    # Memory
    conversation_ctx: Any = None    # ConversationContextManager

    # Tool / Knowledge
    tool_registry: Any = None       # ToolRegistry
    knowledge_center: Any = None    # KnowledgeCenter

    # Monitoring / Evaluation
    monitor: Any = None             # PerformanceMonitor
    evaluator: Any = None           # EndToEndEvaluator

    # Config
    config: Dict[str, Any] = field(default_factory=dict)

    @property
    def is_ready(self) -> bool:
        return self.ai_service is not None


def get_container() -> AppContainer:
    """Return the global AppContainer singleton.

    Raises RuntimeError if called before :func:`init_container`.
    """
    global _CONTAINER
    if _CONTAINER is None:
        raise RuntimeError(
            "AppContainer not initialized — call init_container() during lifespan startup"
        )
    return _CONTAINER


async def init_container() -> AppContainer:
    """Initialize all services and populate the global container.

    Called once from the FastAPI lifespan. Returns the populated container.
    """
    global _CONTAINER

    from services.ai_service import AIService
    from core.query_analyzer import QueryAnalyzer
    from knowledge.knowledge_center import KnowledgeCenter
    from tools.tool_registry import ToolRegistry, Tool
    from memory.conversation_context import ConversationContextManager

    cfg = _anthropic_cfg()
    logger.info(f"Initializing container — model={cfg['model']} base_url={cfg.get('base_url', '(official)')}")

    # ── AI Service ──────────────────────────────────────────────────────────
    ai_svc = AIService(
        api_key=cfg["api_key"],
        base_url=cfg.get("base_url"),
        model=cfg["model"],
    )

    # ── Query Analyzer ──────────────────────────────────────────────────────
    analyzer = QueryAnalyzer(
        api_key=cfg["api_key"],
        base_url=cfg.get("base_url"),
        model=cfg["model"],
    )

    # ── Conversation Context (Redis + ChromaDB) ─────────────────────────────
    mem = ConversationContextManager(
        redis_url=os.getenv("REDIS_URL", "redis://redis:6379/0"),
        chroma_host=os.getenv("CHROMA_HOST", "chromadb"),
        chroma_port=int(os.getenv("CHROMA_PORT", "8000")),
        chroma_path=os.getenv("CHROMA_PERSIST_DIRECTORY", "/app/data/chroma"),
        api_key=cfg["api_key"],
        base_url=cfg.get("base_url"),
        model=cfg["model"],
    )

    # ── Tool Registry ───────────────────────────────────────────────────────
    tool_mgr = ToolRegistry(
        api_key=cfg["api_key"],
        base_url=cfg.get("base_url"),
        model=cfg["model"],
    )

    # ── Knowledge Center (ChromaDB RAG) ─────────────────────────────────────
    kb = KnowledgeCenter(
        chroma_host=os.getenv("CHROMA_HOST", "chromadb"),
        chroma_port=int(os.getenv("CHROMA_PORT", "8000")),
        chroma_path=os.getenv("CHROMA_PERSIST_DIRECTORY", "/app/data/chroma"),
    )
    logger.info(f"Knowledge base loaded: {kb.doc_count} document chunks")

    def knowledge_fallback(params: Dict[str, Any], context, error: str):
        query = params.get("query", "")
        return [{
            "title": "Knowledge base fallback",
            "content": f"Knowledge base temporarily unavailable for query: {query}",
            "score": 0.0,
            "fallback": True,
            "error": error,
        }]

    tool_mgr.register(Tool(
        name="knowledge_search",
        description="Search knowledge base (ChromaDB vector retrieval)",
        handler=kb.search_handler,
        schema={
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "top_k": {"type": "integer"},
            },
            "required": ["query"],
        },
        cache_ttl=300.0,
        supports_rerank=True,
        fallback=knowledge_fallback,
    ))

    # ── Assemble Container ──────────────────────────────────────────────────
    _CONTAINER = AppContainer(
        ai_service=ai_svc,
        query_analyzer=analyzer,
        conversation_ctx=mem,
        tool_registry=tool_mgr,
        knowledge_center=kb,
        config=cfg,
    )
    logger.info("AppContainer initialized")
    return _CONTAINER


async def shutdown_container() -> None:
    """Clean up resources held by the container."""
    global _CONTAINER
    if _CONTAINER is None:
        return

    container = _CONTAINER
    _CONTAINER = None

    # Shutdown services that hold external connections or models
    for attr_name in ("monitor",):
        svc = getattr(container, attr_name, None)
        if svc is not None and hasattr(svc, "stop"):
            try:
                await svc.stop()
            except Exception as ex:
                logger.warning(f"Error stopping {attr_name}: {ex}")

    logger.info("AppContainer shut down")


def _anthropic_cfg() -> Dict[str, Any]:
    """Parse Anthropic API configuration from environment."""
    key = os.getenv("ANTHROPIC_API_KEY", "")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY not set")
    cfg: Dict[str, Any] = {
        "api_key": key,
        "model": os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-20241022"),
    }
    base_url = os.getenv("ANTHROPIC_BASE_URL", "").strip()
    if base_url:
        cfg["base_url"] = base_url
    return cfg
