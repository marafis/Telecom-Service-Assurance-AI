
import asyncio
import json

from app.services.mcp_client import (
    call_mcp_tool,
    open_mcp_session,
)
from security.token_issuer import create_access_token


async def main():
    # Trusted application creates the token.
    token = create_access_token("human-user-002")

    async with open_mcp_session(token) as session:

        print("\nTEST 1: Authorized network area AREA-003")

        result = await call_mcp_tool(
            session,
            "get_network_health",
            {"network_area_id": "AREA-003"},
        )

        print(json.dumps(result, indent=2))

        print("\nTEST 2: Unauthorized network area AREA-001")

        result = await call_mcp_tool(
            session,
            "get_network_health",
            {"network_area_id": "AREA-001"},
        )

        print(json.dumps(result, indent=2))

        print("\nTEST 3: Authorized customer CUST-001")

        result = await call_mcp_tool(
            session,
            "get_customer",
            {"customer_id": "CUST-001"},
        )

        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
