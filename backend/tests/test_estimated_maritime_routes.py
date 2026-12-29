from pathlib import Path

import pandas as pd
import pytest

from app.agents.route_agent.agent import RouteOptimizationAgent, NoRouteFoundException
from app.agents.route_agent.estimated_geography import add_estimated_geometry, estimate_track
from app.agents.route_agent.loader import RouteDatasetLoader
from app.agents.route_agent.port_reference import reference_for_port
from app.agents.route_agent.schemas import RouteOptimizationRequest, RouteCandidate

DATASETS = Path(__file__).resolve().parents[1] / "app" / "datasets"


def test_published_port_references_are_exact_and_distinct():
    assert reference_for_port("Chennai Port")["source"] == "NGA WPI 25 #49450"
    assert reference_for_port("Rotterdam")["source"] == "NGA WPI 25 #31140"
    assert reference_for_port("Mumbai")["longitude"] != reference_for_port("Nhava Sheva")["longitude"]
    assert reference_for_port("Unlisted port") is None


def test_existing_route_rows_get_estimates_without_inventing_transfer_calls():
    df = pd.read_csv(DATASETS / "route.csv")
    agent = RouteOptimizationAgent(RouteDatasetLoader())
    result = agent.optimize(RouteOptimizationRequest(origin="Chennai", destination="Rotterdam"), custom_df=df)
    routes = {c.route_id: c for c in result.candidates}
    for route_id, distance, days, transfers in [("R001", 8650, 24, 1), ("R002", 9100, 27, 2), ("R004", 8500, 21, 0)]:
        c = routes[route_id]
        assert (c.distance_nm, c.transit_days, c.transshipments) == (distance, days, transfers)
        assert c.geometry_status == "ESTIMATED_MARITIME_ROUTE"
        assert c.estimated_geometry_source and len(c.estimated_geometry) > 2
        assert c.sailing_geometry is None
        assert {s.port_role for s in c.stops} == {"ORIGIN", "DESTINATION"}
        assert c.model_dump(mode="json")["estimated_geometry"] == c.estimated_geometry


def test_other_corridor_and_unsupported_search():
    df = pd.read_csv(DATASETS / "route.csv")
    agent = RouteOptimizationAgent(RouteDatasetLoader())
    result = agent.optimize(RouteOptimizationRequest(origin="Mumbai", destination="Hamburg"), custom_df=df)
    assert result.candidates and all(c.geometry_status == "ESTIMATED_MARITIME_ROUTE" for c in result.candidates)
    with pytest.raises(NoRouteFoundException):
        agent.optimize(RouteOptimizationRequest(origin="Unknown Port", destination="Hamburg"), custom_df=df)


def test_provider_failure_is_explicitly_schematic(monkeypatch):
    monkeypatch.setattr("app.agents.route_agent.estimated_geography.estimate_track", lambda *_: ())
    route = RouteCandidate(route_id="T", origin="A", destination="B", distance_nm=1, transit_days=1,
                           transshipments=0, route_type="Direct", base_freight_usd=1,
                           origin_coords=[10, 20], destination_coords=[11, 21],
                           origin_coordinate_source="fixture", destination_coordinate_source="fixture")
    add_estimated_geometry(route)
    assert route.geometry_status == "SCHEMATIC_CONNECTION"
    assert route.estimated_geometry is None


def test_pacific_track_crosses_date_line_without_losing_geometry():
    chennai, los_angeles = reference_for_port("Chennai"), reference_for_port("Los Angeles")
    track = estimate_track((chennai["latitude"], chennai["longitude"]),
                           (los_angeles["latitude"], los_angeles["longitude"]))
    assert len(track) > 2
    assert any(abs(a[1] - b[1]) > 180 for a, b in zip(track, track[1:]))


def test_route_desk_summary_omits_internal_amounts():
    from app.api.v1.route_agent import ROUTE_DESK_EXCLUDE, route_desk_result
    from app.services.quotation_service import QuotationService
    df = pd.read_csv(DATASETS / "route.csv")
    result = RouteOptimizationAgent(RouteDatasetLoader()).optimize(
        RouteOptimizationRequest(origin="Chennai", destination="Rotterdam"), custom_df=df)
    payload = route_desk_result(result).model_dump(mode="json", exclude=ROUTE_DESK_EXCLUDE)
    assert "$" not in payload["explanation"]
    for candidate in payload["candidates"]:
        assert not ({"base_freight_usd", "estimated_total_usd", "diff_cheapest_usd"} & candidate.keys())
    saved = result.selected_route.model_dump(mode="json")
    public = QuotationService._customer_route_snapshot(saved)
    assert "base_freight_usd" in saved
    assert "base_freight_usd" not in public
    assert public["estimated_geometry"] == saved["estimated_geometry"]
