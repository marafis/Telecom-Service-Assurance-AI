
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, call, patch

import pytest

from app.services.investigation_service import investigate_customer


CUSTOMER_RESPONSE = {
    "isError": False,
    "content": [
        {
            "type": "text",
            "text": """
            {
                "customer_id": "CUST-010",
                "name": "Isabella Clark",
                "region": "South",
                "contact_preference": "sms"
            }
            """,
        }
    ],
}

EMPTY_SUBSCRIPTIONS_RESPONSE = {
    "isError": False,
    "content": [
        {
            "type": "text",
            "text": """
            {
                "customer_id": "CUST-010",
                "subscription_count": 0,
                "subscriptions": []
            }
            """,
        }
    ],
}


@pytest.mark.asyncio
async def test_customer_with_no_subscriptions_does_not_query_network():

    @asynccontextmanager
    async def mock_mcp_session(access_token):
        yield object()

    with (
        patch(
            "app.services.investigation_service.open_mcp_session",
            side_effect=mock_mcp_session,
        ),
        patch(
            "app.services.investigation_service.call_mcp_tool",
            new_callable=AsyncMock,
        ) as mock_call_tool,
    ):
        mock_call_tool.side_effect = [
            CUSTOMER_RESPONSE,
            EMPTY_SUBSCRIPTIONS_RESPONSE,
        ]

        report = await investigate_customer(
            customer_id="CUST-010",
            access_token="test-access-token",
        )

    # Investigation outcome
    assert report.execution_status.value == "COMPLETED"
    assert report.outcome_status.value == "COMPLETE"

    # Source accounting
    assert report.sources.attempted == 2
    assert report.sources.successful == 2
    assert report.sources.failed == 0

    # Customer finding
    assert report.findings.customer is not None
    assert report.findings.customer.customer_id == "CUST-010"

    # Empty subscriptions are valid data
    assert report.findings.subscriptions == []

    # No network or incident calls should be made
    assert mock_call_tool.await_count == 2

    actual_calls = [
        invocation.args[1]
        for invocation in mock_call_tool.await_args_list
    ]

    assert actual_calls == [
        "get_customer",
        "get_subscriptions",
    ]


@pytest.mark.asyncio
async def test_customer_access_denied_stops_investigation():

    access_denied_response = {
        "isError": False,
        "content": [
            {
                "type": "text",
                "text": """
                {
                    "error": "ACCESS_DENIED",
                    "message": "Access denied"
                }
                """,
            }
        ],
    }

    @asynccontextmanager
    async def mock_mcp_session(access_token):
        yield object()

    with (
        patch(
            "app.services.investigation_service.open_mcp_session",
            side_effect=mock_mcp_session,
        ),
        patch(
            "app.services.investigation_service.call_mcp_tool",
            new_callable=AsyncMock,
        ) as mock_call_tool,
    ):
        mock_call_tool.return_value = access_denied_response

        report = await investigate_customer(
            customer_id="CUST-001",
            access_token="test-access-token",
        )

    assert report.execution_status.value == "FAILED"
    assert report.outcome_status.value == "FAILED"

    assert report.sources.attempted == 1
    assert report.sources.successful == 0
    assert report.sources.failed == 1

    assert report.findings.customer is None
    assert report.findings.subscriptions is None
    assert report.findings.network_health is None
    assert report.findings.incidents is None

    assert report.failures[0].error_code.value == "ACCESS_DENIED"

    mock_call_tool.assert_awaited_once()

    assert mock_call_tool.await_args.args[1] == "get_customer"


