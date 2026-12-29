from typing import List, Dict
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.api.v1.deps import get_current_user
from app.models.user import User
from app.agents.route_agent.agent import RouteOptimizationAgent
from app.agents.route_agent.schemas import (
    RouteOptimizationRequest,
    RouteOptimizationResult,
)
from app.services.shipment_service import ShipmentService
from app.agents.route_agent.loader import RouteDatasetLoader
from app.agents.route_agent.matcher import UNLOCODE_MAP
from app.agents.route_agent.geography import resolve_reference
from app.agents.route_agent.port_reference import reference_for_port

router = APIRouter(prefix="/routes", tags=["Route Intelligence Agent"])

# Keep internal dataset amounts in the pricing and quotation services.
INTERNAL_AMOUNT_FIELDS = {"base_freight_usd", "estimated_total_usd", "diff_cheapest_usd", "pct_cheapest_diff"}
ROUTE_DESK_EXCLUDE = {
    "cheapest_route": INTERNAL_AMOUNT_FIELDS, "fastest_route": INTERNAL_AMOUNT_FIELDS,
    "balanced_route": INTERNAL_AMOUNT_FIELDS, "selected_route": INTERNAL_AMOUNT_FIELDS,
    "candidates": {"__all__": INTERNAL_AMOUNT_FIELDS}, "alternatives": {"__all__": INTERNAL_AMOUNT_FIELDS},
}


def route_desk_result(result: RouteOptimizationResult) -> RouteOptimizationResult:
    selected = result.selected_route
    if not selected:
        return result
    explanation = (f"Route {selected.route_id} is the {result.priority.value.lower()} recommendation "
                   f"for {result.origin} to {result.destination}. It covers {selected.distance_nm:,.0f} NM "
                   f"in {selected.transit_days:g} days with {selected.transshipments} transshipment(s). "
                   "Generate a quotation to see the customer price.")
    return result.model_copy(update={"explanation": explanation, "trade_off_explanation": explanation})


@router.post("/optimize", response_model=RouteOptimizationResult, response_model_exclude=ROUTE_DESK_EXCLUDE)
def optimize_route(
    request: RouteOptimizationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Evaluates origin-destination pairs using the deterministic Route Optimization Agent.
    Identifies cheapest, fastest, and balanced routes, ranking candidates and generating trade-offs.
    """
    return route_desk_result(RouteOptimizationAgent.optimize_route(request, db=db))


@router.get("/shipments/{shipment_id}/recommendations", response_model=RouteOptimizationResult, response_model_exclude=ROUTE_DESK_EXCLUDE)
def get_recommendations_for_shipment(
    shipment_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Retrieves the shipment, runs the Route Optimization Agent, and returns recommendations.
    """
    shipment = ShipmentService.get_shipment_by_id(db, shipment_id, current_user)
    
    req = RouteOptimizationRequest(
        origin=shipment.origin,
        destination=shipment.destination,
        container_quantity=shipment.container_quantity,
        priority_preference=shipment.priority,
    )
    return route_desk_result(RouteOptimizationAgent.optimize_route(req, db=db))


@router.get("/ports", response_model=Dict[str, List[str]])
def list_available_ports(db: Session = Depends(get_db)):
    """
    Lists unique origin and destination ports available in the active dataset.
    """
    df = RouteDatasetLoader.get_dataset(db=db)
    if df.empty:
        return {"origins": [], "destinations": []}
    
    origins = sorted(df["origin"].dropna().unique().tolist())
    destinations = sorted(df["destination"].dropna().unique().tolist())
    return {
        "origins": origins,
        "destinations": destinations,
    }


@router.get("/ports/coordinates")
def list_port_coordinates(db: Session = Depends(get_db)):
    """
    Returns verified WGS84 coordinates for all ports in the active dataset.
    """
    df = RouteDatasetLoader.get_dataset(db=db)
    ports = set()
    if not df.empty:
        ports.update(df["origin"].dropna().astype(str).str.strip().tolist())
        ports.update(df["destination"].dropna().astype(str).str.strip().tolist())

    loader = RouteDatasetLoader.get_instance()
    references = loader.get_port_references()
    reverse_unlocode = {v: k for k, v in UNLOCODE_MAP.items()}
    catalog = {}
    for p in sorted(ports):
        reference = reference_for_port(p) or resolve_reference(p, references)
        if reference:
            catalog[p] = {
                "lat": reference["latitude"],
                "lng": reference["longitude"],
                "unlocode": reverse_unlocode.get(p),
                "verified": True,
                "source": reference["source"],
            }
    return catalog
