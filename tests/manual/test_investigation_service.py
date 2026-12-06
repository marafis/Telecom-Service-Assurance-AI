
import asyncio
import json

from app.services.investigation_service import investigate_customer
from security.token_issuer import create_access_token


async def main():
    # USER-001 is a customer support agent.
    access_token = create_access_token("human-user-001")

    report = await investigate_customer(
        customer_id="CUST-001",
        access_token=access_token,
    )

    print("\nINVESTIGATION REPORT")
    print("=" * 60)

    print(
        json.dumps(
            report.model_dump(mode="json"),
            indent=2,
        )
    )

    print("\nVALIDATION")
    print("=" * 60)

    print("Execution status:", report.execution_status.value)
    print("Outcome status:", report.outcome_status.value)

    print("Sources attempted:", report.sources.attempted)
    print("Sources successful:", report.sources.successful)
    print("Sources failed:", report.sources.failed)

    print("Customer found:", report.findings.customer is not None)
    print("Subscriptions found:", len(report.findings.subscriptions or []))
    print("Network areas retrieved:", len(report.findings.network_health or []))
    print("Incidents retrieved:", len(report.findings.incidents or []))

    print("\nSOURCE FAILURES")
    for failure in report.failures:
        print(
            failure.source,
            "->",
            failure.error_code.value,
            "->",
            failure.message,
        )


if __name__ == "__main__":
    asyncio.run(main())
