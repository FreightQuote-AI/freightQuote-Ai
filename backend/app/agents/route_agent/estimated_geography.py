"""Visual estimates from the Searoute sea network. Never use for navigation."""
from functools import lru_cache

from app.agents.route_agent.geography import valid_coordinates
from app.agents.route_agent.schemas import RouteCandidate

ESTIMATE_SOURCE = "searoute-py 1.7.1 sea network"


@lru_cache(maxsize=256)
def estimate_track(origin: tuple[float, float], destination: tuple[float, float]) -> tuple[tuple[float, float], ...]:
    if not valid_coordinates(*origin) or not valid_coordinates(*destination) or origin == destination:
        return ()
    try:
        import searoute
        # Do not append straight connectors from land-based port reference points.
        result = searoute.searoute([origin[1], origin[0]], [destination[1], destination[0]], append_orig_dest=False)
        # Searoute can return unwrapped longitudes beyond 180 at the date line.
        # Store standard WGS84 values; the map unwraps them for display.
        points = tuple((float(lat), (float(lon) + 180) % 360 - 180)
                       for lon, lat in result["geometry"]["coordinates"])
        if len(points) < 2 or not all(valid_coordinates(*p) for p in points):
            return ()
        return points
    except Exception:
        return ()


def add_estimated_geometry(candidate: RouteCandidate) -> None:
    if candidate.sailing_geometry or not candidate.origin_coords or not candidate.destination_coords:
        return
    points = estimate_track(tuple(candidate.origin_coords), tuple(candidate.destination_coords))
    if points:
        candidate.estimated_geometry = [list(p) for p in points]
        candidate.estimated_geometry_source = ESTIMATE_SOURCE
        candidate.geometry_status = "ESTIMATED_MARITIME_ROUTE"
        candidate.geometry_notice = "Estimated sea-network corridor. Port markers are reference locations; actual vessel routing is unavailable."
    else:
        candidate.geometry_status = "SCHEMATIC_CONNECTION"
        candidate.geometry_notice = "Sea-network geometry is unavailable. A dashed schematic connection may cross land."
