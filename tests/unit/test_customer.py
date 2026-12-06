
import json
import pytest
from unittest.mock import patch


@pytest.mark.asyncio
async def test_get_existing_customer(authenticated_mcp_client):

    async with authenticated_mcp_client() as client:
        result = await client.call_tool(
            "get_customer",
            {"customer_id": "CUST-001"},
        )

    response = json.loads(result.content[0].text)

    assert response["customer_id"] == "CUST-001"
    assert response["name"] == "Alex Morgan"


@pytest.mark.asyncio
async def test_get_non_existing_customer(authenticated_mcp_client):

    async with authenticated_mcp_client() as client:
        result = await client.call_tool(
            "get_customer",
            {"customer_id": "CUST-999"},
        )

    response = json.loads(result.content[0].text)

    assert response["error"] == "ACCESS_DENIED"


@pytest.mark.asyncio
async def test_unauthorized_customer_access_does_not_call_repository(
        authenticated_mcp_client,
):

    with patch(
            "mcp_server.tools.customer.get_customer_by_id"
    ) as mock_repository:

        async with authenticated_mcp_client() as client:
            result = await client.call_tool(
                "get_customer",
                {"customer_id": "CUST-002"},
            )

        response = json.loads(result.content[0].text)

        assert response["error"] == "ACCESS_DENIED"
        mock_repository.assert_not_called()


@pytest.mark.asyncio
async def test_missing_authentication_context_is_rejected():

    from mcp import Client
    from mcp_server.server import mcp

    with patch(
            "mcp_server.tools.customer.get_customer_by_id"
    ) as mock_repository:

        async with Client(mcp) as client:
            result = await client.call_tool(
                "get_customer",
                {"customer_id": "CUST-001"},
            )

        response = json.loads(result.content[0].text)

        assert response["error"] == "ACCESS_DENIED"
        mock_repository.assert_not_called()
