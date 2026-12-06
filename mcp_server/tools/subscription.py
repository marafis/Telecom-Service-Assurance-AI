
import json

from mcp.types import ToolAnnotations

from mcp_server.data_access.subscription_repository import (
    get_subscriptions_by_customer_id,
)
from mcp_server.security.authorization import authorize
from mcp_server.security.identity_mapping import get_trusted_identity
from mcp_server.security.dependencies import authorization_store
from mcp_server.security.policies import (
    Operation,
    ResourceType,
)


def register_subscription_tools(mcp):

    @mcp.tool(
        annotations=ToolAnnotations(
            read_only_hint=True,
            open_world_hint=False,
        )
    )
    def get_subscriptions(customer_id: str) -> str:
        """
        Retrieve subscriptions belonging to a specific customer.

        Args:
            customer_id: Unique customer identifier, e.g. CUST-001.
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
            operation=Operation.READ_SUBSCRIPTIONS,
            resource_type=ResourceType.CUSTOMER,
            resource_id=customer_id,
            store=authorization_store,
        )

        if not decision.allowed:
            return json.dumps({
                "error": "ACCESS_DENIED",
                "message": "You are not authorized to access this customer's subscriptions.",
            }, indent=2)

        subscriptions = get_subscriptions_by_customer_id(customer_id)

        return json.dumps({
            "customer_id": customer_id,
            "subscription_count": len(subscriptions),
            "subscriptions": subscriptions,
        }, indent=2)
