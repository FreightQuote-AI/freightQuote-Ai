from copy import deepcopy

from app.agents.route_agent.display_geography import display_route_geography
from app.agents.route_agent.schemas import RouteCandidate
from app.services.quotation_service import QuotationService


def historical(route_id="R001", destination="Rotterdam", distance=8650, days=24, transfers=1):
    return {"route_id": route_id, "origin": "Chennai", "destination": destination,
            "distance_nm": distance, "transit_days": days, "transshipments": transfers,
            "route_type": "Transshipment" if transfers else "Direct", "origin_coords": None,
            "destination_coords": None, "stops": [], "base_freight_usd": 1234,
            "geometry_status": "HISTORICAL_GEOMETRY_UNAVAILABLE"}


def test_historical_display_resolves_three_routes_without_changing_snapshot():
    for args in [("R001", "Rotterdam", 8650, 24, 1), ("R002", "Rotterdam", 9100, 27, 2),
                 ("R108", "Singapore", 1617, 4.6, 0)]:
        original = historical(*args)
        before = deepcopy(original)
        display = display_route_geography(original)
        assert original == before
        assert display["geography_resolved_for_display"]
        assert display["origin_coordinate_status"] == display["destination_coordinate_status"] == "VERIFIED_REFERENCE"
        assert display["geometry_status"] == "ESTIMATED_MARITIME_ROUTE"
        assert len(display["estimated_geometry"]) > 2
        assert display["stops"] == []
        public = QuotationService._customer_route_snapshot(display)
        assert "base_freight_usd" not in public
        assert (public["distance_nm"], public["transit_days"], public["transshipments"]) == args[2:]


def test_unsupported_port_has_no_invented_geometry():
    result = display_route_geography(historical(destination="Unknown terminal"))
    assert result["destination_coords"] is None
    assert result["destination_coordinate_status"] == "UNAVAILABLE"
    assert result["geometry_status"] == "UNAVAILABLE"
    assert result["estimated_geometry"] is None


def test_new_snapshot_records_creation_time_and_keeps_commercial_values():
    candidate = RouteCandidate(route_id="R001", origin="Chennai", destination="Rotterdam", distance_nm=8650,
                               transit_days=24, transshipments=1, route_type="Transshipment", base_freight_usd=1234,
                               origin_coords=[13.1, 80.3], destination_coords=[51.9, 4.483333],
                               origin_coordinate_source="NGA WPI 25 #49450", destination_coordinate_source="NGA WPI 25 #31140",
                               origin_coordinate_status="VERIFIED_REFERENCE", destination_coordinate_status="VERIFIED_REFERENCE")
    snapshot = QuotationService._capture_route_snapshot(candidate)
    assert snapshot["snapshot_created_at"]
    assert snapshot["base_freight_usd"] == 1234
    assert not snapshot["geography_resolved_for_display"]


def test_existing_sourced_track_is_preserved():
    original = {**historical(), "origin_coords": [13.1, 80.3], "destination_coords": [51.9, 4.483333],
                "origin_coordinate_source": "record A", "destination_coordinate_source": "record B",
                "geometry_status": "VERIFIED_SAILING_GEOMETRY", "geometry_source": "sourced track",
                "sailing_geometry": [[13.1, 80.3], [10, 75], [51.9, 4.483333]]}
    result = display_route_geography(original)
    assert result["sailing_geometry"] == original["sailing_geometry"]
    assert not result["geography_resolved_for_display"]
