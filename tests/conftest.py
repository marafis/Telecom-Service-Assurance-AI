
from contextlib import asynccontextmanager

import pytest

from mcp import Client
from mcp.server.auth.middleware.auth_context import (
    AuthenticatedUser,
    auth_context_var,
)
from mcp.server.auth.provider import AccessToken

from mcp_server.server import mcp

from security.jwt_verifier import (
    EXPECTED_ISSUER,
    EXPECTED_AUDIENCE,
    EXPECTED_CLIENT_ID,
    REQUIRED_SCOPE,
)


@pytest.fixture
def authenticated_mcp_client():

    @asynccontextmanager
    async def _client(subject="human-user-001"):

        access_token = AccessToken(
            token="test-token",
            client_id=EXPECTED_CLIENT_ID,
            scopes=[REQUIRED_SCOPE],
            expires_at=9999999999,
            resource=EXPECTED_AUDIENCE,
            subject=subject,
            claims={
                "iss": EXPECTED_ISSUER,
                "aud": EXPECTED_AUDIENCE,
            },
        )

        authenticated_user = AuthenticatedUser(access_token)

        # Simulate the authenticated context established by MCP middleware.
        context_token = auth_context_var.set(authenticated_user)

        try:
            async with Client(mcp) as client:
                yield client
        finally:
            # Always restore the previous context.
            auth_context_var.reset(context_token)

    return _client
