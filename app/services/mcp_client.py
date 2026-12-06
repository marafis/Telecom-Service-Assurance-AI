
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import (
    create_mcp_http_client,
    streamable_http_client,
)

from app.config import MCP_SERVER_URL


@asynccontextmanager
async def open_mcp_session(
        access_token: str,
) -> AsyncIterator[ClientSession]:
    """
    Open an authenticated MCP session.

    The access token must originate from trusted
    application session state, never from model input.
    """

    if not isinstance(access_token, str) or not access_token.strip():
        raise PermissionError("MCP access token is missing.")

    headers = {
        "Authorization": f"Bearer {access_token}"
    }

    # The caller manages the HTTP client's lifecycle.
    http_client = create_mcp_http_client(
        headers=headers,
    )

    async with http_client:
        async with streamable_http_client(
                MCP_SERVER_URL,
                http_client=http_client,
        ) as (read_stream, write_stream):

            async with ClientSession(
                    read_stream,
                    write_stream,
            ) as session:

                await session.initialize()

                yield session


async def call_mcp_tool(
        session: ClientSession,
        tool_name: str,
        arguments: dict[str, Any],
) -> dict[str, Any]:
    """
    Invoke an MCP tool and return its serialized response.

    Exceptions are deliberately allowed to propagate.
    The investigation service will classify failures.
    """

    result = await session.call_tool(
        name=tool_name,
        arguments=arguments,
    )

    return result.model_dump(
        by_alias=True,
        mode="json",
    )
