"""Optional route_stops_json CSV column for sourced, ordered route records."""
import json
import math

from app.agents.route_agent.geography import port_key, valid_coordinates

ROLES = {"ORIGIN", "INTERMEDIATE_PORT", "TRANSSHIPMENT", "DESTINATION", "ROUTE_WAYPOINT"}


def parse_route_stops(value: object, origin: str, destination: str, transfers: int) -> list[dict]:
    if value is None or (isinstance(value, float) and math.isnan(value)) or value == "":
        return []
    rows = json.loads(value) if isinstance(value, str) else value
    if not isinstance(rows, list):
        raise ValueError("route_stops_json must contain a list.")
    parsed = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Each route stop must be an object.")
        role = row.get("port_role")
        name, source = row.get("port_name"), row.get("source")
        order, verified = row.get("sequence_order"), row.get("is_verified", False)
        lat, lon = row.get("latitude"), row.get("longitude")
        details = row.get("details")
        if (role not in ROLES or not isinstance(name, str) or not name.strip() or len(name) > 128
                or not isinstance(source, str) or not source.strip() or len(source) > 64
                or type(order) is not int or order < 1 or type(verified) is not bool):
            raise ValueError("Each stop needs a valid role, name, source, sequence and boolean verification state.")
        if (lat is not None or lon is not None or verified) and not valid_coordinates(lat, lon):
            raise ValueError("Stop coordinates must be valid WGS84 latitude and longitude.")
        if details is not None and not isinstance(details, dict):
            raise ValueError("Stop details must be a JSON object.")
        if verified and source.strip() == "verified_port_catalog":
            raise ValueError("Verified stops require a specific source reference.")
        transfer_reference = (details or {}).get("transfer_reference")
        if role == "TRANSSHIPMENT" and verified and not (isinstance(transfer_reference, str) and transfer_reference.strip()):
            raise ValueError("Verified transshipments require a transfer_reference in details.")
        parsed.append(dict(sequence_order=order, port_name=name.strip(), port_role=role,
                           latitude=lat, longitude=lon, is_verified=verified, source=source.strip(), details=details))
    if not parsed:
        return []
    parsed.sort(key=lambda s: s["sequence_order"])
    if len({s["sequence_order"] for s in parsed}) != len(parsed):
        raise ValueError("Stop sequence numbers must be unique.")
    if (parsed[0]["port_role"] != "ORIGIN" or parsed[-1]["port_role"] != "DESTINATION"
            or port_key(parsed[0]["port_name"]) != port_key(origin)
            or port_key(parsed[-1]["port_name"]) != port_key(destination)
            or sum(s["port_role"] == "ORIGIN" for s in parsed) != 1
            or sum(s["port_role"] == "DESTINATION" for s in parsed) != 1):
        raise ValueError("Stop endpoints must match the route and appear first and last.")
    if sum(s["port_role"] == "TRANSSHIPMENT" for s in parsed) != transfers:
        raise ValueError("Transshipment stops must match the route's declared transfer count.")
    return parsed
