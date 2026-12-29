from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
import pandas as pd
from sqlalchemy.orm import Session

from app.agents.route_agent.schemas import (
    RouteOptimizationRequest,
    RouteOptimizationResult,
    RouteCandidate,
    RouteStopSchema,
    OptimizationPriority,
)
from app.agents.route_agent.loader import RouteDatasetLoader
from app.agents.route_agent.matcher import normalize_port_name, match_routes
from app.agents.route_agent.geography import enrich_geography
from app.agents.route_agent.estimated_geography import add_estimated_geometry
from app.agents.route_agent.scorer import score_and_rank_candidates
from app.agents.route_agent.ranker import rank_candidates
from app.agents.route_agent.explainer import generate_recommendation_explanation


class NoRouteFoundException(Exception):
    def __init__(self, origin: str, destination: str):
        super().__init__(f"No verified route found for this origin and destination: '{origin}' to '{destination}'.")
        self.origin = origin
        self.destination = destination


class RouteOptimizationAgent:
    """
    Autonomous Route Optimization Agent for FreightQuote AI.
    Executes deterministic multi-criteria route intelligence over validated maritime datasets.
    """
    def __init__(self, loader: Optional[RouteDatasetLoader] = None):
        self.loader = loader or RouteDatasetLoader.get_instance()

    @classmethod
    def optimize_route(
        cls,
        request: RouteOptimizationRequest,
        custom_df: Optional[pd.DataFrame] = None,
        db: Optional[Session] = None,
    ) -> RouteOptimizationResult:
        agent = cls()
        return agent.optimize(request, custom_df, db=db)

    def optimize(
        self,
        request: RouteOptimizationRequest,
        custom_df: Optional[pd.DataFrame] = None,
        db: Optional[Session] = None,
    ) -> RouteOptimizationResult:
        # 1. Validation & Port Normalization
        norm_origin = normalize_port_name(request.origin)
        norm_dest = normalize_port_name(request.destination)

        if not norm_origin or not norm_dest:
            raise ValueError("Origin and Destination ports must not be empty.")

        if norm_origin.lower() == norm_dest.lower():
            raise ValueError("Origin and Destination ports must be different.")

        # 2. Dataset Retrieval (Active dataset from DB or in-memory loader)
        df = custom_df if custom_df is not None else self.loader.get_dataframe(db=db)

        # 3. Route Discovery & Matching
        matched_df = match_routes(df, norm_origin, norm_dest)
        if matched_df.empty:
            raise NoRouteFoundException(norm_origin, norm_dest)

        # 4. Multi-Attribute Scoring
        candidates = score_and_rank_candidates(matched_df)

        # 5. Ranking & Category Selection
        cheapest, fastest, balanced, ranked_alternatives = rank_candidates(candidates, request.priority)

        # Quantity-based estimated total calculation, flag tagging, and verified geography enrichment
        qty = request.container_quantity or 1
        for c in ranked_alternatives:
            c.estimated_total_usd = round(c.base_freight_usd * qty, 2)
            c.is_cheapest = (cheapest is not None and c.route_id == cheapest.route_id)
            c.is_fastest = (fastest is not None and c.route_id == fastest.route_id)
            c.is_balanced = (balanced is not None and c.route_id == balanced.route_id)
            self._enrich_candidate_geography(c)

        if cheapest:
            cheapest.estimated_total_usd = round(cheapest.base_freight_usd * qty, 2)
            cheapest.is_cheapest = True
            self._enrich_candidate_geography(cheapest)
        if fastest:
            fastest.estimated_total_usd = round(fastest.base_freight_usd * qty, 2)
            fastest.is_fastest = True
            self._enrich_candidate_geography(fastest)
        if balanced:
            balanced.estimated_total_usd = round(balanced.base_freight_usd * qty, 2)
            balanced.is_balanced = True
            self._enrich_candidate_geography(balanced)

        # 6. Selected Route based on requested priority
        if request.priority == OptimizationPriority.COST:
            selected_route = cheapest
        elif request.priority == OptimizationPriority.SPEED:
            selected_route = fastest
        else:
            selected_route = balanced

        # 7. Data-Driven Explanation Generation
        explanation = generate_recommendation_explanation(
            recommended=selected_route,
            priority=request.priority,
            candidates=ranked_alternatives,
            cheapest=cheapest,
            fastest=fastest,
            balanced=balanced,
        )

        return RouteOptimizationResult(
            origin=norm_origin,
            destination=norm_dest,
            priority=request.priority,
            total_candidates=len(ranked_alternatives),
            total_candidates_found=len(ranked_alternatives),
            cheapest_route=cheapest,
            fastest_route=fastest,
            balanced_route=balanced,
            selected_route=selected_route,
            alternatives=ranked_alternatives,
            candidates=ranked_alternatives,
            explanation=explanation,
            trade_off_explanation=explanation,
            dataset_version=self.loader.get_version() if custom_df is None else "custom",
            dataset_id=self.loader.get_dataset_id() if custom_df is None else None,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    def _enrich_candidate_geography(self, candidate: RouteCandidate) -> None:
        enrich_geography(candidate, self.loader.get_stops_for_route(candidate.route_id),
                         self.loader.get_port_references())
        add_estimated_geometry(candidate)
