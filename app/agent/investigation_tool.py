
import logging

from google.adk.tools import ToolContext

from app.services.investigation_service import investigate_customer


logger = logging.getLogger(__name__)


async def investigate_customer_tool(
        customer_id: str,
        tool_context: ToolContext,
) -> dict:
    """
    Investigate a customer and return a structured report.

    The investigation includes customer information,
    subscriptions, network health and incidents.

    Requires a trusted MCP access token from backend-managed
    ADK session state.
    """

    # 1. Validate the business input.
    if not isinstance(customer_id, str) or not customer_id.strip():
        raise ValueError("A valid customer ID is required.")

    # 2. Retrieve trusted identity context.
    trusted_token = tool_context.state.get("trusted_mcp_token")

    if not isinstance(trusted_token, str) or not trusted_token.strip():
        raise PermissionError("Trusted MCP access token is missing.")

    # 3. Execute deterministic backend orchestration.
    try:
        report = await investigate_customer(
            customer_id=customer_id,
            access_token=trusted_token,
        )
    except Exception as exc:
        logger.error(
            "Customer investigation failed. Error type: %s",
            type(exc).__name__,
        )
        raise RuntimeError(
            "Investigation failed due to an internal error."
        ) from None

    # 4. Return a JSON-compatible structured report.
    return report.model_dump(mode="json")
