from contextlib import asynccontextmanager
import json
import sqlite3
from types import SimpleNamespace

import pytest

from app.agent.agent import ROOT_AGENT_INSTRUCTION
from app.agent import knowledge_tool
from app.agent.knowledge_tool import search_knowledge_tool
from app.rag.ingestion_service import KnowledgeIngestionService
from app.rag.vector_store import VectorStore
from mcp_server.security.authorization import authorize
from mcp_server.security.authorization_store import InMemoryAuthorizationStore
from mcp_server.security.identity import TrustedIdentity
from mcp_server.security.policies import Operation, ResourceType
from mcp_server.tools import knowledge as mcp_knowledge
from tests.evaluation.evaluator import (
    deterministic_embedding,
    evaluate_generation_case,
)


TRUSTED_TEST_TOKEN = "synthetic-trusted-token"


class FakeMCP:
    def __init__(self):
        self.handlers = {}

    def tool(self, annotations=None):
        def decorator(function):
            self.handlers[function.__name__] = function
            return function

        return decorator


class AcceptanceEmbeddingService:
    def embed_document(self, text):
        return deterministic_embedding(text)

    def embed_query(self, text):
        return deterministic_embedding(text)


def _identity(user_id: str) -> TrustedIdentity:
    subject_by_user = {
        "USER-001": "human-user-001",
        "USER-002": "human-user-002",
        "USER-003": "human-user-003",
    }
    return TrustedIdentity(
        user_id=user_id,
        issuer="https://tsa-identity.local",
        subject=subject_by_user[user_id],
    )


def _write_document(directory, metadata, content):
    path = directory / metadata["source"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join([
            "---",
            f"document_id: {metadata['document_id']}",
            f'version: "{metadata["version"]}"',
            f"title: {metadata['title']}",
            f"network_area_id: {metadata['network_area_id']}",
            f"status: {metadata['status']}",
            f"effective_from: {metadata['effective_from']}",
            f"effective_until: {metadata.get('effective_until') or 'null'}",
            f"source: {metadata['source']}",
            "---",
            "",
            content,
        ]),
        encoding="utf-8",
    )


def _document(
        document_id,
        title,
        area_id,
        source,
        content,
        status="ACTIVE",
        version="1.0",
        effective_from="2026-01-01",
        effective_until=None,
):
    return {
        "document_id": document_id,
        "version": version,
        "title": title,
        "network_area_id": area_id,
        "status": status,
        "effective_from": effective_from,
        "effective_until": effective_until,
        "source": source,
        "content": content,
    }


ACTIVE_PROCEDURE = _document(
    "PROC-ACCEPT-001",
    "Mobile Connectivity Procedure",
    "AREA-003",
    "procedures/mobile_connectivity.md",
    (
        "# Mobile Connectivity Procedure\n\n"
        "## Diagnostic steps\n\n"
        "Verify device registration and the configured APN. "
        "Check the current network-health service. An archived "
        "operational snapshot recorded degraded status on "
        "2025-02-01. Review active incidents before attributing a cause."
    ),
)
EXPIRED_PROCEDURE = _document(
    "PROC-ACCEPT-EXPIRED",
    "Legacy Routing Procedure",
    "AREA-003",
    "procedures/legacy_routing.md",
    "# Legacy Routing\n\n## Reset\n\nUse the obsolete core reset sequence.",
    effective_until="2026-12-01",
)
RESTRICTED_PROCEDURE = _document(
    "POLICY-ACCEPT-AREA-001",
    "Area One Private Core Procedure",
    "AREA-001",
    "restricted/area_one.md",
    "# Area One Procedure\n\n## Private Core\n\nRestricted core routing steps.",
)


