"""Named port reference points from the NGA World Port Index, 25th edition."""
import csv
from functools import lru_cache
from pathlib import Path

REFERENCE_PATH = Path(__file__).resolve().parents[2] / "datasets" / "port_locations_wpi.csv"


@lru_cache(maxsize=1)
def port_locations() -> dict[str, dict]:
    with REFERENCE_PATH.open(encoding="utf-8", newline="") as file:
        return {
            row["name"].casefold(): {
                "port_name": row["name"], "latitude": float(row["latitude"]),
                "longitude": float(row["longitude"]), "is_verified": True,
                "source": f"NGA WPI 25 #{row['wpi_index']}" + (f" ({row['reference_name']})" if row.get("reference_name") else ""),
            }
            for row in csv.DictReader(file)
        }


def reference_for_port(name: str) -> dict | None:
    from app.agents.route_agent.geography import port_key, valid_coordinates
    record = port_locations().get(port_key(name))
    if record and valid_coordinates(record["latitude"], record["longitude"]):
        return dict(record)
    return None
