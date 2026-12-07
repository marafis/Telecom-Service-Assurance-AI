
from enum import StrEnum


class UserRole(StrEnum):
    CUSTOMER_SUPPORT_AGENT = "customer_support_agent"
    NETWORK_OPERATIONS_ENGINEER = "network_operations_engineer"
    OPERATIONS_SUPERVISOR = "operations_supervisor"


class Operation(StrEnum):
    READ_CUSTOMER = "read_customer"
    READ_SUBSCRIPTIONS = "read_subscriptions"
    READ_NETWORK_HEALTH = "read_network_health"
    READ_INCIDENTS = "read_incidents"
    CREATE_ESCALATION = "create_escalation"
    READ_KNOWLEDGE = "read_knowledge"


class ResourceType(StrEnum):
    CUSTOMER = "customer"
    NETWORK_AREA = "network_area"

class ResourceScope(StrEnum):
    ASSIGNED = "assigned"
    ALL = "all"


from dataclasses import dataclass

@dataclass(frozen=True)
class RolePolicy:
    operations: frozenset[Operation]
    resource_type: ResourceType
    resource_scope: ResourceScope


ROLE_POLICIES = {
    UserRole.CUSTOMER_SUPPORT_AGENT: RolePolicy(
        operations=frozenset({
            Operation.READ_CUSTOMER,
            Operation.READ_SUBSCRIPTIONS,
        }),
        resource_type=ResourceType.CUSTOMER,
        resource_scope=ResourceScope.ASSIGNED,
    ),

    UserRole.NETWORK_OPERATIONS_ENGINEER: RolePolicy(
        operations=frozenset({
            Operation.READ_NETWORK_HEALTH,
            Operation.READ_INCIDENTS,
            Operation.READ_KNOWLEDGE,
        }),
        resource_type=ResourceType.NETWORK_AREA,
        resource_scope=ResourceScope.ASSIGNED,
    ),

    UserRole.OPERATIONS_SUPERVISOR: RolePolicy(
        operations=frozenset({
            Operation.READ_NETWORK_HEALTH,
            Operation.READ_INCIDENTS,
            Operation.READ_KNOWLEDGE,
        }),
        resource_type=ResourceType.NETWORK_AREA,
        resource_scope=ResourceScope.ALL,
    ),
}
