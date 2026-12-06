
import time
import uuid
from pathlib import Path

import jwt


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PRIVATE_KEY_PATH = PROJECT_ROOT / "security" / "keys" / "private_key.pem"

ISSUER = "https://tsa-identity.local"
AUDIENCE = "http://127.0.0.1:8001"
WORKLOAD_CLIENT_ID = "tsa-adk-agent"
WORKLOAD_SCOPE = "telecom.tools.invoke"


def create_access_token(
        subject: str,
        lifetime_seconds: int = 900,
) -> str:
    """
    Create a locally signed JWT representing a workload
    acting on behalf of a human user.
    """

    if not subject or not subject.strip():
        raise ValueError("subject cannot be empty")

    if lifetime_seconds <= 0:
        raise ValueError("lifetime_seconds must be positive")

    private_key = PRIVATE_KEY_PATH.read_text(encoding="utf-8")

    now = int(time.time())

    payload = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": subject,
        "client_id": WORKLOAD_CLIENT_ID,
        "scope": WORKLOAD_SCOPE,
        "iat": now,
        "exp": now + lifetime_seconds,
        "jti": str(uuid.uuid4()),
    }

    return jwt.encode(
        payload,
        private_key,
        algorithm="RS256",
        headers={"typ": "JWT"},
    )
