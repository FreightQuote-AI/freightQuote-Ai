import logging
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_user
from app.database.session import get_db
from app.models.user import User, UserRole
from app.models.shipment import ShipmentRequest
from app.models.shipment_document import ShipmentDocument
from app.models.quotation import Quotation
from app.models.customs import CustomsShipmentAssessment
from app.models.weather import WeatherAssessment
from app.services.weather_service import WeatherService
from app.services.customs_service import CustomsService
from app.services.notification_service import NotificationService
from app.agents.route_agent.agent import RouteOptimizationAgent, NoRouteFoundException
from app.agents.route_agent.schemas import RouteOptimizationRequest

router = APIRouter(prefix="/ai", tags=["FreightQuote Assistant"])
logger = logging.getLogger(__name__)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    shipment_id: str | None = None


def shipment_card(shipment, admin=False, db=None):
    latest = max(shipment.quotations, key=lambda q: q.created_at, default=None)
    card = {
        "id": shipment.id,
        "shipment_id": shipment.id,
        "reference": shipment.id[:8].upper(),
        "origin": shipment.origin,
        "destination": shipment.destination,
        "status": shipment.status,
        "quotation_status": latest.status if latest else None,
        "cargo_type": shipment.cargo_type,
        "container_quantity": shipment.container_quantity,
        "container_type": shipment.container_type,
        "created_at": shipment.created_at,
    }
    if admin:
        card["customer"] = shipment.customer.company_name or shipment.customer.full_name
        assessment = db.query(CustomsShipmentAssessment).filter_by(shipment_id=shipment.id).first()
        card["customs_status"] = assessment.clearance_readiness if assessment else None
        weather = db.query(WeatherAssessment).filter_by(shipment_id=shipment.id).order_by(WeatherAssessment.fetched_at.desc()).first()
        card["weather_status"] = weather.overall_risk_level if weather else None
    return card


def identify_intent(text):
    if any(word in text for word in ("customs", "hs code", "document", "clearance", "invoice", "packing list")):
        return "customs"
    if any(word in text for word in ("weather", "storm", "wave", "wind")):
        return "weather"
    if any(word in text for word in ("quotation", "quote", "price", "margin", "cost")):
        return "quotations"
    if any(word in text for word in ("notification", "alert", "message")):
        return "notifications"
    if any(word in text for word in ("optimize", "route options", "suggest route")) or (
        "route" in text and not any(word in text for word in ("shipment", "status", "progress"))
    ):
        return "route"
    if any(word in text for word in ("shipment", "track", "cargo", "progress")):
        return "shipments"
    return "help"


def route_matches(shipments, message):
    # Match complete port names, independently of their order in the sentence.
    def contains(name):
        return bool(name and re.search(r"(?<!\w)" + re.escape(name.casefold()) + r"(?!\w)", message))
    origins = {s.origin.casefold() for s in shipments if contains(s.origin)}
    destinations = {s.destination.casefold() for s in shipments if contains(s.destination)}
    if not origins and not destinations:
        return shipments, False
    both = [s for s in shipments if s.origin.casefold() in origins and s.destination.casefold() in destinations]
    if origins and destinations and both:
        return both, True
    return [s for s in shipments if (not origins or s.origin.casefold() in origins)
            and (not destinations or s.destination.casefold() in destinations)], True


def result(intent, reply, data=None, **extra):
    return {"intent": intent, "reply": reply, "data": data or [], **extra}


def readable_notification(text):
    return re.sub(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b",
                  lambda match: match.group()[:8].upper(), text)


