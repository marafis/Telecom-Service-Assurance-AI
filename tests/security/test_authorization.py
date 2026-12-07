
import pytest

from mcp_server.security.identity import TrustedIdentity
from mcp_server.security.policies import Operation, ResourceType
from mcp_server.security.authorization import authorize
from mcp_server.security.authorization_store import (
    InMemoryAuthorizationStore,
)


@pytest.fixture
def authorization_store():
    return InMemoryAuthorizationStore()


def create_identity(user_id: str) -> TrustedIdentity:
    return TrustedIdentity(
        user_id=user_id,
        issuer="https://identity.example.com",
        subject=f"subject-{user_id}",
    )


def test_support_agent_can_read_assigned_customer(authorization_store):
    decision = authorize(
        create_identity("USER-001"),
        Operation.READ_CUSTOMER,
        ResourceType.CUSTOMER,
        "CUST-001",
        authorization_store,
    )

    assert decision.allowed is True
    assert decision.reason == "AUTHORIZED"


def test_support_agent_cannot_read_unassigned_customer(authorization_store):
    decision = authorize(
        create_identity("USER-001"),
        Operation.READ_CUSTOMER,
        ResourceType.CUSTOMER,
        "CUST-002",
        authorization_store,
    )

    assert decision.allowed is False
    assert decision.reason == "RESOURCE_ACCESS_DENIED"


def test_network_engineer_can_read_assigned_network_area(authorization_store):
    decision = authorize(
        create_identity("USER-002"),
        Operation.READ_NETWORK_HEALTH,
        ResourceType.NETWORK_AREA,
        "AREA-003",
        authorization_store,
    )

    assert decision.allowed is True


def test_network_engineer_cannot_read_unassigned_network_area(
        authorization_store,
):
    decision = authorize(
        create_identity("USER-002"),
        Operation.READ_NETWORK_HEALTH,
        ResourceType.NETWORK_AREA,
        "AREA-004",
        authorization_store,
    )

    assert decision.allowed is False
    assert decision.reason == "RESOURCE_ACCESS_DENIED"


def test_network_engineer_can_read_assigned_incidents(authorization_store):
    decision = authorize(
        create_identity("USER-002"),
        Operation.READ_INCIDENTS,
        ResourceType.NETWORK_AREA,
        "AREA-003",
        authorization_store,
    )

    assert decision.allowed is True


def test_network_engineer_cannot_create_escalation(authorization_store):
    decision = authorize(
        create_identity("USER-002"),
        Operation.CREATE_ESCALATION,
        ResourceType.NETWORK_AREA,
        "AREA-003",
        authorization_store,
    )

    assert decision.allowed is False
    assert decision.reason == "OPERATION_NOT_PERMITTED"


def test_supervisor_can_read_any_network_area(authorization_store):
    decision = authorize(
        create_identity("USER-003"),
        Operation.READ_NETWORK_HEALTH,
        ResourceType.NETWORK_AREA,
        "AREA-001",
        authorization_store,
    )

    assert decision.allowed is True


def test_supervisor_can_read_incidents_in_any_network_area(
        authorization_store,
):
    decision = authorize(
        create_identity("USER-003"),
        Operation.READ_INCIDENTS,
        ResourceType.NETWORK_AREA,
        "AREA-003",
        authorization_store,
    )

    assert decision.allowed is True


def test_supervisor_cannot_read_customer_information(authorization_store):
    decision = authorize(
        create_identity("USER-003"),
        Operation.READ_CUSTOMER,
        ResourceType.CUSTOMER,
        "CUST-001",
        authorization_store,
    )

    assert decision.allowed is False
    assert decision.reason == "OPERATION_NOT_PERMITTED"


def test_unknown_user_is_denied(authorization_store):
    decision = authorize(
        create_identity("USER-999"),
        Operation.READ_NETWORK_HEALTH,
        ResourceType.NETWORK_AREA,
        "AREA-003",
        authorization_store,
    )

    assert decision.allowed is False
    assert decision.reason == "USER_ROLE_NOT_FOUND"

def test_network_engineer_can_read_knowledge_in_assigned_area(
        authorization_store,
):
    decision = authorize(
        create_identity("USER-002"),
        Operation.READ_KNOWLEDGE,
        ResourceType.NETWORK_AREA,
        "AREA-003",
        authorization_store,
    )

    assert decision.allowed is True
    assert decision.reason == "AUTHORIZED"


def test_network_engineer_cannot_read_knowledge_in_unassigned_area(
        authorization_store,
):
    decision = authorize(
        create_identity("USER-002"),
        Operation.READ_KNOWLEDGE,
        ResourceType.NETWORK_AREA,
        "AREA-001",
        authorization_store,
    )

    assert decision.allowed is False
    assert decision.reason == "RESOURCE_ACCESS_DENIED"


def test_supervisor_can_read_knowledge_in_any_area(
        authorization_store,
):
    decision = authorize(
        create_identity("USER-003"),
        Operation.READ_KNOWLEDGE,
        ResourceType.NETWORK_AREA,
        "AREA-001",
        authorization_store,
    )

    assert decision.allowed is True
    assert decision.reason == "AUTHORIZED"


def test_support_agent_cannot_read_network_knowledge(
        authorization_store,
):
    decision = authorize(
        create_identity("USER-001"),
        Operation.READ_KNOWLEDGE,
        ResourceType.NETWORK_AREA,
        "AREA-001",
        authorization_store,
    )

    assert decision.allowed is False
    assert decision.reason == "OPERATION_NOT_PERMITTED"

def test_existing_network_area_is_valid(authorization_store):
    assert authorization_store.resource_exists(
        ResourceType.NETWORK_AREA,
        "AREA-001",
    ) is True


def test_unknown_network_area_is_invalid(authorization_store):
    assert authorization_store.resource_exists(
        ResourceType.NETWORK_AREA,
        "AREA-999",
    ) is False


def test_existing_customer_is_valid(authorization_store):
    assert authorization_store.resource_exists(
        ResourceType.CUSTOMER,
        "CUST-001",
    ) is True


def test_unknown_customer_is_invalid(authorization_store):
    assert authorization_store.resource_exists(
        ResourceType.CUSTOMER,
        "CUST-999",
    ) is False