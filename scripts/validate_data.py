
import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "operational"


def load_dataset(filename, key):
    path = DATA_DIR / filename

    with path.open(encoding="utf-8") as file:
        data = json.load(file)

    if key not in data or not isinstance(data[key], list):
        raise ValueError(f"{filename}: missing or invalid '{key}' collection")

    return data[key]


def check_unique(records, field, dataset_name, errors):
    values = [record[field] for record in records]
    duplicates = {value for value in values if values.count(value) > 1}

    if duplicates:
        errors.append(f"{dataset_name}: duplicate {field}: {duplicates}")


def main():
    errors = []

    customers = load_dataset("customers.json", "customers")
    subscriptions = load_dataset("subscriptions.json", "subscriptions")
    networks = load_dataset("network_areas.json", "network_areas")
    incidents = load_dataset("incidents.json", "incidents")

    # Unique identifiers
    check_unique(customers, "customer_id", "Customers", errors)
    check_unique(subscriptions, "subscription_id", "Subscriptions", errors)
    check_unique(networks, "network_area_id", "Networks", errors)
    check_unique(incidents, "incident_id", "Incidents", errors)

    customer_ids = {x["customer_id"] for x in customers}
    network_ids = {x["network_area_id"] for x in networks}

    # Subscription relationships
    for subscription in subscriptions:
        if subscription["customer_id"] not in customer_ids:
            errors.append(
                f"{subscription['subscription_id']}: "
                "customer does not exist"
            )

        if subscription["network_area_id"] not in network_ids:
            errors.append(
                f"{subscription['subscription_id']}: "
                "network area does not exist"
            )

        if subscription["status"] not in {
            "active", "inactive", "suspended"
        }:
            errors.append(
                f"{subscription['subscription_id']}: invalid status"
            )

    # Incident relationships and status consistency
    for incident in incidents:
        if incident["network_area_id"] not in network_ids:
            errors.append(
                f"{incident['incident_id']}: network area does not exist"
            )

        if incident["status"] not in {"open", "resolved", "closed"}:
            errors.append(
                f"{incident['incident_id']}: invalid status"
            )

        if incident["status"] == "open" and incident["resolved_at"] is not None:
            errors.append(
                f"{incident['incident_id']}: open incident has resolved_at"
            )

        if incident["status"] in {"resolved", "closed"} and incident["resolved_at"] is None:
            errors.append(
                f"{incident['incident_id']}: closed/resolved incident "
                "is missing resolved_at"
            )

    # Network metric validation
    for network in networks:
        if network["health_status"] not in {"healthy", "degraded"}:
            errors.append(
                f"{network['network_area_id']}: invalid health status"
            )

        for field in ("utilization_percent", "packet_loss_percent"):
            value = network[field]
            if not isinstance(value, (int, float)) or not 0 <= value <= 100:
                errors.append(
                    f"{network['network_area_id']}: invalid {field}"
                )

        if not isinstance(network["latency_ms"], (int, float)) or network["latency_ms"] < 0:
            errors.append(
                f"{network['network_area_id']}: invalid latency"
            )

    print("=== Telecom Operational Data Validation ===")
    print(f"Customers:      {len(customers)}")
    print(f"Subscriptions:  {len(subscriptions)}")
    print(f"Network areas:  {len(networks)}")
    print(f"Incidents:      {len(incidents)}")

    if errors:
        print(f"\nFAILED: {len(errors)} validation error(s)")
        for error in errors:
            print(f"- {error}")
        raise SystemExit(1)

    print("\nSUCCESS: All integrity checks passed.")


if __name__ == "__main__":
    main()
