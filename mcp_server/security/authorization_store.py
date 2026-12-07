from mcp_server.data_access.network_repository import (
    get_all_network_areas,
)

from mcp_server.security.policies import (
    ResourceType,
    UserRole,
)


class InMemoryAuthorizationStore:
    """
    Local authorization store for development and testing.

    This is synthetic data, not a production IAM implementation.
    """

    def __init__(self):
        self._user_roles = {
            "USER-001": UserRole.CUSTOMER_SUPPORT_AGENT,
            "USER-002": UserRole.NETWORK_OPERATIONS_ENGINEER,
            "USER-003": UserRole.OPERATIONS_SUPERVISOR,
        }

        self._resource_assignments = {
            "USER-001": {
                ResourceType.CUSTOMER: {"CUST-001", "CUST-010"},
                ResourceType.NETWORK_AREA: set(),
            },
            "USER-002": {
                ResourceType.CUSTOMER: set(),
                ResourceType.NETWORK_AREA: {"AREA-003"},
            },
            "USER-003": {
                ResourceType.CUSTOMER: set(),
                ResourceType.NETWORK_AREA: set(),
            },
        }

    def get_user_role(self, user_id: str) -> UserRole | None:
        return self._user_roles.get(user_id)

    def resource_exists(
            self,
            resource_type: ResourceType,
            resource_id: str,
    ) -> bool:

        if resource_type == ResourceType.NETWORK_AREA:
            network_areas = get_all_network_areas()

            return any(
                area["network_area_id"] == resource_id
                for area in network_areas
            )

        if resource_type == ResourceType.CUSTOMER:
            known_customers = {
                f"CUST-{number:03d}" for number in range(1, 11)
            }

            return resource_id in known_customers

        return False

    def has_resource_access(
            self,
            user_id: str,
            resource_type: ResourceType,
            resource_id: str,
    ) -> bool:
        assignments = self._resource_assignments.get(user_id, {})
        resources = assignments.get(resource_type, set())

        return resource_id in resources
