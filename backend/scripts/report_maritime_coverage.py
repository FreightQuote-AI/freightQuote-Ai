"""Report reference-based map coverage without modifying the active database."""
import argparse
import csv
from collections import Counter
from contextlib import nullcontext
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text
from app.database.session import SessionLocal
from app.agents.route_agent.port_reference import reference_for_port
from app.agents.route_agent.estimated_geography import estimate_track


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    with SessionLocal() as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        rows = db.execute(text("SELECT r.origin, r.destination FROM dataset_routes r "
                               "JOIN route_datasets d ON d.id = r.dataset_id WHERE d.is_active = true")).all()
        pairs = Counter(rows)
        db.rollback()
    output = args.output.open("w", encoding="utf-8", newline="") if args.output else nullcontext(sys.stdout)
    with output as file:
        writer = csv.writer(file)
        writer.writerow(["origin", "destination", "route_records", "reference_geometry_status", "missing_reference_ports"])
        for (origin, destination), count in sorted(pairs.items()):
            a, b = reference_for_port(origin), reference_for_port(destination)
            missing = [name for name, ref in [(origin, a), (destination, b)] if not ref]
            status = "MISSING_REFERENCE" if missing else "ESTIMATED" if estimate_track(
                (a["latitude"], a["longitude"]), (b["latitude"], b["longitude"])) else "SCHEMATIC"
            writer.writerow([origin, destination, count, status, "; ".join(missing)])


if __name__ == "__main__":
    main()
