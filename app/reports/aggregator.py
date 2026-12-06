
from pydantic import ValidationError

from app.reports.models import (
    CustomerFinding,
    ExecutionStatus,
    FailureCode,
    IncidentFinding,
    InvestigationFindings,
    InvestigationReport,
    NetworkHealthFinding,
    OutcomeStatus,
    SourceFailure,
    SourceSummary,
    SubscriptionFinding,
)
from app.reports.response_normalizer import NormalizedResponse


def _build_summary(
        outcome_status: OutcomeStatus,
        failures: list[SourceFailure],
        findings: InvestigationFindings,
        orchestration_failure: SourceFailure | None = None,
) -> str:
    """Build a deterministic summary without exposing internal error details."""

    if outcome_status == OutcomeStatus.FAILED:
        if orchestration_failure is not None:
            return (
                "Investigation was interrupted due to an internal "
                "processing error. Insufficient information was retrieved."
            )

        return (
            "Investigation could not retrieve sufficient information "
            "to produce findings."
        )

    if orchestration_failure is not None:
        return (
            "Investigation was interrupted due to an internal "
            "processing error. Previously retrieved findings are retained."
        )

    if outcome_status == OutcomeStatus.COMPLETE:
        if findings.customer is not None and findings.subscriptions == []:
            return (
                "Investigation completed successfully. "
                "No subscriptions were found."
            )

        return "Investigation completed successfully."

    denied_categories = set()
    unavailable_categories = set()
    invalid_categories = set()

    for failure in failures:
        source = failure.source

        if source.startswith("network_health:"):
            category = "network health information"
        elif source.startswith("incidents:"):
            category = "incident information"
        elif source == "customer":
            category = "customer information"
        elif source == "subscriptions":
            category = "subscription information"
        else:
            category = "operational information"

        if failure.error_code == FailureCode.ACCESS_DENIED:
            denied_categories.add(category)

        elif failure.error_code == FailureCode.SERVICE_UNAVAILABLE:
            unavailable_categories.add(category)

        elif failure.error_code == FailureCode.INVALID_RESPONSE:
            invalid_categories.add(category)

    messages = []

    if denied_categories:
        categories = " and ".join(sorted(denied_categories))
        messages.append(
            f"Access to {categories} was denied for one or more resources."
        )

    if unavailable_categories:
        categories = " and ".join(sorted(unavailable_categories))
        messages.append(
            f"{categories.capitalize()} could not be retrieved "
            "because the service was temporarily unavailable."
        )

    if invalid_categories:
        categories = " and ".join(sorted(invalid_categories))
        messages.append(
            f"The retrieved {categories} could not be validated."
        )

    if not messages:
        messages.append(
            "One or more operational sources could not be retrieved."
        )

    return (
            "Investigation completed with partial information. "
            + " ".join(messages)
    )


def aggregate_investigation(
        investigation_id: str,
        customer_response: NormalizedResponse | None,
        subscriptions_response: NormalizedResponse | None,
        network_health_responses: dict[str, NormalizedResponse],
        incident_responses: dict[str, NormalizedResponse],
        orchestration_failure: SourceFailure | None = None,
) -> InvestigationReport:

    customer = None
    subscriptions = None
    network_health = None
    incidents = None
    failures = []

    attempted = 0
    successful = 0
    failed = 0

    responses = []

    if customer_response is not None:
        responses.append(("customer", customer_response))

    if subscriptions_response is not None:
        responses.append(("subscriptions", subscriptions_response))

    for area_id, response in network_health_responses.items():
        responses.append((f"network_health:{area_id}", response))

    for area_id, response in incident_responses.items():
        responses.append((f"incidents:{area_id}", response))

    for source, response in responses:
        attempted += 1

        # Handle unsuccessful source retrieval.
        if not response.successful:
            failed += 1

            failures.append(
                SourceFailure(
                    source=source,
                    error_code=(
                            response.error_code or FailureCode.UNKNOWN_ERROR
                    ),
                    message=(
                            response.message
                            or "The operational source could not be retrieved."
                    ),
                )
            )
            continue

        data = response.data

        try:
            if source == "customer":
                customer = CustomerFinding.model_validate(data)

            elif source == "subscriptions":
                validated_subscriptions = [
                    SubscriptionFinding.model_validate(item)
                    for item in data["subscriptions"]
                ]

                subscriptions = validated_subscriptions

            elif source.startswith("network_health:"):
                expected_area_id = source.split(":", 1)[1]

                finding = NetworkHealthFinding.model_validate(data)

                if finding.network_area_id != expected_area_id:
                    raise ValueError(
                        "Network area identifier mismatch."
                    )

                # Initialize only after successful validation.
                if network_health is None:
                    network_health = []

                network_health.append(finding)

            elif source.startswith("incidents:"):
                expected_area_id = source.split(":", 1)[1]

                if data["network_area_id"] != expected_area_id:
                    raise ValueError(
                        "Incident network area identifier mismatch."
                    )

                validated_incidents = [
                    IncidentFinding.model_validate(item)
                    for item in data["incidents"]
                ]

                for incident in validated_incidents:
                    if incident.network_area_id != expected_area_id:
                        raise ValueError(
                            "Incident belongs to another network area."
                        )

                if data["incident_count"] != len(validated_incidents):
                    raise ValueError("Incident count mismatch.")

                # Initialize only after successful validation.
                if incidents is None:
                    incidents = []

                incidents.extend(validated_incidents)

        except (ValidationError, KeyError, TypeError, ValueError):
            failed += 1

            failures.append(
                SourceFailure(
                    source=source,
                    error_code=FailureCode.INVALID_RESPONSE,
                    message=(
                        "The operational service returned data "
                        "that does not match its expected contract."
                    ),
                )
            )
            continue

        successful += 1

    findings = InvestigationFindings(
        customer=customer,
        subscriptions=subscriptions,
        network_health=network_health,
        incidents=incidents,
    )

    has_findings = (
            customer is not None
            or bool(subscriptions)
            or bool(network_health)
            or bool(incidents)
    )

    if attempted == 0 or not has_findings:
        execution_status = ExecutionStatus.FAILED
        outcome_status = OutcomeStatus.FAILED

    elif orchestration_failure is not None:
        execution_status = ExecutionStatus.FAILED
        outcome_status = OutcomeStatus.PARTIAL

    else:
        execution_status = ExecutionStatus.COMPLETED

        if failed:
            outcome_status = OutcomeStatus.PARTIAL
        else:
            outcome_status = OutcomeStatus.COMPLETE

    summary = _build_summary(
        outcome_status=outcome_status,
        failures=failures,
        findings=findings,
        orchestration_failure=orchestration_failure,
    )

    return InvestigationReport(
        investigation_id=investigation_id,
        execution_status=execution_status,
        outcome_status=outcome_status,
        summary=summary,
        sources=SourceSummary(
            attempted=attempted,
            successful=successful,
            failed=failed,
        ),
        findings=findings,
        failures=failures,
        orchestration_failure=orchestration_failure,
    )