@pytest.mark.asyncio
async def test_partial_failures_preserve_customer_and_subscriptions():

    customer_response = {
        "isError": False,
        "content": [{
            "type": "text",
            "text": """
            {
                "customer_id": "CUST-001",
                "name": "Alex Morgan",
                "region": "North",
                "contact_preference": "email"
            }
            """,
        }],
    }

    subscriptions_response = {
        "isError": False,
        "content": [{
            "type": "text",
            "text": """
            {
                "customer_id": "CUST-001",
                "subscription_count": 2,
                "subscriptions": [
                    {
                        "subscription_id": "SUB-001",
                        "customer_id": "CUST-001",
                        "service_type": "broadband",
                        "plan": "Fiber 1Gbps",
                        "status": "active",
                        "network_area_id": "AREA-001"
                    },
                    {
                        "subscription_id": "SUB-002",
                        "customer_id": "CUST-001",
                        "service_type": "mobile",
                        "plan": "Unlimited 5G",
                        "status": "suspended",
                        "network_area_id": "AREA-002"
                    }
                ]
            }
            """,
        }],
    }

    access_denied_response = {
        "isError": False,
        "content": [{
            "type": "text",
            "text": """
            {
                "error": "ACCESS_DENIED",
                "message": "Access denied"
            }
            """,
        }],
    }

    @asynccontextmanager
    async def mock_mcp_session(access_token):
        yield object()

    with (
        patch(
            "app.services.investigation_service.open_mcp_session",
            side_effect=mock_mcp_session,
        ),
        patch(
            "app.services.investigation_service.call_mcp_tool",
            new_callable=AsyncMock,
        ) as mock_call_tool,
    ):
        mock_call_tool.side_effect = [
            customer_response,
            subscriptions_response,
            access_denied_response,
            access_denied_response,
            access_denied_response,
            access_denied_response,
        ]

        report = await investigate_customer(
            customer_id="CUST-001",
            access_token="test-access-token",
        )

    assert report.execution_status.value == "COMPLETED"
    assert report.outcome_status.value == "PARTIAL"

    assert report.sources.attempted == 6
    assert report.sources.successful == 2
    assert report.sources.failed == 4

    assert report.findings.customer.customer_id == "CUST-001"
    assert len(report.findings.subscriptions) == 2

    assert report.findings.network_health is None
    assert report.findings.incidents is None

    assert len(report.failures) == 4
    assert all(
        failure.error_code.value == "ACCESS_DENIED"
        for failure in report.failures
    )

    assert mock_call_tool.await_count == 6


@pytest.mark.asyncio
async def test_duplicate_network_areas_are_queried_only_once():

    customer_response = {
        "isError": False,
        "content": [{
            "type": "text",
            "text": """
            {
                "customer_id": "CUST-001",
                "name": "Alex Morgan",
                "region": "North",
                "contact_preference": "email"
            }
            """,
        }],
    }

    subscriptions_response = {
        "isError": False,
        "content": [{
            "type": "text",
            "text": """
            {
                "customer_id": "CUST-001",
                "subscription_count": 3,
                "subscriptions": [
                    {
                        "subscription_id": "SUB-001",
                        "customer_id": "CUST-001",
                        "service_type": "broadband",
                        "plan": "Fiber 1Gbps",
                        "status": "active",
                        "network_area_id": "AREA-001"
                    },
                    {
                        "subscription_id": "SUB-002",
                        "customer_id": "CUST-001",
                        "service_type": "mobile",
                        "plan": "Unlimited 5G",
                        "status": "active",
                        "network_area_id": "AREA-002"
                    },
                    {
                        "subscription_id": "SUB-003",
                        "customer_id": "CUST-001",
                        "service_type": "mobile",
                        "plan": "5G Premium",
                        "status": "active",
                        "network_area_id": "AREA-001"
                    }
                ]
            }
            """,
        }],
    }

    access_denied_response = {
        "isError": False,
        "content": [{
            "type": "text",
            "text": """
            {
                "error": "ACCESS_DENIED",
                "message": "Access denied"
            }
            """,
        }],
    }

    @asynccontextmanager
    async def mock_mcp_session(access_token):
        yield object()

    with (
        patch(
            "app.services.investigation_service.open_mcp_session",
            side_effect=mock_mcp_session,
        ),
        patch(
            "app.services.investigation_service.call_mcp_tool",
            new_callable=AsyncMock,
        ) as mock_call_tool,
    ):
        mock_call_tool.side_effect = [
            customer_response,
            subscriptions_response,
            access_denied_response,
            access_denied_response,
            access_denied_response,
            access_denied_response,
        ]

        report = await investigate_customer(
            customer_id="CUST-001",
            access_token="test-access-token",
        )

    assert report.sources.attempted == 6
    assert report.sources.successful == 2
    assert report.sources.failed == 4

    actual_calls = [
        (invocation.args[1], invocation.args[2])
        for invocation in mock_call_tool.await_args_list
    ]

    assert actual_calls == [
        ("get_customer", {"customer_id": "CUST-001"}),
        ("get_subscriptions", {"customer_id": "CUST-001"}),
        ("get_network_health", {"network_area_id": "AREA-001"}),
        ("get_incidents", {"network_area_id": "AREA-001"}),
        ("get_network_health", {"network_area_id": "AREA-002"}),
        ("get_incidents", {"network_area_id": "AREA-002"}),
    ]


