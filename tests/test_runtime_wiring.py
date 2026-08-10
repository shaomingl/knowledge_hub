"""Regression tests for application wiring that service-level tests do not cover."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest


def test_modular_routes_are_registered():
    from api.main import app

    paths = {route.path for route in app.routes}
    assert "/api/v1/workspaces" in paths
    assert "/api/v1/chat" in paths
    assert "/api/v1/chat/stream" in paths
    assert "/api/v1/search" in paths


@pytest.mark.asyncio
async def test_conversation_uses_ai_service_content(monkeypatch):
    from api import main

    class FakeMemory:
        async def get_context(self, user_id, conv_id, query=""):
            return SimpleNamespace(recent_messages=[], to_prompt_text=lambda: "")

        async def add_message(self, user_id, conv_id, role, content):
            return None

    class FakeAI:
        async def chat(self, message, context="", history=None):
            return SimpleNamespace(content="answer", latency_ms=12.5, success=True)

    container = SimpleNamespace(ai_service=FakeAI(), conversation_ctx=FakeMemory())
    monkeypatch.setattr(main, "_container", lambda: container)

    async def no_knowledge(message):
        return "", False

    monkeypatch.setattr(main, "_build_knowledge_context", no_knowledge)
    response = await main.conversation(
        main.ConversationRequest(message="question"),
        actor="test_user",
    )

    assert response.response == "answer"
    assert response.latency_ms == 12.5


def test_default_knowledge_import_does_not_write_empty_batch():
    from knowledge.knowledge_center import KnowledgeCenter

    center = KnowledgeCenter.__new__(KnowledgeCenter)
    center._collection = MagicMock()
    center._load_default_docs()

    center._collection.add.assert_not_called()
    center._collection.upsert.assert_called_once()
    assert len(center._collection.upsert.call_args.kwargs["ids"]) == 6


@pytest.mark.asyncio
async def test_root_api_access_requires_credentials(monkeypatch):
    from fastapi import HTTPException
    from routers._common import require_api_access

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("API_ACCESS_KEY", raising=False)
    with pytest.raises(HTTPException) as exc:
        await require_api_access(api_key=None, user_id=None)
    assert exc.value.status_code == 401

    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(HTTPException) as exc:
        await require_api_access(api_key=None, user_id="user1")
    assert exc.value.status_code == 503

    monkeypatch.setenv("API_ACCESS_KEY", "test-secret")
    assert await require_api_access("test-secret", "user1") == "user1"


@pytest.mark.asyncio
async def test_mongo_readiness_recovers_and_marks_ready():
    from routers._common import refresh_mongo_readiness

    db = MagicMock()
    db.command = AsyncMock(return_value={"ok": 1})
    state = SimpleNamespace(
        db=db,
        mongo_ready=False,
        mongo_indexes_ready=True,
        mongo_last_check=0.0,
    )
    app = SimpleNamespace(state=state)

    assert await refresh_mongo_readiness(app, force=True) is True
    assert state.mongo_ready is True
    db.command.assert_awaited_once_with("ping")


@pytest.mark.asyncio
async def test_readiness_reports_degraded_redis(monkeypatch):
    from api import main
    from routers import _common

    class HealthyComponent:
        async def health_status(self):
            return {"ok": True, "mode": "embedded"}

    class MemoryComponent:
        async def health_status(self):
            return {
                "redis": {"ok": False, "mode": "memory"},
                "chroma": {"ok": True, "mode": "embedded"},
            }

    container = SimpleNamespace(
        ai_service=object(),
        conversation_ctx=MemoryComponent(),
        knowledge_center=HealthyComponent(),
    )
    vector_repo = HealthyComponent()

    async def mongo_ready(*args, **kwargs):
        return True

    monkeypatch.setattr(main, "_container", lambda: container)
    monkeypatch.setattr(_common, "refresh_mongo_readiness", mongo_ready)
    monkeypatch.setattr(_common, "get_vector_repository", lambda: vector_repo)

    payload, ready = await main._readiness_payload(SimpleNamespace())

    assert ready is False
    assert payload["status"] == "not_ready"
    assert payload["components"]["redis"]["mode"] == "memory"


@pytest.mark.asyncio
async def test_vector_delete_errors_are_not_silenced():
    from repositories.vector_repository import VectorRepository

    repository = VectorRepository.__new__(VectorRepository)
    collection = MagicMock()
    collection.delete.side_effect = RuntimeError("delete failed")
    repository.get_or_create_collection = MagicMock(return_value=collection)

    with pytest.raises(RuntimeError, match="delete failed"):
        await repository.delete_by_document("ws1", "doc1")


def test_production_image_precaches_runtime_models():
    from pathlib import Path

    dockerfile = Path("Dockerfile").read_text(encoding="utf-8")
    assert "SentenceTransformer('${EMBEDDING_MODEL}')" in dockerfile
    assert "CrossEncoder('${RERANK_MODEL}')" in dockerfile
    assert "/root/.cache/huggingface" in dockerfile
