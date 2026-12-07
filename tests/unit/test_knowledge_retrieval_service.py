
from datetime import date
from unittest.mock import MagicMock

import pytest

from mcp_server.services.knowledge_retrieval_service import (
    KnowledgeAccessDeniedError,
    KnowledgeRetrievalError,
    KnowledgeRetrievalService,
)
from mcp_server.security.identity import TrustedIdentity


AS_OF = date(2026, 12, 7)


@pytest.fixture
def identity():
    return TrustedIdentity(
        user_id="USER-002",
        issuer="https://tsa-identity.local",
        subject="human-user-002",
    )


@pytest.fixture
def embedding_service():
    return MagicMock()


@pytest.fixture
def vector_store():
    return MagicMock()


@pytest.fixture
def authorization_store():
    return MagicMock()


@pytest.fixture
def network_area_provider():
    return MagicMock(return_value=[
        {"network_area_id": "AREA-001"},
        {"network_area_id": "AREA-002"},
        {"network_area_id": "AREA-003"},
    ])


@pytest.fixture
def service(
        embedding_service,
        vector_store,
        authorization_store,
        network_area_provider,
):
    return KnowledgeRetrievalService(
        embedding_service=embedding_service,
        vector_store=vector_store,
        authorization_store=authorization_store,
        network_area_provider=network_area_provider,
    )


def test_retrieves_knowledge_from_authorized_areas(
        service,
        identity,
        embedding_service,
        vector_store,
        authorization_store,
):
    from mcp_server.security.authorization import AuthorizationDecision


    # Use the real authorization implementation and role policies.
    # The authorization store must return the actual enum value.
    from mcp_server.security.policies import UserRole

    authorization_store.get_user_role.return_value = (
        UserRole.NETWORK_OPERATIONS_ENGINEER
    )

    authorization_store.resource_exists.return_value = True

    authorization_store.has_resource_access.side_effect = (
        lambda user_id, resource_type, resource_id:
        resource_id == "AREA-003"
    )

    embedding_service.embed_query.return_value = [0.1] * 768

    expected_results = []
    vector_store.search.return_value = expected_results

    results = service.retrieve(
        identity=identity,
        query="Mobile connectivity troubleshooting",
        top_k=3,
        as_of=AS_OF,
    )

    assert results == expected_results

    embedding_service.embed_query.assert_called_once_with(
        "Mobile connectivity troubleshooting"
    )

    vector_store.search.assert_called_once_with(
        query_embedding=[0.1] * 768,
        allowed_network_area_ids={"AREA-003"},
        top_k=3,
        as_of=AS_OF,
    )


def test_denies_user_with_no_knowledge_access(
        service,
        identity,
        embedding_service,
        vector_store,
        authorization_store,
):
    from mcp_server.security.policies import UserRole

    authorization_store.get_user_role.return_value = (
        UserRole.CUSTOMER_SUPPORT_AGENT
    )

    authorization_store.resource_exists.return_value = True

    with pytest.raises(KnowledgeAccessDeniedError):
        service.retrieve(
            identity=identity,
            query="Connectivity troubleshooting",
            as_of=AS_OF,
        )

    embedding_service.embed_query.assert_not_called()
    vector_store.search.assert_not_called()


def test_denies_requested_network_area_before_embedding_when_unassigned(
        service,
        identity,
        embedding_service,
        vector_store,
        authorization_store,
):
    from mcp_server.security.policies import UserRole

    authorization_store.get_user_role.return_value = (
        UserRole.NETWORK_OPERATIONS_ENGINEER
    )
    authorization_store.resource_exists.return_value = True
    authorization_store.has_resource_access.side_effect = (
        lambda user_id, resource_type, resource_id:
        resource_id == "AREA-003"
    )

    with pytest.raises(KnowledgeAccessDeniedError):
        service.retrieve(
            identity=identity,
            query="Private core routing procedure",
            network_area_id="AREA-001",
            as_of=AS_OF,
        )

    embedding_service.embed_query.assert_not_called()
    vector_store.search.assert_not_called()


def test_requested_authorized_network_area_limits_vector_search(
        service,
        identity,
        embedding_service,
        vector_store,
        authorization_store,
):
    from mcp_server.security.policies import UserRole

    authorization_store.get_user_role.return_value = (
        UserRole.NETWORK_OPERATIONS_ENGINEER
    )
    authorization_store.resource_exists.return_value = True
    authorization_store.has_resource_access.return_value = True
    embedding_service.embed_query.return_value = [0.1] * 768
    vector_store.search.return_value = []

    service.retrieve(
        identity=identity,
        query="Connectivity troubleshooting",
        network_area_id="AREA-003",
        as_of=AS_OF,
    )

    vector_store.search.assert_called_once_with(
        query_embedding=[0.1] * 768,
        allowed_network_area_ids={"AREA-003"},
        top_k=5,
        as_of=AS_OF,
    )


