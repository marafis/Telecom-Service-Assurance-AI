
from app.reports.aggregator import aggregate_investigation
from app.reports.models import (
    ExecutionStatus,
    FailureCode,
    OutcomeStatus,
)
from app.reports.response_normalizer import (
    NormalizedResponse,
    ResponseStatus,
)

from app.reports.models import (
    ExecutionStatus,
    FailureCode,
    OutcomeStatus,
    SourceFailure,
)

def success(data):
    return NormalizedResponse(
        status=ResponseStatus.SUCCESS,
        data=data,
    )


def failure(
        status=ResponseStatus.ACCESS_DENIED,
        error_code=FailureCode.ACCESS_DENIED,
):
    return NormalizedResponse(
        status=status,
        error_code=error_code,
        message="Access to this operational information was denied.",
    )


def customer_data():
    return {
        "customer_id": "CUST-001",
        "name": "Alex Morgan",
        "region": "North",
        "contact_preference": "email",
    }


def subscription_data():
    return {
        "customer_id": "CUST-001",
        "subscription_count": 1,
        "subscriptions": [
            {
                "subscription_id": "SUB-001",
                "customer_id": "CUST-001",
                "service_type": "broadband",
                "plan": "Fiber 1Gbps",
                "status": "active",
                "network_area_id": "AREA-001",
            }
        ],
    }


def network_data(area_id="AREA-001"):
    return {
        "network_area_id": area_id,
        "region": "North",
        "technology": "Fiber",
        "health_status": "degraded",
        "utilization_percent": 94,
        "latency_ms": 85,
        "packet_loss_percent": 3.5,
        "last_updated": "2026-12-02T21:30:00Z",
    }


def test_all_sources_success():
    report = aggregate_investigation(
        investigation_id="INV-001",
        customer_response=success(customer_data()),
        subscriptions_response=success({
            "customer_id": "CUST-001",
            "subscription_count": 1,
            "subscriptions": subscription_data()["subscriptions"],
        }),
        network_health_responses={
            "AREA-001": success(network_data()),
        },
        incident_responses={},
    )

    assert report.execution_status == ExecutionStatus.COMPLETED
    assert report.outcome_status == OutcomeStatus.COMPLETE
    assert report.sources.attempted == 3
    assert report.sources.successful == 3
    assert report.sources.failed == 0
    assert report.findings.customer.customer_id == "CUST-001"
    assert len(report.findings.subscriptions) == 1
    assert len(report.findings.network_health) == 1


def test_empty_subscriptions_are_successful():
    report = aggregate_investigation(
        investigation_id="INV-002",
        customer_response=success(customer_data()),
        subscriptions_response=success({
            "customer_id": "CUST-001",
            "subscription_count": 0,
            "subscriptions": [],
        }),
        network_health_responses={},
        incident_responses={},
    )

    assert report.execution_status == ExecutionStatus.COMPLETED
    assert report.outcome_status == OutcomeStatus.COMPLETE
    assert report.findings.customer.customer_id == "CUST-001"
    assert report.findings.subscriptions == []
    assert report.sources.successful == 2
    assert report.sources.failed == 0


def test_partial_failure_preserves_successful_findings():
    report = aggregate_investigation(
        investigation_id="INV-003",
        customer_response=success(customer_data()),
        subscriptions_response=success(subscription_data()),
        network_health_responses={
            "AREA-001": success(network_data("AREA-001")),
            "AREA-002": failure(),
        },
        incident_responses={},
    )

    assert report.execution_status == ExecutionStatus.COMPLETED
    assert report.outcome_status == OutcomeStatus.PARTIAL

    assert report.findings.customer.customer_id == "CUST-001"
    assert len(report.findings.subscriptions) == 1

    assert len(report.findings.network_health) == 1
    assert report.findings.network_health[0].network_area_id == "AREA-001"

    assert len(report.failures) == 1
    assert report.failures[0].source == "network_health:AREA-002"
    assert report.failures[0].error_code == FailureCode.ACCESS_DENIED

    assert report.sources.attempted == 4
    assert report.sources.successful == 3
    assert report.sources.failed == 1


