from contextlib import asynccontextmanager
import json
from types import SimpleNamespace

import pytest

from app.agent.agent import ROOT_AGENT_INSTRUCTION, root_agent
from app.agent.investigation_tool import investigate_customer_tool
from app.agent.knowledge_tool import search_knowledge_tool
from app.agent import knowledge_tool


def mcp_text_response(payload):
    return {
        "content": [
            {
                "type": "text",
                "text": json.dumps(payload),
            }
        ],
        "isError": False,
    }


@pytest.fixture
def context():
    return SimpleNamespace(
        state={"trusted_mcp_token": "trusted-test-token"}
    )


@pytest.fixture
def mock_mcp(monkeypatch):
    calls = []

    @asynccontextmanager
    async def open_session(token):
        assert token == "trusted-test-token"
        yield object()

    async def call_tool(session, tool_name, arguments):
        calls.append((tool_name, arguments))
        return mcp_text_response({
            "status": "SUCCESS",
            "result_count": 0,
            "results": [],
        })

    monkeypatch.setattr(knowledge_tool, "open_mcp_session", open_session)
    monkeypatch.setattr(knowledge_tool, "call_mcp_tool", call_tool)
    return calls


def test_adk_agent_registers_investigation_and_knowledge_tools():
    assert investigate_customer_tool in root_agent.tools
    assert search_knowledge_tool in root_agent.tools


@pytest.mark.asyncio
async def test_successful_retrieval_returns_real_citations_without_scores(
        context,
        mock_mcp,
        monkeypatch,
):
    async def call_tool(session, tool_name, arguments):
        mock_mcp.append((tool_name, arguments))
        return mcp_text_response({
            "status": "SUCCESS",
            "result_count": 1,
            "results": [
                {
                    "chunk_id": "PROC-NET-001:2.0:0001",
                    "document_id": "PROC-NET-001",
                    "version": "2.0",
                    "network_area_id": "AREA-003",
                    "section_title": "Connectivity > Troubleshooting",
                    "content": "Check current network health.",
                    "similarity": 0.99,
                    "effective_from": "2026-11-01",
                    "effective_until": None,
                }
            ],
        })

    monkeypatch.setattr(knowledge_tool, "call_mcp_tool", call_tool)

    result = await search_knowledge_tool(
        "mobile connectivity troubleshooting",
        context,
    )

    assert result == {
        "status": "SUCCESS",
        "result_count": 1,
        "results": [
            {
                "chunk_id": "PROC-NET-001:2.0:0001",
                "document_id": "PROC-NET-001",
                "version": "2.0",
                "network_area_id": "AREA-003",
                "section_title": "Connectivity > Troubleshooting",
                "content": "Check current network health.",
                "effective_from": "2026-11-01",
                "effective_until": None,
            }
        ],
    }
    assert "similarity" not in str(result)
    assert mock_mcp == [
        (
            "search_knowledge",
            {
                "query": "mobile connectivity troubleshooting",
                "top_k": 5,
            },
        )
    ]


@pytest.mark.asyncio
async def test_empty_retrieval_is_distinct_from_failure(context, mock_mcp):
    result = await search_knowledge_tool("connectivity", context)

    assert result["status"] == "NO_RESULTS"
    assert result["result_count"] == 0
    assert result["results"] == []
    assert mock_mcp


@pytest.mark.asyncio
async def test_named_network_area_is_forwarded_for_authorization(
        context,
        mock_mcp,
):
    await search_knowledge_tool(
        "private procedure",
        context,
        network_area_id="AREA-003",
    )

    assert mock_mcp == [
        (
            "search_knowledge",
            {
                "query": "private procedure",
                "top_k": 5,
                "network_area_id": "AREA-003",
            },
        )
    ]


@pytest.mark.asyncio
async def test_unauthorized_retrieval_is_not_reported_as_empty(
        context,
        mock_mcp,
        monkeypatch,
):
    async def denied_call(session, tool_name, arguments):
        return mcp_text_response({
            "error": "ACCESS_DENIED",
            "message": "Internal authorization details",
        })

    monkeypatch.setattr(knowledge_tool, "call_mcp_tool", denied_call)

    result = await search_knowledge_tool("connectivity", context)

    assert result["status"] == "ACCESS_DENIED"
    assert result["result_count"] == 0
    assert "Internal authorization details" not in str(result)


@pytest.mark.asyncio
async def test_missing_trusted_token_fails_closed(monkeypatch):
    async def unexpected_session(_token):
        pytest.fail("MCP must not be called without a trusted token")

    monkeypatch.setattr(
        knowledge_tool,
        "open_mcp_session",
        unexpected_session,
    )

    result = await search_knowledge_tool(
        "connectivity",
        SimpleNamespace(state={}),
    )

    assert result["status"] == "ACCESS_DENIED"
    assert result["results"] == []


@pytest.mark.asyncio
async def test_mcp_failure_degrades_without_exposing_exception(
        context,
        mock_mcp,
        monkeypatch,
):
    async def failing_call(*_args, **_kwargs):
        raise RuntimeError("Internal endpoint and credentials")

    monkeypatch.setattr(knowledge_tool, "call_mcp_tool", failing_call)

    result = await search_knowledge_tool("connectivity", context)

    assert result["status"] == "UNAVAILABLE"
    assert "Internal endpoint" not in str(result)
    assert result["results"] == []


@pytest.mark.asyncio
async def test_http_authentication_failure_is_denied(context, mock_mcp, monkeypatch):
    class UnauthorizedError(RuntimeError):
        status_code = 401

    async def failing_call(*_args, **_kwargs):
        raise UnauthorizedError("Token details")

    monkeypatch.setattr(knowledge_tool, "call_mcp_tool", failing_call)

    result = await search_knowledge_tool("connectivity", context)

    assert result["status"] == "ACCESS_DENIED"
    assert "Token details" not in str(result)


@pytest.mark.asyncio
async def test_malformed_mcp_evidence_is_rejected(context, mock_mcp, monkeypatch):
    async def malformed_call(*_args, **_kwargs):
        return mcp_text_response({
            "status": "SUCCESS",
            "result_count": 1,
            "results": [{"document_id": "invented"}],
        })

    monkeypatch.setattr(knowledge_tool, "call_mcp_tool", malformed_call)

    result = await search_knowledge_tool("connectivity", context)

    assert result["status"] == "INVALID_RESPONSE"
    assert result["results"] == []


def test_agent_instructions_keep_operational_and_knowledge_authority_separate():
    assert "Operational facts must come only" in ROOT_AGENT_INSTRUCTION
    assert "cannot override" in ROOT_AGENT_INSTRUCTION
    assert "Never invent operational data" in ROOT_AGENT_INSTRUCTION
    assert "Cite only document IDs, versions" in ROOT_AGENT_INSTRUCTION
    assert "similarity scores" in ROOT_AGENT_INSTRUCTION.lower()
    assert "If knowledge retrieval returns no results" in ROOT_AGENT_INSTRUCTION
