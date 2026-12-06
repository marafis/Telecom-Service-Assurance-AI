from uuid import uuid4
from typing import Any

from app.services.mcp_client import (
    call_mcp_tool,
    open_mcp_session,
)
from app.reports.aggregator import aggregate_investigation
from app.reports.models import (
    FailureCode,
    SourceFailure,
)
from app.reports.response_normalizer import (
    NormalizedResponse,
    ResponseStatus,
    normalize_mcp_response,
)


def _unknown_failure(message: str) -> NormalizedResponse:
    return NormalizedResponse(
        status=ResponseStatus.UNKNOWN_ERROR,
        error_code=FailureCode.UNKNOWN_ERROR,
        message=message,
    )


def _orchestration_failure() -> SourceFailure:
    return SourceFailure(
        source="orchestration",
        error_code=FailureCode.UNKNOWN_ERROR,
        message="The investigation could not complete its execution.",
    )


async def _invoke_and_normalize(
        session: Any,
        tool_name: str,
        arguments: dict[str, str],
        source: str,
        expected_resource_id: str,
) -> NormalizedResponse:
    """
    Invoke one MCP tool and normalize its response.

    Unexpected exceptions are converted to safe source failures.
    Detailed exception information is deliberately not exposed.
    """

    try:
        response = await call_mcp_tool(
            session,
            tool_name,
            arguments,
        )

        return normalize_mcp_response(
            response=response,
            source=source,
            expected_resource_id=expected_resource_id,
        )

    except Exception:
        return _unknown_failure(
            "The operational service could not complete this request."
        )


async def investigate_customer(
        customer_id: str,
        access_token: str,
        investigation_id: str | None = None,
):
    """
    Investigate a customer using authenticated MCP tools.

    The access token must originate from trusted application
    authentication state, never from model-generated input.
    """

    if not investigation_id:
        investigation_id = str(uuid4())

    customer_response = None
    subscriptions_response = None

    network_health_responses = {}
    incident_responses = {}

    orchestration_failure = None

    try:
        async with open_mcp_session(access_token) as session:

            # Step 1: Retrieve customer.
            customer_response = await _invoke_and_normalize(
                session=session,
                tool_name="get_customer",
                arguments={"customer_id": customer_id},
                source="customer",
                expected_resource_id=customer_id,
            )

            # Continue only when customer retrieval succeeds.
            if customer_response.successful:

                # Step 2: Retrieve subscriptions.
                subscriptions_response = await _invoke_and_normalize(
                    session=session,
                    tool_name="get_subscriptions",
                    arguments={"customer_id": customer_id},
                    source="subscription",
                    expected_resource_id=customer_id,
                )

                # Network areas can only be discovered after a
                # successful subscription retrieval.
                if subscriptions_response.successful:

                    # Step 3: Discover unique network areas.
                    subscriptions = (
                        subscriptions_response.data["subscriptions"]
                    )

                    network_area_ids = list(dict.fromkeys(
                        item["network_area_id"]
                        for item in subscriptions
                    ))

                    # Step 4: Independently retrieve network health
                    # and incidents for each discovered network area.
                    for network_area_id in network_area_ids:

                        network_health_responses[network_area_id] = (
                            await _invoke_and_normalize(
                                session=session,
                                tool_name="get_network_health",
                                arguments={
                                    "network_area_id": network_area_id
                                },
                                source="network_health",
                                expected_resource_id=network_area_id,
                            )
                        )

                        incident_responses[network_area_id] = (
                            await _invoke_and_normalize(
                                session=session,
                                tool_name="get_incidents",
                                arguments={
                                    "network_area_id": network_area_id
                                },
                                source="incident",
                                expected_resource_id=network_area_id,
                            )
                        )

    except Exception:
        # Unexpected orchestration or session lifecycle failure.
        # Keep actual source responses intact and do not manufacture
        # source attempts for requests that were never made.
        orchestration_failure = _orchestration_failure()

    return aggregate_investigation(
        investigation_id,
        customer_response,
        subscriptions_response,
        network_health_responses,
        incident_responses,
        orchestration_failure=orchestration_failure,
    )
