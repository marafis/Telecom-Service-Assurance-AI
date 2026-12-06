
import json
from enum import Enum
from typing import Any

from pydantic import ValidationError

from app.reports.models import (
    CustomerFinding,
    FailureCode,
    IncidentFinding,
    NetworkHealthFinding,
    SubscriptionFinding,
)


SOURCE_MODELS = {
    "customer": CustomerFinding,
    "subscription": SubscriptionFinding,
    "network_health": NetworkHealthFinding,
    "incident": IncidentFinding,
}


class ResponseStatus(str, Enum):
    SUCCESS = "SUCCESS"
    ACCESS_DENIED = "ACCESS_DENIED"
    NOT_FOUND = "NOT_FOUND"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    UNKNOWN_ERROR = "UNKNOWN_ERROR"


class NormalizedResponse:

    def __init__(
            self,
            status: ResponseStatus,
            data: dict[str, Any] | None = None,
            error_code: FailureCode | None = None,
            message: str | None = None,
    ):
        self.status = status
        self.data = data
        self.error_code = error_code
        self.message = message

    @property
    def successful(self) -> bool:
        return self.status == ResponseStatus.SUCCESS


def _error_response(
        status: ResponseStatus,
        error_code: FailureCode,
        message: str,
) -> NormalizedResponse:
    return NormalizedResponse(
        status=status,
        error_code=error_code,
        message=message,
    )


def _normalize_error(error: Any) -> NormalizedResponse:
    """
    Convert known business error codes into safe responses.

    Never expose internal authorization or exception details.
    """

    if not isinstance(error, str):
        return _error_response(
            ResponseStatus.UNKNOWN_ERROR,
            FailureCode.UNKNOWN_ERROR,
            "The operational service returned an error.",
        )

    raw_error = error.strip().upper()

    if raw_error == "ACCESS_DENIED":
        return _error_response(
            ResponseStatus.ACCESS_DENIED,
            FailureCode.ACCESS_DENIED,
            "Access to this operational information was denied.",
        )

    if raw_error in {
        "CUSTOMER_NOT_FOUND",
        "NETWORK_AREA_NOT_FOUND",
    }:
        return _error_response(
            ResponseStatus.NOT_FOUND,
            FailureCode.NOT_FOUND,
            "The requested operational resource was not found.",
        )

    # Temporary compatibility handling for ADK error envelopes.
    # This will later be replaced with typed exception handling.
    if raw_error.startswith("MCP TOOL EXECUTION FAILED"):
        return _error_response(
            ResponseStatus.SERVICE_UNAVAILABLE,
            FailureCode.SERVICE_UNAVAILABLE,
            "The operational service is temporarily unavailable.",
        )

    if raw_error == "SERVICE_UNAVAILABLE":
        return _error_response(
            ResponseStatus.SERVICE_UNAVAILABLE,
            FailureCode.SERVICE_UNAVAILABLE,
            "The operational service is temporarily unavailable.",
        )

    if raw_error.startswith("UNEXPECTED ERROR"):
        return _error_response(
            ResponseStatus.UNKNOWN_ERROR,
            FailureCode.UNKNOWN_ERROR,
            "An unexpected error occurred while retrieving information.",
        )

    return _error_response(
        ResponseStatus.UNKNOWN_ERROR,
        FailureCode.UNKNOWN_ERROR,
        "The operational service returned an error.",
    )





def _normalize_business_payload(
        payload: dict[str, Any],
        source: str,
        expected_resource_id: str | None = None,
) -> NormalizedResponse:
    """
    Validate the business payload against its expected
    Pydantic model and cross-record consistency rules.
    """

    if "error" in payload:
        return _normalize_error(payload["error"])

    model = SOURCE_MODELS[source]

    try:

        if source == "subscription":
            records = payload.get("subscriptions")
            expected_count = payload.get("subscription_count")
            record_model = SubscriptionFinding

            customer_id = payload.get("customer_id")

            if not isinstance(customer_id, str) or not customer_id.strip():
                raise ValueError("Invalid customer_id.")

            if (
                    expected_resource_id is not None
                    and customer_id != expected_resource_id
            ):
                raise ValueError("Customer identifier mismatch.")

        elif source == "incident":
            records = payload.get("incidents")
            expected_count = payload.get("incident_count")
            record_model = IncidentFinding

            network_area_id = payload.get("network_area_id")

            if (
                    not isinstance(network_area_id, str)
                    or not network_area_id.strip()
            ):
                raise ValueError("Invalid network_area_id.")

            if (
                    expected_resource_id is not None
                    and network_area_id != expected_resource_id
            ):
                raise ValueError("Network area identifier mismatch.")

        else:
            records = None
            expected_count = None
            record_model = None

        if source in {"subscription", "incident"}:

            if not isinstance(records, list):
                raise ValueError("Expected a list of records.")

            if (
                    type(expected_count) is not int
                    or expected_count != len(records)
            ):
                raise ValueError("Record count does not match.")

            for record in records:
                validated_record = record_model.model_validate(record)

                if source == "subscription":
                    if validated_record.customer_id != customer_id:
                        raise ValueError(
                            "Subscription belongs to another customer."
                        )

                elif source == "incident":
                    if validated_record.network_area_id != network_area_id:
                        raise ValueError(
                            "Incident belongs to another network area."
                        )

        else:
            validated_record = model.model_validate(payload)

            if source == "customer" and expected_resource_id is not None:
                if validated_record.customer_id != expected_resource_id:
                    raise ValueError("Customer identifier mismatch.")

            if source == "network_health" and expected_resource_id is not None:
                if validated_record.network_area_id != expected_resource_id:
                    raise ValueError("Network area identifier mismatch.")

    except (ValidationError, ValueError, TypeError):
        return _error_response(
            ResponseStatus.INVALID_RESPONSE,
            FailureCode.INVALID_RESPONSE,
            "The operational service returned data that does not match its expected contract.",
        )

    return NormalizedResponse(
        status=ResponseStatus.SUCCESS,
        data=payload,
    )