def test_all_sources_fail():
    report = aggregate_investigation(
        investigation_id="INV-004",
        customer_response=failure(),
        subscriptions_response=failure(),
        network_health_responses={},
        incident_responses={},
    )

    assert report.execution_status == ExecutionStatus.FAILED
    assert report.outcome_status == OutcomeStatus.FAILED
    assert report.sources.attempted == 2
    assert report.sources.successful == 0
    assert report.sources.failed == 2
    assert report.findings.customer is None
    assert report.findings.subscriptions is None
    assert len(report.failures) == 2


def test_no_sources_attempted():
    report = aggregate_investigation(
        investigation_id="INV-005",
        customer_response=None,
        subscriptions_response=None,
        network_health_responses={},
        incident_responses={},
    )

    assert report.execution_status == ExecutionStatus.FAILED
    assert report.outcome_status == OutcomeStatus.FAILED
    assert report.sources.attempted == 0
    assert report.sources.successful == 0
    assert report.sources.failed == 0

def test_orchestration_failure_preserves_existing_findings():
    orchestration_failure = SourceFailure(
        source="orchestration",
        error_code=FailureCode.UNKNOWN_ERROR,
        message="The investigation could not complete its execution.",
    )

    report = aggregate_investigation(
        investigation_id="INV-013",
        customer_response=success(customer_data()),
        subscriptions_response=None,
        network_health_responses={},
        incident_responses={},
        orchestration_failure=orchestration_failure,
    )

    assert report.execution_status == ExecutionStatus.FAILED
    assert report.outcome_status == OutcomeStatus.PARTIAL

    # Preserve the successfully retrieved customer.
    assert report.findings.customer.customer_id == "CUST-001"

    # Later sources were never retrieved.
    assert report.findings.subscriptions is None
    assert report.findings.network_health is None
    assert report.findings.incidents is None

    # Orchestration failure is separate from source failures.
    assert report.orchestration_failure == orchestration_failure
    assert report.sources.attempted == 1
    assert report.sources.successful == 1
    assert report.sources.failed == 0
    assert report.failures == []

def test_orchestration_failure_without_findings_returns_failed():
    orchestration_failure = SourceFailure(
        source="orchestration",
        error_code=FailureCode.UNKNOWN_ERROR,
        message="The investigation could not complete its execution.",
    )

    report = aggregate_investigation(
        investigation_id="INV-014",
        customer_response=None,
        subscriptions_response=None,
        network_health_responses={},
        incident_responses={},
        orchestration_failure=orchestration_failure,
    )

    assert report.execution_status == ExecutionStatus.FAILED
    assert report.outcome_status == OutcomeStatus.FAILED

    assert report.orchestration_failure == orchestration_failure

    assert report.sources.attempted == 0
    assert report.sources.successful == 0
    assert report.sources.failed == 0

    assert report.findings.customer is None
    assert report.findings.subscriptions is None
    assert report.findings.network_health is None
    assert report.findings.incidents is None


def test_invalid_customer_does_not_discard_other_findings():
    invalid_customer = success({
        "customer_id": "CUST-001",
        "name": "Alex Morgan",
    })

    report = aggregate_investigation(
        investigation_id="INV-006",
        customer_response=invalid_customer,
        subscriptions_response=success(subscription_data()),
        network_health_responses={
            "AREA-001": success(network_data("AREA-001")),
            "AREA-002": failure(),
        },
        incident_responses={},
    )

    assert report.execution_status == ExecutionStatus.COMPLETED
    assert report.outcome_status == OutcomeStatus.PARTIAL

    assert report.findings.customer is None
    assert len(report.findings.subscriptions) == 1
    assert len(report.findings.network_health) == 1

    assert report.sources.attempted == 4
    assert report.sources.successful == 2
    assert report.sources.failed == 2

    assert len(report.failures) == 2

    customer_failure = next(
        item for item in report.failures
        if item.source == "customer"
    )

    assert customer_failure.error_code == FailureCode.INVALID_RESPONSE