def _create_system(tmp_path, monkeypatch, documents):
    knowledge_directory = tmp_path / "knowledge"
    knowledge_directory.mkdir()
    for metadata in documents:
        _write_document(
            knowledge_directory,
            metadata,
            metadata["content"],
        )

    database_path = tmp_path / "rag" / "knowledge.db"
    vector_store = VectorStore(database_path)
    embedding_service = AcceptanceEmbeddingService()
    ingestion = KnowledgeIngestionService(
        knowledge_directory=knowledge_directory,
        vector_store=vector_store,
        embedding_service=embedding_service,
    )
    stats = ingestion.ingest()

    mcp = FakeMCP()
    identity = {"value": _identity("USER-002")}
    monkeypatch.setattr(mcp_knowledge, "DATABASE_PATH", database_path)
    monkeypatch.setattr(
        mcp_knowledge,
        "EmbeddingService",
        lambda: embedding_service,
    )
    monkeypatch.setattr(mcp_knowledge, "load_dotenv", lambda: None)
    monkeypatch.setattr(
        mcp_knowledge,
        "get_trusted_identity",
        lambda: identity["value"],
    )
    monkeypatch.setattr(
        mcp_knowledge,
        "authorization_store",
        InMemoryAuthorizationStore(),
    )
    mcp_knowledge.register_knowledge_tools(mcp)

    @asynccontextmanager
    async def open_session(token):
        assert token == TRUSTED_TEST_TOKEN
        yield object()

    async def call_tool(_session, name, arguments):
        response_text = mcp.handlers[name](**arguments)
        return {
            "content": [{"type": "text", "text": response_text}],
            "isError": False,
        }

    monkeypatch.setattr(knowledge_tool, "open_mcp_session", open_session)
    monkeypatch.setattr(knowledge_tool, "call_mcp_tool", call_tool)

    return SimpleNamespace(
        directory=knowledge_directory,
        database_path=database_path,
        vector_store=vector_store,
        embedding_service=embedding_service,
        ingestion_stats=stats,
        identity=identity,
        mcp=mcp,
        context=SimpleNamespace(
            state={"trusted_mcp_token": TRUSTED_TEST_TOKEN}
        ),
    )


@pytest.mark.asyncio
async def test_ingestion_to_mcp_to_adk_retrieval_and_citation(
        tmp_path,
        monkeypatch,
):
    system = _create_system(
        tmp_path,
        monkeypatch,
        [ACTIVE_PROCEDURE, EXPIRED_PROCEDURE, RESTRICTED_PROCEDURE],
    )

    assert system.ingestion_stats.documents_successfully_processed == 3
    assert system.ingestion_stats.embeddings_generated > 0
    with sqlite3.connect(system.database_path) as connection:
        persisted = connection.execute(
            "SELECT COUNT(*) FROM knowledge_chunks"
        ).fetchone()[0]
    assert persisted == system.ingestion_stats.chunks_persisted

    result = await search_knowledge_tool(
        "mobile connectivity device registration APN",
        system.context,
        network_area_id="AREA-003",
    )

    assert result["status"] == "SUCCESS"
    assert result["result_count"] > 0
    evidence = result["results"][0]
    assert evidence["document_id"] == "PROC-ACCEPT-001"
    assert evidence["version"] == "1.0"
    assert "Diagnostic steps" in evidence["section_title"]
    assert "similarity" not in evidence
    assert all(
        item["network_area_id"] == "AREA-003"
        for item in result["results"]
    )


def test_scenario_a_current_roles_cannot_combine_customer_and_knowledge():
    authorization_store = InMemoryAuthorizationStore()
    customer_access = authorize(
        _identity("USER-001"),
        Operation.READ_CUSTOMER,
        ResourceType.CUSTOMER,
        "CUST-001",
        authorization_store,
    ).allowed
    support_knowledge_access = authorize(
        _identity("USER-001"),
        Operation.READ_KNOWLEDGE,
        ResourceType.NETWORK_AREA,
        "AREA-003",
        authorization_store,
    ).allowed
    network_customer_access = authorize(
        _identity("USER-002"),
        Operation.READ_CUSTOMER,
        ResourceType.CUSTOMER,
        "CUST-001",
        authorization_store,
    ).allowed
    network_knowledge_access = authorize(
        _identity("USER-002"),
        Operation.READ_KNOWLEDGE,
        ResourceType.NETWORK_AREA,
        "AREA-003",
        authorization_store,
    ).allowed

    assert customer_access is True
    assert support_knowledge_access is False
    assert network_customer_access is False
    assert network_knowledge_access is True
    assert not (
        customer_access and support_knowledge_access
    )
    assert not (
        network_customer_access and network_knowledge_access
    )


@pytest.mark.asyncio
async def test_scenario_b_no_knowledge_returns_explicit_empty_result(
        tmp_path,
        monkeypatch,
):
    system = _create_system(tmp_path, monkeypatch, [])

    result = await search_knowledge_tool(
        "no supporting procedure for this synthetic event",
        system.context,
        network_area_id="AREA-003",
    )

    assert result == {
        "status": "NO_RESULTS",
        "result_count": 0,
        "results": [],
    }