@pytest.mark.asyncio
async def test_subscription_access_denied_stops_network_investigation():

    customer_response = {
        "isError": False,
        "content": [{
            "type": "text",
            "text": """
            {
                "customer_id": "CUST-001",
                "name": "Alex Morgan",
                "region": "North",
                "contact_preference": "email"
            }
            """,
        }],
    }

    access_denied_response = {
        "isError": False,
        "content": [{
            "type": "text",
            "text": """
            {
                "error": "ACCESS_DENIED",
                "message": "Access denied"
            }
            """,
        }],
    }

    @asynccontextmanager
    async def mock_mcp_session(access_token):
        yield object()

    with (
        patch(
            "app.services.investigation_service.open_mcp_session",
            side_effect=mock_mcp_session,
        ),
        patch(
            "app.services.investigation_service.call_mcp_tool",
            new_callable=AsyncMock,
        ) as mock_call_tool,
    ):
        mock_call_tool.side_effect = [
            customer_response,
            access_denied_response,
        ]

        report = await investigate_customer(
            customer_id="CUST-001",
            access_token="test-access-token",
        )

    assert report.execution_status.value == "COMPLETED"
    assert report.outcome_status.value == "PARTIAL"

    assert report.sources.attempted == 2
    assert report.sources.successful == 1
    assert report.sources.failed == 1

    assert report.findings.customer.customer_id == "CUST-001"
    assert report.findings.subscriptions is None

    assert report.findings.network_health is None
    assert report.findings.incidents is None

    assert len(report.failures) == 1
    assert report.failures[0].error_code.value == "ACCESS_DENIED"

    assert mock_call_tool.await_count == 2

    actual_calls = [
        invocation.args[1]
        for invocation in mock_call_tool.await_args_list
    ]

    assert actual_calls == [
        "get_customer",
        "get_subscriptions",
    ]


