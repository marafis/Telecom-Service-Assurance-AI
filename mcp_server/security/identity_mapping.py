
from mcp.server.auth.middleware.auth_context import (
    AuthenticatedUser,
    auth_context_var,
)

from mcp_server.security.identity import TrustedIdentity

from security.jwt_verifier import (
    EXPECTED_ISSUER,
    EXPECTED_CLIENT_ID,
    REQUIRED_SCOPE,
)


# Local development mapping only.
# In production, this mapping would come from a trusted identity directory.
IDENTITY_MAP = {
    (EXPECTED_ISSUER, "human-user-001"): "USER-001",
    (EXPECTED_ISSUER, "human-user-002"): "USER-002",
    (EXPECTED_ISSUER, "human-user-003"): "USER-003",
}


def get_trusted_identity() -> TrustedIdentity:
    """
    Resolve the authenticated human identity from the MCP
    authentication context.

    The identity must originate from a token verified by
    the MCP authentication middleware.
    """

    authenticated_user = auth_context_var.get()

    if not isinstance(authenticated_user, AuthenticatedUser):
        raise PermissionError("AUTHENTICATION_REQUIRED")

    access_token = authenticated_user.access_token

    # Verify the expected calling workload.
    if access_token.client_id != EXPECTED_CLIENT_ID:
        raise PermissionError("UNTRUSTED_WORKLOAD")

    # Verify the required tool invocation scope.
    if REQUIRED_SCOPE not in access_token.scopes:
        raise PermissionError("INSUFFICIENT_SCOPE")

    subject = access_token.subject
    claims = access_token.claims

    if not isinstance(subject, str) or not subject.strip():
        raise PermissionError("INVALID_SUBJECT")

    if not isinstance(claims, dict):
        raise PermissionError("INVALID_TOKEN_CLAIMS")

    issuer = claims.get("iss")

    if not isinstance(issuer, str) or not issuer.strip():
        raise PermissionError("INVALID_ISSUER")

    # Resolve the verified issuer + subject to an internal user.
    user_id = IDENTITY_MAP.get((issuer, subject))

    if user_id is None:
        raise PermissionError("UNKNOWN_USER")

    return TrustedIdentity(
        user_id=user_id,
        issuer=issuer,
        subject=subject,
    )
