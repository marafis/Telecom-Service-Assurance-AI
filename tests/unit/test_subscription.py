
import json
import pytest
from unittest.mock import patch

from mcp import Client
from mcp_server.server import mcp


@pytest.mark.asyncio
async def test_get_existing_customer_subscriptions(authenticated_mcp_client):
    """Verify subscriptions for an authorized customer."""

    async with authenticated_mcp_client() as client:
        result = await client.call_tool(
            "get_subscriptions",
            {"customer_id": "CUST-001"},
        )

    response = json.loads(result.content[0].text)

    assert response["customer_id"] == "CUST-001"
    assert response["subscription_count"] == 2
    assert len(response["subscriptions"]) == 2

    service_types = {
        subscription["service_type"]
        for subscription in response["subscriptions"]
    }

    assert service_types == {"broadband", "mobile"}


@pytest.mark.asyncio
async def test_get_subscriptions_for_customer_without_subscriptions(
        authenticated_mcp_client,
):
    """Verify that an authorized customer with no subscriptions
    receives a successful empty result.
    """

    async with authenticated_mcp_client() as client:
        result = await client.call_tool(
            "get_subscriptions",
            {"customer_id": "CUST-010"},
        )

    response = json.loads(result.content[0].text)

    assert "error" not in response
    assert response["customer_id"] == "CUST-010"
    assert response["subscription_count"] == 0
    assert response["subscriptions"] == []

@pytest.mark.asyncio
async def test_unauthorized_customer_cannot_access_subscriptions(
        authenticated_mcp_client,
):
    """Verify unauthorized access is rejected before repository access."""

    with patch(
            "mcp_server.tools.subscription.get_subscriptions_by_customer_id"
    ) as mock_repository:

        async with authenticated_mcp_client() as client:
            result = await client.call_tool(
                "get_subscriptions",
                {"customer_id": "CUST-002"},
            )

        response = json.loads(result.content[0].text)

        assert response["error"] == "ACCESS_DENIED"
        assert "customer_id" not in response
        mock_repository.assert_not_called()


@pytest.mark.asyncio
async def test_missing_authentication_context_is_rejected():
    """Verify unauthenticated requests cannot access subscriptions."""

    with patch(
            "mcp_server.tools.subscription.get_subscriptions_by_customer_id"
    ) as mock_repository:

        async with Client(mcp) as client:
            result = await client.call_tool(
                "get_subscriptions",
                {"customer_id": "CUST-001"},
            )

        response = json.loads(result.content[0].text)

        assert response["error"] == "ACCESS_DENIED"
        mock_repository.assert_not_called()