def test_missing_subscriptions_field_is_invalid_response():
    report = aggregate_investigation(
        investigation_id="INV-007",
        customer_response=success(customer_data()),
        subscriptions_response=success({
            "customer_id": "CUST-001",
            "subscription_count": 0,
        }),
        network_health_responses={},
        incident_responses={},
    )

    assert report.outcome_status == OutcomeStatus.PARTIAL
    assert report.findings.customer.customer_id == "CUST-001"
    assert report.findings.subscriptions is None
    assert report.sources.attempted == 2
    assert report.sources.successful == 1
    assert report.sources.failed == 1
    assert report.failures[0].error_code == FailureCode.INVALID_RESPONSE


def test_invalid_network_health_does_not_discard_other_areas():
    invalid_network = network_data("AREA-002")
    invalid_network["latency_ms"] = -10

    report = aggregate_investigation(
        investigation_id="INV-008",
        customer_response=success(customer_data()),
        subscriptions_response=success(subscription_data()),
        network_health_responses={
            "AREA-001": success(network_data("AREA-001")),
            "AREA-002": success(invalid_network),
        },
        incident_responses={},
    )

    assert report.outcome_status == OutcomeStatus.PARTIAL
    assert len(report.findings.network_health) == 1
    assert report.findings.network_health[0].network_area_id == "AREA-001"
    assert report.sources.attempted == 4
    assert report.sources.successful == 3
    assert report.sources.failed == 1

    assert report.failures[0].error_code == FailureCode.INVALID_RESPONSE


def test_invalid_incident_does_not_discard_other_findings():
    invalid_incident = {
        "incident_id": "INC-001",
        "network_area_id": "AREA-001",
        "title": "Fiber network high utilization",
        "severity": "major",
    }

    report = aggregate_investigation(
        investigation_id="INV-009",
        customer_response=success(customer_data()),
        subscriptions_response=success(subscription_data()),
        network_health_responses={
            "AREA-001": success(network_data("AREA-001")),
        },
        incident_responses={
            "AREA-001": success({
                "network_area_id": "AREA-001",
                "incident_count": 1,
                "incidents": [invalid_incident],
            }),
        },
    )

    assert report.outcome_status == OutcomeStatus.PARTIAL
    assert len(report.findings.network_health) == 1
    assert report.findings.incidents is None
    assert report.sources.attempted == 4
    assert report.sources.successful == 3
    assert report.sources.failed == 1

    assert report.failures[0].error_code == FailureCode.INVALID_RESPONSE


def test_network_area_identity_mismatch_is_rejected():
    report = aggregate_investigation(
        investigation_id="INV-010",
        customer_response=success(customer_data()),
        subscriptions_response=success(subscription_data()),
        network_health_responses={
            "AREA-001": success(network_data("AREA-002")),
        },
        incident_responses={},
    )

    assert report.execution_status == ExecutionStatus.COMPLETED
    assert report.outcome_status == OutcomeStatus.PARTIAL

    assert report.findings.customer.customer_id == "CUST-001"
    assert len(report.findings.subscriptions) == 1
    assert report.findings.network_health is None

    assert report.sources.attempted == 3
    assert report.sources.successful == 2
    assert report.sources.failed == 1

    assert report.failures[0].source == "network_health:AREA-001"
    assert report.failures[0].error_code == FailureCode.INVALID_RESPONSE


def test_all_network_health_requests_denied_returns_none():
    report = aggregate_investigation(
        investigation_id="INV-011",
        customer_response=success(customer_data()),
        subscriptions_response=success(subscription_data()),
        network_health_responses={
            "AREA-001": failure(),
            "AREA-002": failure(),
        },
        incident_responses={},
    )

    assert report.findings.network_health is None

    assert report.outcome_status == OutcomeStatus.PARTIAL
    assert report.sources.attempted == 4
    assert report.sources.successful == 2
    assert report.sources.failed == 2


def test_empty_incidents_are_successful():
    report = aggregate_investigation(
        investigation_id="INV-012",
        customer_response=success(customer_data()),
        subscriptions_response=success(subscription_data()),
        network_health_responses={},
        incident_responses={
            "AREA-001": success({
                "network_area_id": "AREA-001",
                "incident_count": 0,
                "incidents": [],
            }),
        },
    )

    assert report.findings.incidents == []

    assert report.outcome_status == OutcomeStatus.COMPLETE
    assert report.sources.attempted == 3
    assert report.sources.successful == 3
    assert report.sources.failed == 0
