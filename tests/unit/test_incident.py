
import json
from unittest.mock import patch

import pytest

from mcp import Client
from mcp_server.server import mcp


@pytest.mark.asyncio
async def test_get_incidents_existing_area_with_incidents(
        authenticated_mcp_client,
):
    """Verify incidents for an authorized area with known incidents."""

    async with authenticated_mcp_client(subject="human-user-002") as client:
        result = await client.call_tool(
            "get_incidents",
            {"network_area_id": "AREA-003"},
        )

    response = json.loads(result.content[0].text)

    assert response["network_area_id"] == "AREA-003"
    assert response["incident_count"] > 0
    assert response["incident_count"] == len(response["incidents"])

    for incident in response["incidents"]:
        assert incident["network_area_id"] == "AREA-003"


@pytest.mark.asyncio
async def test_get_incidents_existing_area_with_no_incidents(
        authenticated_mcp_client,
):
    """Verify an authorized area can return an empty incident list."""

    with patch(
            "mcp_server.tools.incident.get_incidents_by_network_area",
            return_value=[],
    ) as mock_incident_repository:

        async with authenticated_mcp_client(subject="human-user-002") as client:
            result = await client.call_tool(
                "get_incidents",
                {"network_area_id": "AREA-003"},
            )

    response = json.loads(result.content[0].text)

    assert response["network_area_id"] == "AREA-003"
    assert response["incident_count"] == 0
    assert response["incidents"] == []

    mock_incident_repository.assert_called_once_with("AREA-003")


@pytest.mark.asyncio
async def test_get_incidents_unknown_area(authenticated_mcp_client):
    """Verify an unknown area is rejected without exposing its existence."""

    async with authenticated_mcp_client(subject="human-user-002") as client:
        result = await client.call_tool(
            "get_incidents",
            {"network_area_id": "AREA-999"},
        )

    response = json.loads(result.content[0].text)

    assert response["error"] == "ACCESS_DENIED"
    assert "network_area_id" not in response


@pytest.mark.asyncio
async def test_unauthorized_access_does_not_call_repositories(
        authenticated_mcp_client,
):
    """Verify denied requests never reach either repository."""

    with patch(
            "mcp_server.tools.incident.get_network_area_by_id"
    ) as mock_network_repository, patch(
        "mcp_server.tools.incident.get_incidents_by_network_area"
    ) as mock_incident_repository:

        async with authenticated_mcp_client(subject="human-user-002") as client:
            result = await client.call_tool(
                "get_incidents",
                {"network_area_id": "AREA-001"},
            )

        response = json.loads(result.content[0].text)

        assert response["error"] == "ACCESS_DENIED"

        mock_network_repository.assert_not_called()
        mock_incident_repository.assert_not_called()


@pytest.mark.asyncio
async def test_missing_authentication_context_is_rejected():
    """Verify unauthenticated requests cannot access incident data."""

    with patch(
            "mcp_server.tools.incident.get_network_area_by_id"
    ) as mock_network_repository, patch(
        "mcp_server.tools.incident.get_incidents_by_network_area"
    ) as mock_incident_repository:

        async with Client(mcp) as client:
            result = await client.call_tool(
                "get_incidents",
                {"network_area_id": "AREA-003"},
            )

        response = json.loads(result.content[0].text)

        assert response["error"] == "ACCESS_DENIED"
        mock_network_repository.assert_not_called()
        mock_incident_repository.assert_not_called()
