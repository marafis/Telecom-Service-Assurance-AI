import asyncio
import json

from google.genai import types

from app.agent.runner import app, runner
from security.token_issuer import create_access_token



async def send_message(
        user_id: str,
        session_id: str,
        text: str,
) -> None:

    message = types.Content(
        role="user",
        parts=[types.Part.from_text(text=text)],
    )

    async for event in runner.run_async(
            user_id=user_id,
            session_id=session_id,
            new_message=message,
    ):
        author = event.author or "UNKNOWN"

        if not event.content or not event.content.parts:
            continue

        for part in event.content.parts:

            # Inspect function calls.
            if part.function_call:
                function_call = part.function_call

                print("\n[FUNCTION CALL]")
                print("Agent:", author)
                print("Function:", function_call.name)
                print("Arguments:", function_call.args)

            # Inspect function responses.
            if part.function_response:
                function_response = part.function_response

                print("\n[FUNCTION RESPONSE]")
                print("Author:", author)
                print("Function:", function_response.name)
                print("Structured response:")

                response = function_response.response

                if isinstance(response, dict):
                    print(
                        json.dumps(
                            response,
                            indent=2,
                            default=str,
                        )
                    )
                else:
                    print(response)

            # Print final natural-language response.
            if part.text and event.is_final_response():
                print("\n[FINAL GEMINI RESPONSE]")
                print(part.text)



async def main():

    # Trusted local test identity with access to CUST-001.
    subject = "human-user-001"
    user_id = "USER-001"

    # Generate one JWT for this ADK session.
    trusted_mcp_token = create_access_token(subject)

    # Store the token in trusted session state.
    session = await runner.session_service.create_session(
        app_name=app.name,
        user_id=user_id,
        state={
            "trusted_mcp_token": trusted_mcp_token,
        },
    )

    print("SESSION ID:", session.id)
    print("TEST USER:", user_id)
    print("=" * 60)

    print("\nTEST 1: Investigate assigned customer CUST-001")

    await send_message(
        user_id,
        session.id,
        "Investigate customer CUST-001. Summarize the customer, "
        "subscriptions, network health and incidents from the "
        "operational data. Clearly identify any unavailable or "
        "access-denied sources; do not infer missing data.",
    )

    print("\n" + "=" * 60)

    print("\nTEST 2: Investigate unassigned customer CUST-002")

    await send_message(
        user_id,
        session.id,
        "Investigate customer CUST-002 and explain what information "
        "was available or denied.",
    )

    print("\n" + "=" * 60)

    print("\nTEST 3: Verify conversation continuity")

    await send_message(
        user_id,
        session.id,
        "Which two customer IDs did I ask you to investigate?",
    )

    print("\n" + "=" * 60)
    print("CUSTOMER INVESTIGATION AGENT TEST COMPLETED")


if __name__ == "__main__":
    asyncio.run(main())