def test_fails_closed_when_authorization_store_is_unavailable(
        service,
        identity,
        embedding_service,
        vector_store,
        authorization_store,
):
    from mcp_server.security.policies import UserRole

    authorization_store.get_user_role.return_value = (
        UserRole.NETWORK_OPERATIONS_ENGINEER
    )

    authorization_store.resource_exists.side_effect = (
        RuntimeError("Authorization database unavailable")
    )

    with pytest.raises(
            KnowledgeRetrievalError,
            match="authorization is unavailable",
    ):
        service.retrieve(
            identity=identity,
            query="Connectivity troubleshooting",
            as_of=AS_OF,
        )

    embedding_service.embed_query.assert_not_called()
    vector_store.search.assert_not_called()


def test_fails_closed_when_network_area_discovery_fails(
        embedding_service,
        vector_store,
        authorization_store,
        identity,
):
    def failing_provider():
        raise RuntimeError("Network repository unavailable")

    service = KnowledgeRetrievalService(
        embedding_service=embedding_service,
        vector_store=vector_store,
        authorization_store=authorization_store,
        network_area_provider=failing_provider,
    )

    with pytest.raises(
            KnowledgeRetrievalError,
            match="Unable to establish knowledge access scope",
    ):
        service.retrieve(
            identity=identity,
            query="Connectivity troubleshooting",
            as_of=AS_OF,
        )

    embedding_service.embed_query.assert_not_called()
    vector_store.search.assert_not_called()


def test_rejects_empty_query(service, identity):
    with pytest.raises(ValueError, match="cannot be empty"):
        service.retrieve(
            identity=identity,
            query="   ",
            as_of=AS_OF,
        )


def test_rejects_invalid_top_k(service, identity):
    with pytest.raises(ValueError, match="greater than zero"):
        service.retrieve(
            identity=identity,
            query="Connectivity troubleshooting",
            top_k=0,
            as_of=AS_OF,
        )


def test_wraps_embedding_failure(
        service,
        identity,
        embedding_service,
        vector_store,
        authorization_store,
):
    from mcp_server.security.policies import UserRole

    authorization_store.get_user_role.return_value = (
        UserRole.OPERATIONS_SUPERVISOR
    )
    authorization_store.resource_exists.return_value = True

    embedding_service.embed_query.side_effect = RuntimeError(
        "Vertex AI unavailable"
    )

    with pytest.raises(
            KnowledgeRetrievalError,
            match="query embedding failed",
    ):
        service.retrieve(
            identity=identity,
            query="Connectivity troubleshooting",
            as_of=AS_OF,
        )

    vector_store.search.assert_not_called()


def test_wraps_vector_store_failure(
        service,
        identity,
        embedding_service,
        vector_store,
        authorization_store,
):
    from mcp_server.security.policies import UserRole

    authorization_store.get_user_role.return_value = (
        UserRole.OPERATIONS_SUPERVISOR
    )
    authorization_store.resource_exists.return_value = True

    embedding_service.embed_query.return_value = [0.1] * 768

    vector_store.search.side_effect = RuntimeError(
        "SQLite unavailable"
    )

    with pytest.raises(
            KnowledgeRetrievalError,
            match="Knowledge retrieval failed",
    ):
        service.retrieve(
            identity=identity,
            query="Connectivity troubleshooting",
            as_of=AS_OF,
        )


def test_rejects_invalid_network_area_repository_response(
        embedding_service,
        vector_store,
        authorization_store,
        identity,
):
    service = KnowledgeRetrievalService(
        embedding_service=embedding_service,
        vector_store=vector_store,
        authorization_store=authorization_store,
        network_area_provider=lambda: [
            {"network_area_id": "AREA-001"},
            {},
        ],
    )

    with pytest.raises(
            KnowledgeRetrievalError,
            match="Invalid network-area repository response",
    ):
        service.retrieve(
            identity=identity,
            query="Connectivity troubleshooting",
            as_of=AS_OF,
        )

    embedding_service.embed_query.assert_not_called()
    vector_store.search.assert_not_called()
