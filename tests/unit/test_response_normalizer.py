
import json

from app.reports.models import FailureCode
from app.reports.response_normalizer import (
    ResponseStatus,
    normalize_mcp_response,
)


def text_response(payload):
    return {
        "content": [
            {
                "type": "text",
                "text": json.dumps(payload),
            }
        ],
        "isError": False,
    }


def test_normalize_successful_customer_response():
    response = text_response({
        "customer_id": "CUST-001",
        "name": "Alex Morgan",
        "region": "North",
        "contact_preference": "email",
    })

    result = normalize_mcp_response(response, source="customer")

    assert result.status == ResponseStatus.SUCCESS
    assert result.data["customer_id"] == "CUST-001"
    assert result.successful


def test_normalize_empty_subscriptions_successfully():
    response = text_response({
        "customer_id": "CUST-010",
        "subscription_count": 0,
        "subscriptions": [],
    })

    result = normalize_mcp_response(response, source="subscription")

    assert result.status == ResponseStatus.SUCCESS
    assert result.data["subscriptions"] == []


def test_normalize_access_denied():
    response = text_response({
        "error": "ACCESS_DENIED",
        "message": "Internal authorization details",
    })

    result = normalize_mcp_response(response, source="customer")

    assert result.status == ResponseStatus.ACCESS_DENIED
    assert result.error_code == FailureCode.ACCESS_DENIED
    assert "Internal authorization details" not in result.message


def test_normalize_customer_not_found():
    response = text_response({
        "error": "CUSTOMER_NOT_FOUND",
    })

    result = normalize_mcp_response(response, source="customer")

    assert result.status == ResponseStatus.NOT_FOUND
    assert result.error_code == FailureCode.NOT_FOUND


def test_normalize_malformed_json():
    response = {
        "content": [
            {
                "type": "text",
                "text": "{invalid json",
            }
        ],
        "isError": False,
    }

    result = normalize_mcp_response(response, source="customer")

    assert result.status == ResponseStatus.INVALID_RESPONSE


def test_normalize_mcp_protocol_error():
    response = {
        "content": [],
        "isError": True,
    }

    result = normalize_mcp_response(response, source="customer")

    assert result.status == ResponseStatus.UNKNOWN_ERROR


def test_normalize_adk_transport_error():
    response = {
        "error": "MCP tool execution failed: connection refused"
    }

    result = normalize_mcp_response(response, source="customer")

    assert result.status == ResponseStatus.SERVICE_UNAVAILABLE
    assert "connection refused" not in result.message


def test_normalize_unexpected_response_type():
    result = normalize_mcp_response(
        "unexpected response",
        source="customer",
    )

    assert result.status == ResponseStatus.INVALID_RESPONSE


def test_normalize_customer_missing_required_field():
    response = text_response({
        "name": "Alex Morgan",
        "region": "North",
        "contact_preference": "email",
    })

    result = normalize_mcp_response(response, source="customer")

    assert result.status == ResponseStatus.INVALID_RESPONSE
    assert result.error_code == FailureCode.INVALID_RESPONSE


def test_normalize_network_negative_latency():
    response = text_response({
        "network_area_id": "AREA-001",
        "region": "North",
        "technology": "Fiber",
        "health_status": "degraded",
        "utilization_percent": 94,
        "latency_ms": -15,
        "packet_loss_percent": 3.5,
        "last_updated": "2026-12-02T21:30:00Z",
    })

    result = normalize_mcp_response(
        response,
        source="network_health",
    )

    assert result.status == ResponseStatus.INVALID_RESPONSE
    assert result.error_code == FailureCode.INVALID_RESPONSE


def test_normalize_subscription_count_mismatch():
    response = text_response({
        "customer_id": "CUST-001",
        "subscription_count": 2,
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
    })

    result = normalize_mcp_response(
        response,
        source="subscription",
    )

    assert result.status == ResponseStatus.INVALID_RESPONSE
    assert result.error_code == FailureCode.INVALID_RESPONSE


def test_normalize_subscription_customer_mismatch():
    response = text_response({
        "customer_id": "CUST-001",
        "subscription_count": 1,
        "subscriptions": [
            {
                "subscription_id": "SUB-009",
                "customer_id": "CUST-999",
                "service_type": "broadband",
                "plan": "Fiber 1Gbps",
                "status": "active",
                "network_area_id": "AREA-001",
            }
        ],
    })

    result = normalize_mcp_response(
        response,
        source="subscription",
        expected_resource_id="CUST-001",
    )

    assert result.status == ResponseStatus.INVALID_RESPONSE
    assert result.error_code == FailureCode.INVALID_RESPONSE


def structured_result_response(payload):
    return {
        "content": [],
        "structuredContent": {
            "result": json.dumps(payload),
        },
        "isError": False,
        "resultType": "complete",
    }


def test_normalize_mcp_structured_result_success():
    response = structured_result_response({
        "network_area_id": "AREA-003",
        "region": "East",
        "technology": "5G",
        "health_status": "degraded",
        "utilization_percent": 89,
        "latency_ms": 72,
        "packet_loss_percent": 2.8,
        "last_updated": "2026-12-02T21:20:00Z",
    })

    result = normalize_mcp_response(
        response,
        source="network_health",
        expected_resource_id="AREA-003",
    )

    assert result.status == ResponseStatus.SUCCESS
    assert result.data["network_area_id"] == "AREA-003"


def test_normalize_mcp_structured_result_access_denied():
    response = structured_result_response({
        "error": "ACCESS_DENIED",
        "message": "Internal authorization details",
    })

    result = normalize_mcp_response(
        response,
        source="network_health",
    )

    assert result.status == ResponseStatus.ACCESS_DENIED
    assert result.error_code == FailureCode.ACCESS_DENIED
    assert "Internal authorization details" not in result.message


def test_normalize_mcp_structured_result_malformed_json():
    response = {
        "structuredContent": {
            "result": "{invalid json",
        },
        "content": [],
        "isError": False,
    }

    result = normalize_mcp_response(
        response,
        source="customer",
    )

    assert result.status == ResponseStatus.INVALID_RESPONSE


def test_normalize_mcp_structured_result_invalid_type():
    response = {
        "structuredContent": {
            "result": {"customer_id": "CUST-001"},
        },
        "content": [],
        "isError": False,
    }

    result = normalize_mcp_response(
        response,
        source="customer",
    )

    assert result.status == ResponseStatus.INVALID_RESPONSE


def test_normalize_direct_structured_content():
    response = {
        "structuredContent": {
            "customer_id": "CUST-001",
            "name": "Alex Morgan",
            "region": "North",
            "contact_preference": "email",
        },
        "content": [],
        "isError": False,
    }

    result = normalize_mcp_response(
        response,
        source="customer",
    )

    assert result.status == ResponseStatus.SUCCESS
    assert result.data["customer_id"] == "CUST-001"
