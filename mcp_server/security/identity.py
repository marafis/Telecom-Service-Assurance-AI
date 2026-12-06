
from dataclasses import dataclass


@dataclass(frozen=True)
class TrustedIdentity:
    """
    Represents an authenticated human identity.

    Created only by trusted authentication infrastructure.
    Contains identity information, not authorization permissions.
    """

    user_id: str
    issuer: str
    subject: str

    def __post_init__(self):
        if not self.user_id.strip():
            raise ValueError("user_id cannot be empty")

        if not self.issuer.strip():
            raise ValueError("issuer cannot be empty")

        if not self.subject.strip():
            raise ValueError("subject cannot be empty")
