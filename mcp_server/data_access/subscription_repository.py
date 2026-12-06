
import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]

SUBSCRIPTIONS_FILE = (
        PROJECT_ROOT
        / "data"
        / "operational"
        / "subscriptions.json"
)


def get_subscriptions_by_customer_id(customer_id: str) -> list[dict]:
    """
    Retrieve all subscriptions belonging to a customer.
    """

    with SUBSCRIPTIONS_FILE.open(encoding="utf-8") as file:
        data = json.load(file)

    return [
        subscription
        for subscription in data["subscriptions"]
        if subscription["customer_id"] == customer_id
    ]
