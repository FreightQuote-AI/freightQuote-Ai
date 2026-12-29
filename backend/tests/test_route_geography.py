from app.agents.route_agent.geography import enrich_geography, resolve_reference, valid_coordinates
from app.agents.route_agent.schemas import RouteCandidate
from app.agents.route_agent.matcher import match_routes
from app.agents.route_agent.stop_import import parse_route_stops
import pandas as pd
import pytest


def candidate(transshipments=0):
    return RouteCandidate(route_id="TEST", origin="Chennai", destination="Mumbai",
                          distance_nm=100, transit_days=2, transshipments=transshipments,
                          route_type="Transshipment" if transshipments else "Direct", base_freight_usd=100)


def stop(order, name, role, lat, lon, verified=True):
    # Synthetic coordinates and source for unit tests only.
    return dict(sequence_order=order, port_name=name, port_role=role, latitude=lat, longitude=lon,
                is_verified=verified, source="test fixture",
                details={"transfer_reference": "test transfer record"} if role == "TRANSSHIPMENT" else None)


def test_sourced_endpoints_resolve_aliases_independently():
    route = candidate()
    enrich_geography(route, [stop(1, "Chennai Port", "ORIGIN", 10, 80)],
                     [stop(3, "Mumbai", "DESTINATION", 18, 72)])
    assert route.origin_coords == [10, 80]
    assert route.destination_coords == [18, 72]
    assert route.origin_coordinate_source == "test fixture"
    assert route.geometry_status != "VERIFIED_SAILING_GEOMETRY"


def test_missing_invalid_and_unknown_coordinates_are_not_invented():
    assert not valid_coordinates(91, 80)
    assert not valid_coordinates(10, float("nan"))
    assert resolve_reference("Unknown port", [stop(1, "Chennai", "ORIGIN", 10, 80)]) is None
    route = candidate()
    route.origin, route.destination = "Unknown origin", "Unknown destination"
    enrich_geography(route, [stop(1, "Unknown origin", "ORIGIN", 100, 80)], [])
    assert route.origin_coords is None
    assert route.destination_coords is None
    assert route.geometry_status == "MISSING_PORT_COORDINATES"


def test_conflicting_port_references_are_not_arbitrarily_selected():
    assert resolve_reference("Mumbai", [stop(1, "Mumbai", "DESTINATION", 18, 72),
                                        stop(1, "Mumbai", "DESTINATION", 19, 73)]) is None


def test_generic_catalog_and_unsupported_transfers_are_not_verified():
    generic = {**stop(1, "Chennai", "ORIGIN", 10, 80), "source": "verified_port_catalog"}
    assert resolve_reference("Chennai", [generic]) is None
    transfer = {**stop(2, "Hub", "TRANSSHIPMENT", 12, 75), "details": None}
    with pytest.raises(ValueError, match="transfer_reference"):
        parse_route_stops([stop(1, "Chennai", "ORIGIN", 10, 80), transfer,
                           stop(3, "Mumbai", "DESTINATION", 18, 72)], "Chennai", "Mumbai", 1)


def test_ordered_calls_and_transfers_survive_snapshot_serialization():
    route = candidate(1)
    enrich_geography(route, [stop(4, "Mumbai", "DESTINATION", 18, 72),
        stop(2, "Port A", "INTERMEDIATE_PORT", 12, 75),
        stop(3, "Port B", "TRANSSHIPMENT", 14, 74),
        stop(1, "Chennai", "ORIGIN", 10, 80)], [])
    snapshot = route.model_dump(mode="json")
    assert [s["port_role"] for s in snapshot["stops"]] == ["ORIGIN", "INTERMEDIATE_PORT", "TRANSSHIPMENT", "DESTINATION"]
    assert snapshot["has_verified_intermediate_stops"]
    assert snapshot["sailing_geometry"] is None

    from types import SimpleNamespace
    from app.services.quotation_service import QuotationService
    saved = SimpleNamespace(route_snapshot_json=snapshot)
    assert QuotationService._route_snapshot(saved)["stops"][2]["details"]["transfer_reference"] == "test transfer record"


def test_wrong_order_or_missing_intermediate_coordinates_do_not_verify_calls():
    route = candidate(1)
    enrich_geography(route, [stop(1, "Mumbai", "DESTINATION", 18, 72),
        stop(2, "Port B", "TRANSSHIPMENT", None, None),
        stop(3, "Chennai", "ORIGIN", 10, 80)], [])
    assert not route.has_verified_intermediate_stops
    assert route.geometry_status == "ENDPOINTS_ONLY_UNVERIFIED_STOPS"


def test_intermediate_port_is_not_counted_as_transshipment():
    route = candidate(0)
    enrich_geography(route, [stop(1, "Chennai", "ORIGIN", 10, 80),
        stop(2, "Port A", "INTERMEDIATE_PORT", 12, 75),
        stop(3, "Mumbai", "DESTINATION", 18, 72)], [])
    assert route.has_verified_intermediate_stops


def test_route_matching_normalizes_port_aliases():
    df = pd.DataFrame([{"route_id": "TEST", "origin": "Chennai Port", "destination": "Mumbai"}])
    assert len(match_routes(df, "Chennai", "Mumbai")) == 1


def test_sailing_track_requires_sourced_waypoints_not_just_port_calls():
    route = candidate()
    calls = [stop(1, "Chennai", "ORIGIN", 10, 80),
             stop(2, "Track point", "ROUTE_WAYPOINT", 12, 76),
             stop(3, "Mumbai", "DESTINATION", 18, 72)]
    enrich_geography(route, parse_route_stops(calls, "Chennai", "Mumbai", 0), [])
    assert route.geometry_status == "VERIFIED_SAILING_GEOMETRY"
    assert route.sailing_geometry == [[10, 80], [12, 76], [18, 72]]
    assert route.model_dump(mode="json")["geometry_source"] == "test fixture"


def test_import_rejects_wrong_order_and_duplicate_sequences():
    with pytest.raises(ValueError, match="endpoints"):
        parse_route_stops([stop(1, "Mumbai", "DESTINATION", 18, 72),
                           stop(2, "Chennai", "ORIGIN", 10, 80)], "Chennai", "Mumbai", 0)
    with pytest.raises(ValueError, match="unique"):
        parse_route_stops([stop(1, "Chennai", "ORIGIN", 10, 80),
                           stop(1, "Mumbai", "DESTINATION", 18, 72)], "Chennai", "Mumbai", 0)
