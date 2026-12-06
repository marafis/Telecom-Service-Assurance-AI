
from pathlib import Path
from typing import Any

import jwt
from jwt import InvalidTokenError

from mcp.server.auth.provider import AccessToken


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PUBLIC_KEY_PATH = PROJECT_ROOT / "security" / "keys" / "public_key.pem"

EXPECTED_ISSUER = "https://tsa-identity.local"
EXPECTED_AUDIENCE = "http://127.0.0.1:8001"
EXPECTED_CLIENT_ID = "tsa-adk-agent"
REQUIRED_SCOPE = "telecom.tools.invoke"


class LocalJWTVerifier:
    """
    Verifies locally issued JWTs for the telecom capstone.

    This is a development authentication implementation,
    not a production identity provider.
    """

    def __init__(self) -> None:
        self.public_key = PUBLIC_KEY_PATH.read_text(encoding="utf-8")

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                self.public_key,
                algorithms=["RS256"],
                audience=EXPECTED_AUDIENCE,
                issuer=EXPECTED_ISSUER,
                options={
                    "require": [
                        "iss",
                        "aud",
                        "sub",
                        "client_id",
                        "scope",
                        "iat",
                        "exp",
                        "jti",
                    ]
                },
            )

            # Validate the calling workload.
            client_id = claims.get("client_id")
            if not isinstance(client_id, str) or client_id != EXPECTED_CLIENT_ID:
                return None

            # Validate scope claim.
            scope_claim = claims.get("scope")
            if not isinstance(scope_claim, str) or not scope_claim.strip():
                return None

            scopes = scope_claim.split()
            if REQUIRED_SCOPE not in scopes:
                return None

            # Validate issued-at timestamp.
            issued_at = claims.get("iat")
            if isinstance(issued_at, bool) or not isinstance(issued_at, (int, float)):
                return None

            # Validate expiration timestamp.
            expires_at = claims.get("exp")
            if isinstance(expires_at, bool) or not isinstance(expires_at, (int, float)):
                return None

            if expires_at <= issued_at:
                return None

            # Validate JWT ID.
            token_id = claims.get("jti")
            if not isinstance(token_id, str) or not token_id.strip():
                return None

            subject = claims.get("sub")

            if not isinstance(subject, str) or not subject.strip():
                return None

            return AccessToken(
                token=token,
                client_id=EXPECTED_CLIENT_ID,
                scopes=scopes,
                expires_at=expires_at,
                resource=EXPECTED_AUDIENCE,
                subject=subject,
                claims=claims,
            )

        except (InvalidTokenError, KeyError, TypeError, ValueError):
            return None
