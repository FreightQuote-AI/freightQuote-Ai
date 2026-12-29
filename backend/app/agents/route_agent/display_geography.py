"""Resolve missing geography on a detached display copy of a quotation snapshot."""
from copy import deepcopy

from app.agents.route_agent.estimated_geography import ESTIMATE_SOURCE, estimate_track
from app.agents.route_agent.geography import valid_coordinates
from app.agents.route_agent.port_reference import reference_for_port


def _valid_track(points: object) -> bool:
    return (isinstance(points, list) and len(points) >= 2
            and all(isinstance(p, (list, tuple)) and len(p) == 2 and valid_coordinates(*p) for p in points))


def display_route_geography(snapshot: dict | None) -> dict | None:
    if snapshot is None:
        return None
    result = deepcopy(snapshot)
    resolved = False
    for endpoint in ("origin", "destination"):
        coords_key, source_key, status_key = (f"{endpoint}_coords", f"{endpoint}_coordinate_source",
                                               f"{endpoint}_coordinate_status")
        coords, source = result.get(coords_key), result.get(source_key)
        if (isinstance(coords, (list, tuple)) and len(coords) == 2 and valid_coordinates(*coords)
                and isinstance(source, str) and source.strip() and source.strip() != "verified_port_catalog"):
            result[status_key] = result.get(status_key) or "VERIFIED_REFERENCE"
            continue
        reference = reference_for_port(result.get(endpoint) or "")
        result[coords_key] = [reference["latitude"], reference["longitude"]] if reference else None
        result[source_key] = reference["source"] if reference else None
        result[status_key] = "VERIFIED_REFERENCE" if reference else "UNAVAILABLE"
        resolved = resolved or reference is not None

    # Never replace a saved sourced track with a newly generated estimate.
    track = result.get("sailing_geometry")
    has_verified_track = (result.get("geometry_status") == "VERIFIED_SAILING_GEOMETRY"
                          and _valid_track(track) and result.get("geometry_source")
                          and track[0] == result.get("origin_coords") and track[-1] == result.get("destination_coords"))
    has_estimate = (result.get("geometry_status") == "ESTIMATED_MARITIME_ROUTE"
                    and result.get("origin_coords") and result.get("destination_coords")
                    and _valid_track(result.get("estimated_geometry")) and result.get("estimated_geometry_source"))
    if not has_verified_track and not has_estimate:
        a, b = result.get("origin_coords"), result.get("destination_coords")
        track = estimate_track(tuple(a), tuple(b)) if a and b else ()
        result["estimated_geometry"] = [list(p) for p in track] if track else None
        result["estimated_geometry_source"] = ESTIMATE_SOURCE if track else None
        result["geometry_source"] = None
        result["sailing_geometry"] = None
        result["geometry_status"] = "ESTIMATED_MARITIME_ROUTE" if track else "UNAVAILABLE"
        result["geometry_notice"] = ("Estimated sea-network corridor. Actual vessel routing is unavailable." if track
                                     else "Maritime geometry is unavailable for this corridor.")
        resolved = resolved or bool(track)
    result["geography_resolved_for_display"] = bool(result.get("geography_resolved_for_display") or resolved)
    return result
