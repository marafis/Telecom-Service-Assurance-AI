
import json

from mcp.types import ToolAnnotations

from mcp_server.data_access.incident_repository import (
    get_incidents_by_network_area,
)
from mcp_server.data_access.network_repository import (
    get_network_area_by_id,
)
from mcp_server.security.authorization import authorize
from mcp_server.security.dependencies import authorization_store
from mcp_server.security.identity_mapping import get_trusted_identity
from mcp_server.security.policies import Operation, ResourceType


def register_incident_tools(mcp):

    @mcp.tool(
        annotations=ToolAnnotations(
            read_only_hint=True,
            open_world_hint=False,
        )
    )
    def get_incidents(network_area_id: str) -> str:
        """
        Retrieve incidents for a specific network area.

        Args:
            network_area_id: Unique network area identifier, e.g. AREA-003.
        """

        # Resolve the authenticated human identity from MCP context.
        try:
            identity = get_trusted_identity()
        except PermissionError:
            return json.dumps({
                "error": "ACCESS_DENIED",
                "message": "Authentication or authorization failed.",
            }, indent=2)

        decision = authorize(
            identity=identity,
            operation=Operation.READ_INCIDENTS,
            resource_type=ResourceType.NETWORK_AREA,
            resource_id=network_area_id,
            store=authorization_store,
        )

        if not decision.allowed:
            return json.dumps({
                "error": "ACCESS_DENIED",
                "message": (
                    "You are not authorized to access incidents "
                    "for this network area."
                ),
            }, indent=2)

        # Authorization succeeded. Now validate the network area.
        network_area = get_network_area_by_id(network_area_id)

        if network_area is None:
            return json.dumps({
                "error": "NETWORK_AREA_NOT_FOUND",
                "network_area_id": network_area_id,
                "message": "No network area exists with the supplied ID.",
            }, indent=2)

        incidents = get_incidents_by_network_area(network_area_id)

        return json.dumps({
            "network_area_id": network_area_id,
            "incident_count": len(incidents),
            "incidents": incidents,
        }, indent=2)
