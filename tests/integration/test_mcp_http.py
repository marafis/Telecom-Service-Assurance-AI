
import asyncio

import httpx2

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from security.token_issuer import create_access_token


MCP_SERVER_URL = "http://127.0.0.1:8001/mcp"
EXPECTED_TOOLS = {
    "get_customer",
    "get_subscriptions",
    "get_network_health",
    "get_incidents",
    "search_knowledge",
}


async def verify_http_auth_rejected(headers=None):
    async with httpx2.AsyncClient(headers=headers) as client:
        response = await client.get(MCP_SERVER_URL)

    print("\nHTTP response:", response.status_code)

    assert response.status_code == 401, (
        f"Expected HTTP 401, received {response.status_code}"
    )


async def verify_mcp_http_connection():
    # Create a short-lived development access token.
    token = create_access_token("human-user-001")

    # Configure the HTTP client with bearer authentication.
    async with httpx2.AsyncClient(
            headers={
                "Authorization": f"Bearer {token}"
            }
    ) as http_client:

        async with streamable_http_client(
                MCP_SERVER_URL,
                http_client=http_client,
        ) as (read_stream, write_stream):

            async with ClientSession(
                    read_stream,
                    write_stream,
            ) as session:

                # Establish MCP protocol session.
                initialization = await session.initialize()

                print("\nMCP initialization successful")
                print("Server:", initialization.server_info.name)
                print("Protocol version:", initialization.protocol_version)

                # Discover available tools.
                result = await session.list_tools()

                print("\nDiscovered MCP tools:")

                for tool in result.tools:
                    print(f"- {tool.name}: {tool.description}")

                discovered_tools = {tool.name for tool in result.tools}
                assert discovered_tools == EXPECTED_TOOLS

                return [tool.name for tool in result.tools]


def test_mcp_http_rejects_missing_token():
    asyncio.run(verify_http_auth_rejected())


def test_mcp_http_rejects_invalid_token():
    asyncio.run(
        verify_http_auth_rejected(
            headers={
                "Authorization": "Bearer not-a-valid-jwt"
            }
        )
    )


def test_mcp_http_accepts_valid_token():
    tools = asyncio.run(verify_mcp_http_connection())

    assert set(tools) == EXPECTED_TOOLS
