
from dataclasses import dataclass
from typing import Protocol

from mcp_server.security.identity import TrustedIdentity
from mcp_server.security.policies import (
    ROLE_POLICIES,
    Operation,
    ResourceScope,
    ResourceType,
    UserRole,
)


class AuthorizationStore(Protocol):
    """Contract for trusted application-side authorization data."""

    def get_user_role(self, user_id: str) -> UserRole | None:
        ...

    def resource_exists(
            self,
            resource_type: ResourceType,
            resource_id: str,
    ) -> bool:
        ...

    def has_resource_access(
            self,
            user_id: str,
            resource_type: ResourceType,
            resource_id: str,
    ) -> bool:
        ...


@dataclass(frozen=True)
class AuthorizationDecision:
    allowed: bool
    reason: str


def authorize(
        identity: TrustedIdentity,
        operation: Operation,
        resource_type: ResourceType,
        resource_id: str,
        store: AuthorizationStore,
) -> AuthorizationDecision:
    """
    Evaluate whether an authenticated user may perform an operation
    on a particular resource.
    """

    if not resource_id or not resource_id.strip():
        return AuthorizationDecision(
            allowed=False,
            reason="INVALID_RESOURCE_ID",
        )

    try:
        role = store.get_user_role(identity.user_id)

        if role is None:
            return AuthorizationDecision(
                allowed=False,
                reason="USER_ROLE_NOT_FOUND",
            )

        role_policy = ROLE_POLICIES.get(role)

        if role_policy is None:
            return AuthorizationDecision(
                allowed=False,
                reason="ROLE_POLICY_NOT_FOUND",
            )

        if operation not in role_policy.operations:
            return AuthorizationDecision(
                allowed=False,
                reason="OPERATION_NOT_PERMITTED",
            )

        if resource_type != role_policy.resource_type:
            return AuthorizationDecision(
                allowed=False,
                reason="RESOURCE_TYPE_NOT_PERMITTED",
            )

        if not store.resource_exists(resource_type, resource_id):
            return AuthorizationDecision(
                allowed=False,
                reason="RESOURCE_NOT_FOUND",
            )

        if role_policy.resource_scope == ResourceScope.ASSIGNED:
            if not store.has_resource_access(
                    identity.user_id,
                    resource_type,
                    resource_id,
            ):
                return AuthorizationDecision(
                    allowed=False,
                    reason="RESOURCE_ACCESS_DENIED",
                )

        return AuthorizationDecision(
            allowed=True,
            reason="AUTHORIZED",
        )

    except Exception:
        # Fail closed if the authorization store is unavailable.
        return AuthorizationDecision(
            allowed=False,
            reason="AUTHORIZATION_SERVICE_UNAVAILABLE",
        )