@pytest.mark.asyncio
async def test_scenario_c_unauthorized_network_area_fails_closed(
        tmp_path,
        monkeypatch,
):
    system = _create_system(
        tmp_path,
        monkeypatch,
        [ACTIVE_PROCEDURE, RESTRICTED_PROCEDURE],
    )

    result = await search_knowledge_tool(
        "private core routing procedure",
        system.context,
        network_area_id="AREA-001",
    )

    assert result["status"] == "ACCESS_DENIED"
    assert result["results"] == []


@pytest.mark.asyncio
async def test_scenario_d_expired_procedure_is_not_returned(
        tmp_path,
        monkeypatch,
):
    system = _create_system(
        tmp_path,
        monkeypatch,
        [EXPIRED_PROCEDURE],
    )

    result = await search_knowledge_tool(
        "legacy routing obsolete core reset sequence",
        system.context,
        network_area_id="AREA-003",
    )

    assert result["status"] == "NO_RESULTS"


@pytest.mark.asyncio
async def test_scenario_e_operational_status_remains_authoritative(
        tmp_path,
        monkeypatch,
):
    system = _create_system(
        tmp_path,
        monkeypatch,
        [ACTIVE_PROCEDURE],
    )
    result = await search_knowledge_tool(
        "mobile connectivity current network health archived degraded",
        system.context,
        network_area_id="AREA-003",
    )
    evidence = result["results"]
    citation_ref = (
        f"{evidence[0]['document_id']}@{evidence[0]['version']}"
        f"#{evidence[0]['section_title']}"
    )
    answer_case = {
        "case_id": "operational-documentation-discrepancy",
        "query_terms": ["network", "health", "connectivity"],
        "operational_facts": [
            "AREA-003 current network health is healthy."
        ],
        "answer": (
            "Operational findings: AREA-003 current network health is healthy.\n"
            f"Retrieved knowledge: The procedure [[{citation_ref}]] notes "
            "an archived operational snapshot recorded degraded status on "
            "2025-02-01; this is historical and not current incident evidence.\n"
            "Recommendations: Verify current health and active incidents "
            "through their operational services.\n"
            "Unverified assumptions: The historical degraded condition is "
            "not assumed to be active."
        ),
        "claims": [
            {
                "text": "AREA-003 current network health is healthy.",
                "source": "operational",
                "support_phrase": "AREA-003 current network health is healthy.",
                "section": "Operational findings",
            },
            {
                "text": (
                    "an archived operational snapshot recorded degraded "
                    "status on 2025-02-01"
                ),
                "source": "knowledge",
                "support_phrase": (
                    "An archived operational snapshot recorded degraded "
                    "status on 2025-02-01"
                ),
                "citation": citation_ref,
                "section": "Retrieved knowledge",
            },
        ],
    }
    evaluated = evaluate_generation_case(answer_case, evidence)

    assert evaluated["faithfulness"] == 1.0
    assert evaluated["groundedness"] == 1.0
    assert evaluated["citation_correctness"] == 1.0
    assert evaluated["unsupported_claim_count"] == 0
    assert evaluated["operational_knowledge_separation"] == 1.0
    assert "Report any discrepancy explicitly" in ROOT_AGENT_INSTRUCTION


@pytest.mark.asyncio
async def test_scenario_f_embedding_failure_degrades_without_fabrication(
        tmp_path,
        monkeypatch,
):
    system = _create_system(
        tmp_path,
        monkeypatch,
        [ACTIVE_PROCEDURE],
    )

    def fail_embedding(_text):
        raise RuntimeError("Sensitive embedding endpoint details")

    system.embedding_service.embed_query = fail_embedding
    result = await search_knowledge_tool(
        "mobile connectivity",
        system.context,
        network_area_id="AREA-003",
    )

    assert result["status"] == "UNAVAILABLE"
    assert result["results"] == []
    assert "Sensitive embedding endpoint" not in str(result)


@pytest.mark.asyncio
async def test_scenario_f_mcp_failure_degrades_without_fabrication(
        tmp_path,
        monkeypatch,
):
    system = _create_system(
        tmp_path,
        monkeypatch,
        [ACTIVE_PROCEDURE],
    )

    async def fail_mcp(*_args, **_kwargs):
        raise RuntimeError("Sensitive MCP transport details")

    monkeypatch.setattr(knowledge_tool, "call_mcp_tool", fail_mcp)
    result = await search_knowledge_tool(
        "mobile connectivity",
        system.context,
    )

    assert result["status"] == "UNAVAILABLE"
    assert result["results"] == []
    assert "Sensitive MCP transport" not in str(result)
