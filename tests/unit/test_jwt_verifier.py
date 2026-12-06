
import asyncio
import time
from pathlib import Path

import jwt

from security.jwt_verifier import (
    EXPECTED_AUDIENCE,
    EXPECTED_ISSUER,
    LocalJWTVerifier,
)
from security.token_issuer import create_access_token


PRIVATE_KEY = Path(
    "security/keys/private_key.pem"
).read_text(encoding="utf-8")


def create_test_token(
        client_id="tsa-adk-agent",
        lifetime_seconds=900,
        **overrides,
):
    now = int(time.time())

    claims = {
        "iss": EXPECTED_ISSUER,
        "aud": EXPECTED_AUDIENCE,
        "sub": "human-user-001",
        "client_id": client_id,
        "scope": "telecom.tools.invoke",
        "iat": now,
        "exp": now + lifetime_seconds,
        "jti": "test-token",
    }

    claims.update(overrides)

    return jwt.encode(
        claims,
        PRIVATE_KEY,
        algorithm="RS256",
    )


def test_valid_token_is_accepted():
    verifier = LocalJWTVerifier()
    token = create_access_token("human-user-001")

    result = asyncio.run(verifier.verify_token(token))

    assert result is not None
    assert result.client_id == "tsa-adk-agent"
    assert result.subject == "human-user-001"


def test_modified_token_is_rejected():
    verifier = LocalJWTVerifier()
    token = create_access_token("human-user-001")

    modified = token[:-5] + (
        "A" if token[-5] != "A" else "B"
    ) + token[-4:]

    result = asyncio.run(verifier.verify_token(modified))

    assert result is None


def test_expired_token_is_rejected():
    verifier = LocalJWTVerifier()
    token = create_test_token(lifetime_seconds=-600)

    result = asyncio.run(verifier.verify_token(token))

    assert result is None


def test_wrong_workload_is_rejected():
    verifier = LocalJWTVerifier()
    token = create_test_token(client_id="malicious-agent")

    result = asyncio.run(verifier.verify_token(token))

    assert result is None

def test_list_scope_is_rejected():
    verifier = LocalJWTVerifier()
    token = create_test_token(
        scope=["telecom.tools.invoke"]
    )

    result = asyncio.run(verifier.verify_token(token))

    assert result is None


def test_boolean_iat_is_rejected():
    verifier = LocalJWTVerifier()
    token = create_test_token(iat=True)

    result = asyncio.run(verifier.verify_token(token))

    assert result is None


def test_boolean_exp_is_rejected():
    verifier = LocalJWTVerifier()
    token = create_test_token(exp=True)

    result = asyncio.run(verifier.verify_token(token))

    assert result is None


def test_exp_before_iat_is_rejected():
    verifier = LocalJWTVerifier()
    token = create_test_token(
        iat=1800000000,
        exp=1700000000,
    )

    result = asyncio.run(verifier.verify_token(token))

    assert result is None


def test_empty_jti_is_rejected():
    verifier = LocalJWTVerifier()
    token = create_test_token(jti="")

    result = asyncio.run(verifier.verify_token(token))

    assert result is None