@router.post("/chat")
def chat(request: ChatRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    message = request.message.strip().casefold()
    intent = identify_intent(message)
    logger.debug("FreightQuote assistant intent: %s", intent)
    if intent == "help":
        return result(intent, "I can help you track shipments, check quotations, review customs documents and check route weather.")
    admin = current_user.role == UserRole.ADMIN.value
    query = db.query(ShipmentRequest)
    if not admin:
        query = query.filter(ShipmentRequest.customer_id == current_user.id)
    if request.shipment_id:
        shipment = query.filter(ShipmentRequest.id == request.shipment_id).first()
        if not shipment:
            raise HTTPException(status_code=404, detail="Shipment not found or not accessible to this account.")
        shipments, named = [shipment], False
    else:
        all_shipments = query.order_by(ShipmentRequest.created_at.desc()).all()
        shipments, named = route_matches(all_shipments, message)

    if intent == "notifications":
        items = NotificationService.list_user_notifications(db, current_user.id, limit=20)
        return result(intent, f"I found {len(items)} recent notifications for your account.",
            [{"title": readable_notification(item.title), "message": readable_notification(item.message), "is_read": item.is_read} for item in items])

    # Route-specific questions must never silently choose the first matching shipment.
    needs_selection = intent == "weather" or (named and (intent != "shipments" or "status" in message or "progress" in message))
    if not request.shipment_id and len(shipments) > 1 and needs_selection:
        same_route = len({(s.origin.casefold(), s.destination.casefold()) for s in shipments}) == 1
        label = f"{shipments[0].origin} to {shipments[0].destination}" if same_route else "matching"
        return result("selection", f"I found multiple {label} shipments. Which shipment would you like me to check?",
                      [shipment_card(s, admin, db) for s in shipments], requested_intent=intent)

    if intent == "shipments":
        counts = {"total": len(shipments), "pending": 0, "quoted": 0, "booked_or_completed": 0}
        for shipment in shipments:
            if shipment.status == "PENDING":
                counts["pending"] += 1
            elif shipment.status == "QUOTED":
                counts["quoted"] += 1
            elif shipment.status in {"BOOKED", "IN_TRANSIT", "DELIVERED"}:
                counts["booked_or_completed"] += 1
        reply = f"I found {len(shipments)} shipment{'s' if len(shipments) != 1 else ''} in {'the workspace' if admin else 'your account'}."
        if request.shipment_id:
            reply = f"Shipment {shipments[0].id[:8].upper()} is {shipments[0].status.replace('_', ' ').lower()}."
        return result(intent, reply,
                      [shipment_card(s, admin, db) for s in shipments], summary=counts)

    if intent == "quotations":
        quotes = db.query(Quotation)
        if not admin:
            quotes = quotes.filter(Quotation.customer_id == current_user.id)
        if request.shipment_id or named:
            quotes = quotes.filter(Quotation.shipment_id.in_([s.id for s in shipments]))
        quotes = quotes.order_by(Quotation.created_at.desc()).all()
        if "latest" in message:
            quotes = quotes[:1]
        data = [{"reference": q.quote_number, "origin": q.shipment.origin, "destination": q.shipment.destination,
                 "status": q.status, "amount": q.converted_amount if q.converted_amount is not None else q.estimated_total_usd,
                 "currency": q.display_currency if q.converted_amount is not None else "USD",
                 "transit_days": q.transit_days} for q in quotes]
        return result(intent, f"I found {len(data)} quotation{'s' if len(data) != 1 else ''}.", data)

    if intent == "customs":
        output = []
        for s in shipments:
            assessment = db.query(CustomsShipmentAssessment).filter_by(shipment_id=s.id).first()
            if assessment is None:
                assessment = CustomsService.assess(db, s, current_user)
            docs = db.query(ShipmentDocument).filter_by(shipment_id=s.id, is_latest=True, is_submitted=True).all()
            output.append({"shipment_id": s.id, "reference": s.id[:8].upper(), "origin": s.origin, "destination": s.destination,
                "review_status": assessment.admin_decision if assessment else None,
                "readiness": assessment.clearance_readiness if assessment else None,
                "approved_count": sum(d.review_status == "APPROVED" for d in docs),
                "pending_count": sum(d.review_status == "PENDING" for d in docs),
                "documents": [{"type": d.document_type, "status": d.review_status} for d in docs],
                "missing_documents": (assessment.missing_documents_json or []) if assessment else []})
        if not output:
            reply = "I found no shipments to check for customs documents."
        else:
            approved = sum(x["approved_count"] for x in output)
            pending = sum(x["pending_count"] for x in output)
            missing = sum(len(x["missing_documents"]) for x in output)
            reply = f"I found {approved} approved and {pending} pending documents across these shipments."
            if missing:
                reply += f" {missing} required documents are still missing."
            if not any(x["readiness"] for x in output):
                reply += " No customs readiness assessment is available yet."
        return result(intent, reply, output)

    if intent == "weather":
        if not shipments:
            return result(intent, "I could not find a shipment for that route.")
        s = shipments[0]
        try:
            report = WeatherService().route_report(s.origin, s.destination, None, db, s.customer_id, s.id)
        except HTTPException as exc:
            if exc.status_code not in (404, 422):
                raise
            return result(intent, "Weather information is unavailable for this route at the moment.")
        return result(intent, f"Weather screening for {s.origin} to {s.destination}: {report.risk.level} risk.",
            [{"origin": s.origin, "destination": s.destination, "risk": report.risk.level,
              "freshness": [x.freshness_status for x in report.segments],
              "limitations": report.risk.limitations}])

    if intent == "route":
        match = re.search(r"\b(?:from|origin)\s+(.+?)\s+(?:to|destination)\s+(.+?)(?:[?.!,]|$)", request.message, re.I)
        if match:
            origin, destination = (x.strip() for x in match.groups())
        elif len(shipments) == 1:
            origin, destination = shipments[0].origin, shipments[0].destination
        else:
            return result(intent, "Please name both ports or select a shipment to check route options.")
        try:
            route = RouteOptimizationAgent.optimize_route(RouteOptimizationRequest(origin=origin, destination=destination), db=db)
            selected = route.selected_route
            return result(intent, f"Route {selected.route_id} from {selected.origin} to {selected.destination} "
                f"has an estimated transit of {selected.transit_days:g} days, "
                f"{selected.distance_nm:,.0f} nautical miles and {selected.transshipments} transshipments.")
        except (ValueError, NoRouteFoundException):
            return result(intent, "Route options are unavailable for those ports.")

    return result(intent, "Please ask about shipments, quotations, customs, or weather.")
