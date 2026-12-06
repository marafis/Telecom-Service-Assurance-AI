
import json

from mcp.types import ToolAnnotations

from mcp_server.data_access.network_repository import (
    get_network_area_by_id,
)
from mcp_server.security.authorization import authorize
from mcp_server.security.dependencies import authorization_store
from mcp_server.security.identity_mapping import get_trusted_identity
from mcp_server.security.policies import Operation, ResourceType


def register_network_tools(mcp):

    @mcp.tool(
        annotations=ToolAnnotations(
            read_only_hint=True,
            open_world_hint=False,
        )
    )
    def get_network_health(network_area_id: str) -> str:
        """
        Retrieve network health metrics for a specific network area.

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
            operation=Operation.READ_NETWORK_HEALTH,
            resource_type=ResourceType.NETWORK_AREA,
            resource_id=network_area_id,
            store=authorization_store,
        )

        if not decision.allowed:
            return json.dumps({
                "error": "ACCESS_DENIED",
                "message": (
                    "You are not authorized to access this network area."
                ),
            }, indent=2)

        network_area = get_network_area_by_id(network_area_id)

        if network_area is None:
            return json.dumps({
                "error": "NETWORK_AREA_NOT_FOUND",
                "network_area_id": network_area_id,
                "message": "No network area found for this ID.",
            }, indent=2)

        return json.dumps(network_area, indent=2)
