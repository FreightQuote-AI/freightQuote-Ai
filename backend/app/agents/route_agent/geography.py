"""Resolve route geography only from explicitly verified, sourced dataset stops."""
import math
import re
from typing import Any

from app.agents.route_agent.matcher import UNLOCODE_MAP
from app.agents.route_agent.schemas import RouteCandidate, RouteStopSchema


def valid_coordinates(latitude: Any, longitude: Any) -> bool:
    return (isinstance(latitude, (int, float)) and not isinstance(latitude, bool)
            and isinstance(longitude, (int, float)) and not isinstance(longitude, bool)
            and math.isfinite(latitude) and math.isfinite(longitude)
            and -90 <= latitude <= 90 and -180 <= longitude <= 180)


def port_key(name: str) -> str:
    # Match explicit names and known codes only. Coordinate proximity does not
    # establish port identity, especially for neighboring terminals.
    name = " ".join((name or "").split())
    name = UNLOCODE_MAP.get(name.upper(), name).casefold()
    name = re.sub(r"^port of ", "", name)
    return re.sub(r" port$", "", name)


def verified_stop(stop: dict) -> bool:
    source = (stop.get("source") or "").strip()
    details = stop.get("details")
    transfer_reference = details.get("transfer_reference") if isinstance(details, dict) else None
    transfer_supported = (stop.get("port_role") != "TRANSSHIPMENT"
                          or isinstance(transfer_reference, str) and bool(transfer_reference.strip()))
    return (stop.get("is_verified") is True and bool(source) and source != "verified_port_catalog" and transfer_supported
            and valid_coordinates(stop.get("latitude"), stop.get("longitude")))


def resolve_reference(name: str, references: list[dict]) -> dict | None:
    matches = [s for s in references if verified_stop(s) and port_key(s.get("port_name", "")) == port_key(name)]
    # Conflicting coordinates need human review. Never choose an arbitrary location.
    if not matches or len({(s["latitude"], s["longitude"]) for s in matches}) != 1:
        return None
    return matches[0]


def enrich_geography(candidate: RouteCandidate, stops: list[dict], references: list[dict]) -> None:
    ordered = sorted(stops, key=lambda s: s["sequence_order"])
    sequence_ok = (len({s["sequence_order"] for s in ordered}) == len(ordered)
                   and all(s["sequence_order"] > 0 for s in ordered))
    candidate.stops = [RouteStopSchema(**{**s, "is_verified": verified_stop(s)}) for s in ordered]
    candidate.sailing_geometry = None
    candidate.geometry_source = None
    candidate.estimated_geometry = None
    candidate.estimated_geometry_source = None
    candidate.origin_coords = None
    candidate.destination_coords = None
    candidate.origin_coordinate_source = None
    candidate.destination_coordinate_source = None
    candidate.origin_coordinate_status = "UNAVAILABLE"
    candidate.destination_coordinate_status = "UNAVAILABLE"
    for role, name, field in (("ORIGIN", candidate.origin, "origin_coords"),
                              ("DESTINATION", candidate.destination, "destination_coords")):
        matching = [s for s in ordered if s.get("port_role") == role and port_key(s.get("port_name", "")) == port_key(name)]
        local = matching[0] if len(matching) == 1 and verified_stop(matching[0]) else None
        from app.agents.route_agent.port_reference import reference_for_port
        resolved = local or resolve_reference(name, references) or reference_for_port(name)
        if resolved:
            setattr(candidate, field, [resolved["latitude"], resolved["longitude"]])
            setattr(candidate, "origin_coordinate_source" if role == "ORIGIN" else "destination_coordinate_source", resolved["source"])
            setattr(candidate, "origin_coordinate_status" if role == "ORIGIN" else "destination_coordinate_status", "VERIFIED_REFERENCE")
            if not stops:
                candidate.stops.append(RouteStopSchema(sequence_order=1 if role == "ORIGIN" else 2, port_name=name, port_role=role,
                    latitude=resolved["latitude"], longitude=resolved["longitude"], is_verified=True,
                    source=resolved["source"]))
            elif matching and len(matching) == 1 and not verified_stop(matching[0]):
                for stop in candidate.stops:
                    if stop.sequence_order == matching[0]["sequence_order"]:
                        stop.latitude, stop.longitude = resolved["latitude"], resolved["longitude"]
                        stop.is_verified, stop.source = True, resolved["source"]
    positioned = [s for s in candidate.stops if s.sequence_order > 0]
    endpoints_ordered = (bool(positioned) and positioned[0].port_role == "ORIGIN"
                         and positioned[-1].port_role == "DESTINATION"
                         and sum(s.port_role == "ORIGIN" for s in positioned) == 1
                         and sum(s.port_role == "DESTINATION" for s in positioned) == 1
                         and port_key(positioned[0].port_name) == port_key(candidate.origin)
                         and port_key(positioned[-1].port_name) == port_key(candidate.destination))
    transfers = [s for s in positioned if s.port_role == "TRANSSHIPMENT" and s.is_verified]
    candidate.has_verified_intermediate_stops = (sequence_ok and endpoints_ordered
        and len(transfers) == candidate.transshipments
        and all(s.is_verified for s in positioned if s.port_role in {"INTERMEDIATE_PORT", "TRANSSHIPMENT"}))
    if not candidate.origin_coords or not candidate.destination_coords:
        candidate.geometry_status = "MISSING_PORT_COORDINATES"
        candidate.geometry_notice = "Verified coordinates are unavailable for one or both endpoints."
    elif not candidate.has_verified_intermediate_stops:
        candidate.geometry_status = "ENDPOINTS_ONLY_UNVERIFIED_STOPS"
        candidate.geometry_notice = "Intermediate stops or their sequence are unverified. Sailing geometry is unavailable."
    else:
        candidate.geometry_status = "VERIFIED_PORT_CALLS"
        candidate.geometry_notice = "Verified port locations are shown in sequence. Sailing geometry is unavailable."

    # ROUTE_WAYPOINT records explicitly represent a sourced sailing track.
    # Port calls alone cannot establish a navigable line.
    waypoints = [s for s in positioned if s.port_role == "ROUTE_WAYPOINT"]
    track = positioned
    sources = {s.source for s in track}
    if (sequence_ok and endpoints_ordered and waypoints and len(sources) == 1
            and all(s.port_role in {"ORIGIN", "INTERMEDIATE_PORT", "TRANSSHIPMENT", "ROUTE_WAYPOINT", "DESTINATION"} for s in track)
            and candidate.has_verified_intermediate_stops
            and all(s.is_verified for s in track) and candidate.origin_coords and candidate.destination_coords
            and [track[0].latitude, track[0].longitude] == candidate.origin_coords
            and [track[-1].latitude, track[-1].longitude] == candidate.destination_coords):
        candidate.sailing_geometry = [[s.latitude, s.longitude] for s in track]
        candidate.geometry_source = track[0].source
        candidate.geometry_status = "VERIFIED_SAILING_GEOMETRY"
        candidate.geometry_notice = "Sailing track follows the sourced route waypoints."
