
import pytest

from mcp.server.auth.middleware.auth_context import (
    AuthenticatedUser,
    auth_context_var,
)
from mcp.server.auth.provider import AccessToken

from mcp_server.security.identity_mapping import (
    get_trusted_identity,
    IDENTITY_MAP,
)

from security.jwt_verifier import (
    EXPECTED_ISSUER,
    EXPECTED_CLIENT_ID,
    REQUIRED_SCOPE,
)


def set_authenticated_user(
        subject="human-user-001",
        issuer=EXPECTED_ISSUER,
        client_id=EXPECTED_CLIENT_ID,
        scopes=None,
):
    access_token = AccessToken(
        token="test-token",
        client_id=client_id,
        scopes=scopes or [REQUIRED_SCOPE],
        expires_at=9999999999,
        subject=subject,
        claims={"iss": issuer},
    )

    authenticated_user = AuthenticatedUser(access_token)
    return auth_context_var.set(authenticated_user)


def test_valid_identity_is_resolved():
    context_token = set_authenticated_user()

    try:
        identity = get_trusted_identity()

        assert identity.user_id == "USER-001"
        assert identity.issuer == EXPECTED_ISSUER
        assert identity.subject == "human-user-001"

    finally:
        auth_context_var.reset(context_token)


def test_unknown_subject_is_rejected():
    context_token = set_authenticated_user(
        subject="unknown-user"
    )

    try:
        with pytest.raises(PermissionError, match="UNKNOWN_USER"):
            get_trusted_identity()

    finally:
        auth_context_var.reset(context_token)


def test_missing_authentication_context_is_rejected():
    with pytest.raises(
            PermissionError,
            match="AUTHENTICATION_REQUIRED",
    ):
        get_trusted_identity()


def test_untrusted_workload_is_rejected():
    context_token = set_authenticated_user(
        client_id="malicious-agent"
    )

    try:
        with pytest.raises(
                PermissionError,
                match="UNTRUSTED_WORKLOAD",
        ):
            get_trusted_identity()

    finally:
        auth_context_var.reset(context_token)


def test_missing_scope_is_rejected():
    context_token = set_authenticated_user(
        scopes=["some.other.scope"]
    )

    try:
        with pytest.raises(
                PermissionError,
                match="INSUFFICIENT_SCOPE",
        ):
            get_trusted_identity()

    finally:
        auth_context_var.reset(context_token)
