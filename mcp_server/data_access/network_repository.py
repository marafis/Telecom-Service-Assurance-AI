import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]

NETWORK_FILE = (
        PROJECT_ROOT
        / "data"
        / "operational"
        / "network_areas.json"
)

def get_network_area_by_id(network_area_id: str) -> dict | None:
    """
    Retrieve a network area by its ID.
    """

    with NETWORK_FILE.open(encoding="utf-8") as file:
        data = json.load(file)

    for network_area in data["network_areas"]:
        if network_area["network_area_id"] == network_area_id:
            return network_area

    return None