@pytest.mark.asyncio
async def test_network_failure_does_not_stop_other_areas():

    customer_response = {
        "isError": False,
        "content": [{
            "type": "text",
            "text": """
            {
                "customer_id": "CUST-001",
                "name": "Alex Morgan",
                "region": "North",
                "contact_preference": "email"
            }
            """,
        }],
    }

    subscriptions_response = {
        "isError": False,
        "content": [{
            "type": "text",
            "text": """
            {
                "customer_id": "CUST-001",
                "subscription_count": 2,
                "subscriptions": [
                    {
                        "subscription_id": "SUB-001",
                        "customer_id": "CUST-001",
                        "service_type": "broadband",
                        "plan": "Fiber 1Gbps",
                        "status": "active",
                        "network_area_id": "AREA-001"
                    },
                    {
                        "subscription_id": "SUB-002",
                        "customer_id": "CUST-001",
                        "service_type": "mobile",
                        "plan": "Unlimited 5G",
                        "status": "active",
                        "network_area_id": "AREA-002"
                    }
                ]
            }
            """,
        }],
    }

    service_unavailable_response = {
        "isError": False,
        "content": [{
            "type": "text",
            "text": """
            {
                "error": "SERVICE_UNAVAILABLE",
                "message": "Service temporarily unavailable"
            }
            """,
        }],
    }

    area_001_incidents = {
        "isError": False,
        "content": [{
            "type": "text",
            "text": """
            {
                "network_area_id": "AREA-001",
                "incident_count": 0,
                "incidents": []
            }
            """,
        }],
    }

    area_002_health = {
        "isError": False,
        "content": [{
            "type": "text",
            "text": """
            {
                "network_area_id": "AREA-002",
                "region": "North",
                "technology": "5G",
                "health_status": "healthy",
                "utilization_percent": 65,
                "latency_ms": 25,
                "packet_loss_percent": 0.1,
                "last_updated": "2026-12-02T21:30:00Z"
            }
            """,
        }],
    }

    area_002_incidents = {
        "isError": False,
        "content": [{
            "type": "text",
            "text": """
            {
                "network_area_id": "AREA-002",
                "incident_count": 0,
                "incidents": []
            }
            """,
        }],
    }

    @asynccontextmanager
    async def mock_mcp_session(access_token):
        yield object()

    with (
        patch(
            "app.services.investigation_service.open_mcp_session",
            side_effect=mock_mcp_session,
        ),
        patch(
            "app.services.investigation_service.call_mcp_tool",
            new_callable=AsyncMock,
        ) as mock_call_tool,
    ):
        mock_call_tool.side_effect = [
            customer_response,
            subscriptions_response,
            service_unavailable_response,
            area_001_incidents,
            area_002_health,
            area_002_incidents,
        ]

        report = await investigate_customer(
            customer_id="CUST-001",
            access_token="test-access-token",
        )

    assert report.execution_status.value == "COMPLETED"
    assert report.outcome_status.value == "PARTIAL"

    assert report.sources.attempted == 6
    assert report.sources.successful == 5
    assert report.sources.failed == 1

    assert len(report.findings.network_health) == 1
    assert report.findings.network_health[0].network_area_id == "AREA-002"

    assert report.findings.incidents == []

    assert len(report.failures) == 1
    assert report.failures[0].source == "network_health:AREA-001"
    assert report.failures[0].error_code.value == "SERVICE_UNAVAILABLE"

    assert mock_call_tool.await_count == 6

@pytest.mark.asyncio
async def test_mcp_session_initialization_failure_returns_failed_report():

    @asynccontextmanager
    async def mock_mcp_session(access_token):
        raise RuntimeError("Simulated session initialization failure")
        yield object()

    with (
        patch(
            "app.services.investigation_service.open_mcp_session",
            side_effect=mock_mcp_session,
        ),
        patch(
            "app.services.investigation_service.call_mcp_tool",
            new_callable=AsyncMock,
        ) as mock_call_tool,
    ):
        report = await investigate_customer(
            customer_id="CUST-001",
            access_token="test-access-token",
        )

    assert report.execution_status.value == "FAILED"
    assert report.outcome_status.value == "FAILED"

    assert report.sources.attempted == 0
    assert report.sources.successful == 0
    assert report.sources.failed == 0

    assert report.findings.customer is None
    assert report.orchestration_failure is not None
    assert report.orchestration_failure.source == "orchestration"

    mock_call_tool.assert_not_awaited()

@pytest.mark.asyncio
async def test_mcp_session_cleanup_failure_preserves_findings():

    @asynccontextmanager
    async def mock_mcp_session(access_token):
        try:
            yield object()
        finally:
            raise RuntimeError("Simulated session cleanup failure")

    with (
        patch(
            "app.services.investigation_service.open_mcp_session",
            side_effect=mock_mcp_session,
        ),
        patch(
            "app.services.investigation_service.call_mcp_tool",
            new_callable=AsyncMock,
        ) as mock_call_tool,
    ):
        mock_call_tool.side_effect = [
            CUSTOMER_RESPONSE,
            EMPTY_SUBSCRIPTIONS_RESPONSE,
        ]

        report = await investigate_customer(
            customer_id="CUST-010",
            access_token="test-access-token",
        )

    assert report.execution_status.value == "FAILED"
    assert report.outcome_status.value == "PARTIAL"

    # Successfully retrieved findings must survive cleanup failure.
    assert report.findings.customer is not None
    assert report.findings.customer.customer_id == "CUST-010"
    assert report.findings.subscriptions == []

    # No fabricated source failures.
    assert report.sources.attempted == 2
    assert report.sources.successful == 2
    assert report.sources.failed == 0
    assert report.failures == []

    # Cleanup failure is recorded separately.
    assert report.orchestration_failure is not None
    assert report.orchestration_failure.source == "orchestration"

    assert mock_call_tool.await_count == 2
