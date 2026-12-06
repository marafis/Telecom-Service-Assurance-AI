
from app.reports.aggregator import _build_summary
from app.reports.models import (
    CustomerFinding,
    FailureCode,
    InvestigationFindings,
    OutcomeStatus,
    SourceFailure,
)


def test_complete_investigation_with_no_subscriptions():
    findings = InvestigationFindings(
        customer=CustomerFinding(
            customer_id="CUST-010",
            name="Isabella Clark",
            region="South",
            contact_preference="sms",
        ),
        subscriptions=[],
    )

    summary = _build_summary(
        OutcomeStatus.COMPLETE,
        [],
        findings,
    )

    assert summary == (
        "Investigation completed successfully. "
        "No subscriptions were found."
    )


def test_complete_investigation_with_subscriptions():
    findings = InvestigationFindings(
        customer=CustomerFinding(
            customer_id="CUST-001",
            name="Alex Morgan",
            region="North",
            contact_preference="email",
        ),
        subscriptions=[],
    )

    summary = _build_summary(
        OutcomeStatus.COMPLETE,
        [],
        findings,
    )

    assert summary == (
        "Investigation completed successfully. "
        "No subscriptions were found."
    )


def test_partial_investigation_reports_denied_categories():
    findings = InvestigationFindings(
        customer=CustomerFinding(
            customer_id="CUST-001",
            name="Alex Morgan",
            region="North",
            contact_preference="email",
        ),
        subscriptions=[],
    )

    failures = [
        SourceFailure(
            source="network_health:AREA-001",
            error_code=FailureCode.ACCESS_DENIED,
            message="Internal authorization details must not appear.",
        ),
        SourceFailure(
            source="incidents:AREA-001",
            error_code=FailureCode.ACCESS_DENIED,
            message="Internal authorization details must not appear.",
        ),
    ]

    summary = _build_summary(
        OutcomeStatus.PARTIAL,
        failures,
        findings,
    )

    assert "network health information" in summary
    assert "incident information" in summary
    assert "AREA-001" not in summary
    assert "USER-001" not in summary
    assert "Internal authorization details" not in summary


def test_failed_investigation_summary():
    findings = InvestigationFindings()

    summary = _build_summary(
        OutcomeStatus.FAILED,
        [],
        findings,
    )

    assert summary == (
        "Investigation could not retrieve sufficient information "
        "to produce findings."
    )

