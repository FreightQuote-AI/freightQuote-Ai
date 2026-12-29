"""Opt-in integration checks. The transaction is explicitly read-only."""
import os

import pytest
from sqlalchemy import text

from app.agents.route_agent.agent import RouteOptimizationAgent, NoRouteFoundException
from app.agents.route_agent.schemas import RouteOptimizationRequest
from app.database.session import SessionLocal, engine
from app.models.quotation import Quotation
from app.services.quotation_service import QuotationService
from copy import deepcopy

pytestmark = pytest.mark.skipif(os.getenv("FREIGHTQUOTE_READONLY_PG_TESTS") != "1", reason="Opt-in PostgreSQL read-only tests")


def test_active_routes_and_estimates_from_postgres():
    assert engine.dialect.name == "postgresql"
    with SessionLocal() as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        active_id = db.execute(text("SELECT id FROM route_datasets WHERE is_active = true ORDER BY uploaded_at DESC LIMIT 1")).scalar_one()
        result = RouteOptimizationAgent.optimize_route(RouteOptimizationRequest(origin="Chennai", destination="Rotterdam"), db=db)
        assert result.dataset_id == active_id
        routes = {route.route_id: route for route in result.candidates}
        for route_id, distance, days, transfers in [("R001", 8650, 24, 1), ("R002", 9100, 27, 2)]:
            route = routes[route_id]
            assert (route.distance_nm, route.transit_days, route.transshipments) == (distance, days, transfers)
            assert route.geometry_status == "ESTIMATED_MARITIME_ROUTE"
            assert route.origin_coordinate_source and route.destination_coordinate_source
        other = RouteOptimizationAgent.optimize_route(RouteOptimizationRequest(origin="Mumbai", destination="Hamburg"), db=db)
        assert other.candidates and all(c.estimated_geometry for c in other.candidates)
        singapore = RouteOptimizationAgent.optimize_route(RouteOptimizationRequest(origin="Chennai", destination="Singapore"), db=db)
        direct = next(c for c in singapore.candidates if c.route_id == "R108")
        assert (direct.distance_nm, direct.transit_days, direct.transshipments) == (1617, 4.6, 0)
        assert direct.estimated_geometry and "Keppel" in direct.destination_coordinate_source
        with pytest.raises(NoRouteFoundException):
            RouteOptimizationAgent.optimize_route(RouteOptimizationRequest(origin="Unknown Port", destination="Hamburg"), db=db)
        db.rollback()


def test_existing_quotation_maps_for_customer_and_admin():
    assert engine.dialect.name == "postgresql"
    with SessionLocal() as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        quotes = db.query(Quotation).filter(Quotation.quote_number.in_([
            "FQ-20261229-4D5091", "FQ-20261229-E033B9"])).all()
        assert len(quotes) == 2
        for quote in quotes:
            original = deepcopy(quote.route_snapshot_json)
            status, price, identifier = quote.status, quote.estimated_total_usd, quote.id
            customer = QuotationService.to_customer_response(quote)
            admin = QuotationService.to_admin_response(quote)
            assert customer.route_snapshot["geometry_status"] == "ESTIMATED_MARITIME_ROUTE"
            assert admin.route_snapshot["estimated_geometry"] == customer.route_snapshot["estimated_geometry"]
            assert "base_freight_usd" not in customer.route_snapshot
            assert quote.route_snapshot_json == original
            assert (quote.status, quote.estimated_total_usd, quote.id) == (status, price, identifier)
        accepted = db.query(Quotation).filter(Quotation.status == "ACCEPTED").first()
        if accepted:
            status, price = accepted.status, accepted.estimated_total_usd
            assert QuotationService.to_customer_response(accepted).status == "ACCEPTED"
            assert QuotationService.to_admin_response(accepted).status == "ACCEPTED"
            assert (accepted.status, accepted.estimated_total_usd) == (status, price)
        db.rollback()
