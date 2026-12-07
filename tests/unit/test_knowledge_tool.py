
import json
from datetime import date
from types import SimpleNamespace

import pytest

from mcp_server.tools import knowledge
from mcp_server.services.knowledge_retrieval_service import (
    KnowledgeAccessDeniedError,
)


class FakeMCP:
    """Minimal MCP server substitute for registering tools."""

    def __init__(self):
        self.handlers = {}

    def tool(self, annotations=None):
        def decorator(function):
            self.handlers[function.__name__] = function
            return function

        return decorator


@pytest.fixture
def setup_tool(monkeypatch):
    mcp = FakeMCP()
    identity = SimpleNamespace(user_id="USER-002")

    monkeypatch.setattr(
        knowledge,
        "get_trusted_identity",
        lambda: identity,
    )

    register_calls = []

    class FakeRetrievalService:
        def retrieve(self, identity, query, top_k, network_area_id=None):
            call = (identity, query, top_k)
            register_calls.append(
                call if network_area_id is None
                else (*call, network_area_id)
            )
            return []

    monkeypatch.setattr(
        knowledge,
        "KnowledgeRetrievalService",
        lambda **kwargs: FakeRetrievalService(),
    )

    monkeypatch.setattr(
        knowledge,
        "EmbeddingService",
        lambda: object(),
    )

    class FakeVectorStore:
        def __init__(self, path):
            self.path = path

        def initialize(self):
            pass

    monkeypatch.setattr(
        knowledge,
        "VectorStore",
        FakeVectorStore,
    )

    monkeypatch.setattr(
        knowledge,
        "load_dotenv",
        lambda: None,
    )

    knowledge.register_knowledge_tools(mcp)

    return mcp.handlers["search_knowledge"], register_calls, identity


def test_rejects_unauthenticated_request(setup_tool, monkeypatch):
    handler, _, _ = setup_tool

    def reject_identity():
        raise PermissionError("Sensitive authentication details")

    monkeypatch.setattr(
        knowledge,
        "get_trusted_identity",
        reject_identity,
    )

    result = json.loads(handler("connectivity troubleshooting"))

    assert result["error"] == "ACCESS_DENIED"
    assert "Sensitive authentication details" not in str(result)


@pytest.mark.parametrize("query", ["", " ", "\t"])
def test_rejects_empty_query(setup_tool, query):
    handler, calls, _ = setup_tool

    result = json.loads(handler(query))

    assert result["error"] == "INVALID_REQUEST"
    assert calls == []


@pytest.mark.parametrize("top_k", [0, -1, 11])
def test_rejects_invalid_top_k(setup_tool, top_k):
    handler, calls, _ = setup_tool

    result = json.loads(
        handler("connectivity troubleshooting", top_k)
    )

    assert result["error"] == "INVALID_REQUEST"
    assert calls == []


def test_returns_successful_empty_result(setup_tool):
    handler, calls, identity = setup_tool

    result = json.loads(
        handler("connectivity troubleshooting", 3)
    )

    assert result == {
        "status": "SUCCESS",
        "result_count": 0,
        "results": [],
    }

    assert len(calls) == 1
    assert calls[0] == (
        identity,
        "connectivity troubleshooting",
        3,
    )


def test_forwards_an_explicit_network_area_scope(setup_tool):
    handler, calls, identity = setup_tool

    result = json.loads(
        handler("private procedure", 3, "AREA-003")
    )

    assert result["status"] == "SUCCESS"
    assert calls == [
        (identity, "private procedure", 3, "AREA-003")
    ]


def test_returns_access_denied_when_user_has_no_knowledge_scope(
        setup_tool,
        monkeypatch,
):
    handler, _, _ = setup_tool

    class FakeRetrievalService:
        def retrieve(self, identity, query, top_k):
            raise KnowledgeAccessDeniedError("Sensitive policy details")

    monkeypatch.setattr(
        knowledge,
        "KnowledgeRetrievalService",
        lambda **kwargs: FakeRetrievalService(),
    )

    result = json.loads(handler("connectivity troubleshooting"))

    assert result["error"] == "ACCESS_DENIED"
    assert "Sensitive policy details" not in str(result)


def test_serializes_retrieved_evidence(setup_tool, monkeypatch):
    handler, _, _ = setup_tool

    chunk = SimpleNamespace(
        chunk_id="PROC-NET-001:2.0:1",
        document_id="PROC-NET-001",
        version="2.0",
        network_area_id="AREA-003",
        section_title="Troubleshooting steps",
        content="Check current network health.",
        effective_from=date(2026, 11, 1),
        effective_until=None,
    )

    scored_chunk = SimpleNamespace(
        chunk=chunk,
        similarity=0.876543,
    )

    class FakeRetrievalService:
        def retrieve(self, identity, query, top_k):
            return [scored_chunk]

    monkeypatch.setattr(
        knowledge,
        "KnowledgeRetrievalService",
        lambda **kwargs: FakeRetrievalService(),
    )

    result = json.loads(
        handler("network health")
    )

    assert result["status"] == "SUCCESS"
    assert result["result_count"] == 1
    assert result["results"][0] == {
        "chunk_id": "PROC-NET-001:2.0:1",
        "document_id": "PROC-NET-001",
        "version": "2.0",
        "network_area_id": "AREA-003",
        "section_title": "Troubleshooting steps",
        "content": "Check current network health.",
        "similarity": 0.8765,
        "effective_from": "2026-11-01",
        "effective_until": None,
    }


def test_returns_safe_retrieval_error(setup_tool, monkeypatch):
    handler, _, _ = setup_tool

    class FakeRetrievalService:
        def retrieve(self, identity, query, top_k):
            raise knowledge.KnowledgeRetrievalError(
                "Sensitive backend details"
            )

    monkeypatch.setattr(
        knowledge,
        "KnowledgeRetrievalService",
        lambda **kwargs: FakeRetrievalService(),
    )

    result = json.loads(handler("network health"))

    assert result["error"] == "KNOWLEDGE_RETRIEVAL_FAILED"
    assert "Sensitive backend details" not in str(result)


def test_does_not_expose_unexpected_internal_error(setup_tool, monkeypatch):
    handler, _, _ = setup_tool

    class FakeRetrievalService:
        def retrieve(self, identity, query, top_k):
            raise RuntimeError("Internal database credentials")

    monkeypatch.setattr(
        knowledge,
        "KnowledgeRetrievalService",
        lambda **kwargs: FakeRetrievalService(),
    )

    result = json.loads(handler("network health"))

    assert result["error"] == "INTERNAL_ERROR"
    assert "Internal database credentials" not in str(result)
