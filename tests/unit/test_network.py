
import json
import pytest
from unittest.mock import patch

from mcp import Client
from mcp_server.server import mcp


@pytest.mark.asyncio
async def test_get_existing_network_health(authenticated_mcp_client):
    """Verify network health for an assigned network area."""

    async with authenticated_mcp_client(subject="human-user-002") as client:
        result = await client.call_tool(
            "get_network_health",
            {"network_area_id": "AREA-003"},
        )

    response = json.loads(result.content[0].text)

    assert response["network_area_id"] == "AREA-003"
    assert "health_status" in response
    assert "utilization_percent" in response
    assert "latency_ms" in response
    assert "packet_loss_percent" in response
    assert "last_updated" in response


@pytest.mark.asyncio
async def test_get_non_existing_network_area(authenticated_mcp_client):
    """Verify access to an unknown/unassigned area is denied."""

    async with authenticated_mcp_client(subject="human-user-002") as client:
        result = await client.call_tool(
            "get_network_health",
            {"network_area_id": "AREA-999"},
        )

    response = json.loads(result.content[0].text)

    assert response["error"] == "ACCESS_DENIED"
    assert "network_area_id" not in response


@pytest.mark.asyncio
async def test_network_health_returns_complete_metrics(authenticated_mcp_client):
    """Verify that all required network metrics are returned."""

    async with authenticated_mcp_client(subject="human-user-002") as client:
        result = await client.call_tool(
            "get_network_health",
            {"network_area_id": "AREA-003"},
        )

    response = json.loads(result.content[0].text)

    required_fields = {
        "health_status",
        "utilization_percent",
        "latency_ms",
        "packet_loss_percent",
        "last_updated",
    }

    assert required_fields.issubset(response.keys())


@pytest.mark.asyncio
async def test_unauthorized_network_access_does_not_call_repository(
        authenticated_mcp_client,
):
    """Verify an engineer cannot access another network area."""

    with patch(
            "mcp_server.tools.network.get_network_area_by_id"
    ) as mock_repository:

        async with authenticated_mcp_client(subject="human-user-002") as client:
            result = await client.call_tool(
                "get_network_health",
                {"network_area_id": "AREA-001"},
            )

        response = json.loads(result.content[0].text)

        assert response["error"] == "ACCESS_DENIED"
        mock_repository.assert_not_called()


@pytest.mark.asyncio
async def test_missing_authentication_context_is_rejected():
    """Verify unauthenticated network requests are rejected."""

    with patch(
            "mcp_server.tools.network.get_network_area_by_id"
    ) as mock_repository:

        async with Client(mcp) as client:
            result = await client.call_tool(
                "get_network_health",
                {"network_area_id": "AREA-003"},
            )

        response = json.loads(result.content[0].text)

        assert response["error"] == "ACCESS_DENIED"
        mock_repository.assert_not_called()
