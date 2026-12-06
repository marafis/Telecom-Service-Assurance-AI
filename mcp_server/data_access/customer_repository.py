
import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]

CUSTOMERS_FILE = (
        PROJECT_ROOT
        / "data"
        / "operational"
        / "customers.json"
)


def get_customer_by_id(customer_id: str) -> dict | None:
    """
    Retrieve a customer from the operational data source.

    Returns the customer record or None if not found.
    """

    with CUSTOMERS_FILE.open(encoding="utf-8") as file:
        data = json.load(file)

    for customer in data["customers"]:
        if customer["customer_id"] == customer_id:
            return customer

    return None
