
import json

from mcp.types import ToolAnnotations

from mcp_server.data_access.customer_repository import (
    get_customer_by_id,
)

from mcp_server.security.authorization import authorize
from mcp_server.security.dependencies import authorization_store
from mcp_server.security.identity_mapping import get_trusted_identity
from mcp_server.security.policies import (
    Operation,
    ResourceType,
)


def register_customer_tools(mcp):

    @mcp.tool(
        annotations=ToolAnnotations(
            read_only_hint=True,
            open_world_hint=False,
        )
    )
    def get_customer(customer_id: str) -> str:
        """
        Retrieve customer information using an exact customer ID.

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

        # Check whether this identity can read this customer.
        decision = authorize(
            identity=identity,
            operation=Operation.READ_CUSTOMER,
            resource_type=ResourceType.CUSTOMER,
            resource_id=customer_id,
            store=authorization_store,
        )

        if not decision.allowed:
            return json.dumps({
                "error": "ACCESS_DENIED",
                "message": "You are not authorized to access this customer.",
            }, indent=2)

        # Repository access happens only after authorization.
        customer = get_customer_by_id(customer_id)

        if customer is None:
            return json.dumps({
                "error": "CUSTOMER_NOT_FOUND",
                "customer_id": customer_id,
                "message": "No customer exists with the supplied ID.",
            }, indent=2)

        return json.dumps(customer, indent=2)
