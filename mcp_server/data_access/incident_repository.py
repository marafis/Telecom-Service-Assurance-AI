import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]

NETWORK_FILE = (
        PROJECT_ROOT
        / "data"
        / "operational"
        / "incidents.json"
)

def get_incidents_by_network_area(network_area_id: str) -> list[dict]:
    """
    Retrieve all incidents for a specific network area.
    """

    with NETWORK_FILE.open(encoding="utf-8") as file:
        data = json.load(file)

    return [
        incident
        for incident in data["incidents"]
        if incident["network_area_id"] == network_area_id
    ]