def normalize_mcp_response(
        response: Any,
        source: str,
        expected_resource_id: str | None = None,
) -> NormalizedResponse:
    """
    Convert an ADK MCP tool response into a controlled
    business-level response.

    Supported sources:
        customer
        subscription
        network_health
        incident

    expected_resource_id:
        Optional trusted identifier used to verify that
        returned data belongs to the requested resource.
    """

    if source not in SOURCE_MODELS:
        return _error_response(
            ResponseStatus.INVALID_RESPONSE,
            FailureCode.INVALID_RESPONSE,
            "Unknown operational data source.",
        )

    if (
            expected_resource_id is not None
            and (
            not isinstance(expected_resource_id, str)
            or not expected_resource_id.strip()
    )
    ):
        return _error_response(
            ResponseStatus.INVALID_RESPONSE,
            FailureCode.INVALID_RESPONSE,
            "Invalid expected resource identifier.",
        )

    # ADK may return a structured error dictionary when
    # MCP execution raises an exception.
    if not isinstance(response, dict):
        return _error_response(
            ResponseStatus.INVALID_RESPONSE,
            FailureCode.INVALID_RESPONSE,
            "The operational service returned an invalid response.",
        )

    if response.get("error"):
        return _normalize_error(response["error"])

    # MCP protocol-level tool failure.
    if response.get("isError") is True:
        return _error_response(
            ResponseStatus.UNKNOWN_ERROR,
            FailureCode.UNKNOWN_ERROR,
            "The operational tool reported an execution error.",
        )

    # MCP structured content, if provided.

    structured_content = response.get("structuredContent")

    if structured_content is not None:
        if not isinstance(structured_content, dict):
            return _error_response(
                ResponseStatus.INVALID_RESPONSE,
                FailureCode.INVALID_RESPONSE,
                "The operational service returned invalid structured data.",
            )

        # MCP SDK response may wrap business JSON inside "result".
        if "result" in structured_content:
            result = structured_content["result"]

            if not isinstance(result, str):
                return _error_response(
                    ResponseStatus.INVALID_RESPONSE,
                    FailureCode.INVALID_RESPONSE,
                    "The operational service returned an invalid result format.",
                )

            try:
                payload = json.loads(result)
            except (json.JSONDecodeError, TypeError):
                return _error_response(
                    ResponseStatus.INVALID_RESPONSE,
                    FailureCode.INVALID_RESPONSE,
                    "The operational service returned malformed JSON.",
                )

            if not isinstance(payload, dict):
                return _error_response(
                    ResponseStatus.INVALID_RESPONSE,
                    FailureCode.INVALID_RESPONSE,
                    "The operational service returned an invalid data structure.",
                )

            return _normalize_business_payload(
                payload,
                source,
                expected_resource_id,
            )

        # Also support a direct structured business payload.
        return _normalize_business_payload(
            structured_content,
            source,
            expected_resource_id,
        )


    # Current MCP tools return JSON strings in TextContent.
    content = response.get("content")

    if not isinstance(content, list) or not content:
        return _error_response(
            ResponseStatus.INVALID_RESPONSE,
            FailureCode.INVALID_RESPONSE,
            "The operational service returned no usable content.",
        )

    text_parts = []

    for item in content:

        if not isinstance(item, dict):
            continue

        if (
                item.get("type") == "text"
                and isinstance(item.get("text"), str)
        ):
            text_parts.append(item["text"])

    if len(text_parts) != 1:
        return _error_response(
            ResponseStatus.INVALID_RESPONSE,
            FailureCode.INVALID_RESPONSE,
            "The operational service returned an unexpected response format.",
        )

    try:
        payload = json.loads(text_parts[0])

    except (json.JSONDecodeError, TypeError):
        return _error_response(
            ResponseStatus.INVALID_RESPONSE,
            FailureCode.INVALID_RESPONSE,
            "The operational service returned malformed JSON.",
        )

    if not isinstance(payload, dict):
        return _error_response(
            ResponseStatus.INVALID_RESPONSE,
            FailureCode.INVALID_RESPONSE,
            "The operational service returned an invalid data structure.",
        )

    return _normalize_business_payload(
        payload,
        source,
        expected_resource_id,
    )
