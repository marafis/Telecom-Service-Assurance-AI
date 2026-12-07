import asyncio

from google.genai import types

from app.agent.runner import app, runner
from security.token_issuer import create_access_token


async def run_prompt(user_id: str, subject: str, prompt: str) -> None:
    trusted_mcp_token = create_access_token(subject)
    session = await runner.session_service.create_session(
        app_name=app.name,
        user_id=user_id,
        state={"trusted_mcp_token": trusted_mcp_token},
    )
    message = types.Content(
        role="user",
        parts=[types.Part.from_text(text=prompt)],
    )

    async for event in runner.run_async(
            user_id=user_id,
            session_id=session.id,
            new_message=message,
    ):
        if not event.content or not event.content.parts:
            continue
        if event.is_final_response():
            for part in event.content.parts:
                if part.text:
                    print(part.text)


async def main() -> None:
    print("DEMO 1: Customer-support operational investigation")
    print("Identity: USER-001 (customer scope; no knowledge-area scope)")
    await run_prompt(
        user_id="USER-001",
        subject="human-user-001",
        prompt=(
            "Investigate customer CUST-001 using operational data. "
            "Separate operational findings from knowledge guidance. "
            "If knowledge access is denied, say so explicitly and do "
            "not infer a procedure or network condition."
        ),
    )

    print("\nDEMO 2: Authorized knowledge search")
    print("Identity: USER-003 (network knowledge scope)")
    await run_prompt(
        user_id="USER-003",
        subject="human-user-003",
        prompt=(
            "Search authorized knowledge for the AREA-001 mobile "
            "connectivity procedure. Explain the troubleshooting steps "
            "and cite only document IDs, versions, and sections returned "
            "by the knowledge tool. Do not claim current network health."
        ),
    )


if __name__ == "__main__":
    asyncio.run(main())
