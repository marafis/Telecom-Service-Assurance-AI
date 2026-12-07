import json
import logging
from typing import Any

from google.adk.tools import ToolContext

from app.services.mcp_client import call_mcp_tool, open_mcp_session


logger = logging.getLogger(__name__)


def _error(status: str, message: str) -> dict[str, Any]:
    return {
        "status": status,
        "message": message,
        "result_count": 0,
        "results": [],
    }


def _decode_payload(response: Any) -> dict[str, Any] | None:
    if not isinstance(response, dict) or response.get("isError") is True:
        return None

    structured = response.get("structuredContent")
    if structured is not None:
        if not isinstance(structured, dict):
            return None
        if "result" not in structured:
            return structured
        raw_payload = structured["result"]
        if not isinstance(raw_payload, str):
            return None
    else:
        content = response.get("content")
        if not isinstance(content, list):
            return None

        text_parts = [
            item["text"]
            for item in content
            if (
                isinstance(item, dict)
                and item.get("type") == "text"
                and isinstance(item.get("text"), str)
            )
        ]
        if len(text_parts) != 1:
            return None
        raw_payload = text_parts[0]

    try:
        payload = json.loads(raw_payload)
    except (json.JSONDecodeError, TypeError):
        return None

    return payload if isinstance(payload, dict) else None


def normalize_knowledge_response(response: Any) -> dict[str, Any]:
    """Validate an MCP knowledge response and expose only grounded evidence."""

    payload = _decode_payload(response)
    if payload is None:
        return _error(
            "INVALID_RESPONSE",
            "The knowledge service returned an invalid response.",
        )

    error_code = payload.get("error")
    if error_code == "ACCESS_DENIED":
        return _error(
            "ACCESS_DENIED",
            "You are not authorized to access knowledge for this request.",
        )
    if error_code in {
        "KNOWLEDGE_RETRIEVAL_FAILED",
        "INTERNAL_ERROR",
    }:
        return _error(
            "UNAVAILABLE",
            "The knowledge service is temporarily unavailable.",
        )
    if error_code == "INVALID_REQUEST":
        return _error(
            "INVALID_REQUEST",
            "The knowledge search request is invalid.",
        )
    if error_code is not None:
        return _error(
            "INVALID_RESPONSE",
            "The knowledge service returned an unrecognized error.",
        )

    results = payload.get("results")
    result_count = payload.get("result_count")
    if (
            payload.get("status") != "SUCCESS"
            or not isinstance(results, list)
            or type(result_count) is not int
            or result_count != len(results)
    ):
        return _error(
            "INVALID_RESPONSE",
            "The knowledge service returned malformed evidence.",
        )

    validated_results = []
    required_fields = (
        "chunk_id",
        "document_id",
        "version",
        "network_area_id",
        "section_title",
        "content",
        "effective_from",
    )
    for item in results:
        if (
                not isinstance(item, dict)
                or any(
                    not isinstance(item.get(field), str)
                    or not item[field].strip()
                    for field in required_fields
                )
                or (
                    item.get("effective_until") is not None
                    and not isinstance(item.get("effective_until"), str)
                )
        ):
            return _error(
                "INVALID_RESPONSE",
                "The knowledge service returned malformed evidence.",
            )

        validated_results.append({
            field: item[field]
            for field in required_fields
        } | {
            "effective_until": item.get("effective_until"),
        })

    return {
        "status": "SUCCESS" if validated_results else "NO_RESULTS",
        "result_count": len(validated_results),
        "results": validated_results,
    }


async def search_knowledge_tool(
        query: str,
        tool_context: ToolContext,
        top_k: int = 5,
        network_area_id: str | None = None,
) -> dict[str, Any]:
    """Search authorized current knowledge using the trusted MCP session."""

    if not isinstance(query, str) or not query.strip():
        return _error("INVALID_REQUEST", "A knowledge query is required.")
    if type(top_k) is not int or not 1 <= top_k <= 10:
        return _error(
            "INVALID_REQUEST",
            "The knowledge result limit must be between 1 and 10.",
        )
    if network_area_id is not None and (
            not isinstance(network_area_id, str)
            or not network_area_id.strip()
    ):
        return _error(
            "INVALID_REQUEST",
            "The requested network area is invalid.",
        )

    trusted_token = tool_context.state.get("trusted_mcp_token")
    if not isinstance(trusted_token, str) or not trusted_token.strip():
        return _error(
            "ACCESS_DENIED",
            "A trusted authenticated MCP session is required.",
        )

    try:
        async with open_mcp_session(trusted_token) as session:
            arguments = {"query": query.strip(), "top_k": top_k}
            if network_area_id is not None:
                arguments["network_area_id"] = network_area_id
            response = await call_mcp_tool(
                session,
                "search_knowledge",
                arguments,
            )
    except Exception as exc:
        logger.error(
            "Knowledge search failed. Error type: %s",
            type(exc).__name__,
        )
        if getattr(exc, "status_code", None) in {401, 403}:
            return _error(
                "ACCESS_DENIED",
                "Authentication or authorization for knowledge search failed.",
            )
        return _error(
            "UNAVAILABLE",
            "The knowledge service is temporarily unavailable.",
        )

    return normalize_knowledge_response(response)
