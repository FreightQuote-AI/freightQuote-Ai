from types import SimpleNamespace as NS
from unittest.mock import patch

from app.api.v1.custom_agent import chat, ChatRequest
from app.models.shipment import ShipmentRequest
from app.models.quotation import Quotation
from app.models.customs import CustomsShipmentAssessment
from app.models.shipment_document import ShipmentDocument
from app.models.weather import WeatherAssessment


class Query:
    def __init__(self, rows):
        self.rows = list(rows)

    def filter(self, *expressions):
        rows = self.rows
        for expression in expressions:
            key = expression.left.key
            value = expression.right.value
            rows = [row for row in rows if getattr(row, key) == value]
        return Query(rows)

    def filter_by(self, **values):
        return Query(row for row in self.rows if all(getattr(row, k) == v for k, v in values.items()))

    def order_by(self, *args):
        return self

    def all(self):
        return self.rows

    def first(self):
        return self.rows[0] if self.rows else None


class Database:
    def __init__(self, rows):
        self.rows = rows

    def query(self, model):
        return Query(self.rows.get(model, []))


def shipment(identifier, status="PENDING", destination="Rotterdam"):
    return NS(id=identifier, customer_id="customer", origin="Chennai", destination=destination,
              status=status, cargo_type="Textiles", container_quantity=1, container_type="20FT Standard",
              created_at="2026-01-01", quotations=[], customer=NS(company_name="Acme", full_name="Acme User"))


def setup():
    shipments = [shipment("11111111-aaaa", "PENDING"), shipment("22222222-bbbb", "QUOTED"),
                 shipment("33333333-cccc", "BOOKED", "Singapore")]
    return Database({ShipmentRequest: shipments}), NS(id="customer", role="CUSTOMER")


def ask(db, user, message, shipment_id=None):
    return chat(ChatRequest(message=message, shipment_id=shipment_id), db, user)


def test_listing_counts_and_distinct_cards():
    db, user = setup()
    response = ask(db, user, "Show my shipments")
    assert response["summary"] == {"total": 3, "pending": 1, "quoted": 1, "booked_or_completed": 1}
    assert len({c["reference"] for c in response["data"]}) == 3
    assert all("customer" not in c for c in response["data"])


def test_duplicate_route_requires_selection_then_shows_chosen_status():
    db, user = setup()
    response = ask(db, user, "What is my Chennai to Rotterdam shipment status?")
    assert response["intent"] == "selection"
    assert response["reply"] == "I found multiple Chennai to Rotterdam shipments. Which shipment would you like me to check?"
    assert len(response["data"]) == 2
    selected = ask(db, user, "What is my Chennai to Rotterdam shipment status?", "22222222-bbbb")
    assert selected["data"][0]["status"] == "QUOTED"


def test_customs_uses_document_records():
    db, user = setup()
    db.rows[CustomsShipmentAssessment] = [NS(shipment_id="11111111-aaaa", admin_decision="PENDING",
        clearance_readiness="UNDER_ADMIN_REVIEW", missing_documents_json=["Packing list"])]
    db.rows[ShipmentDocument] = [NS(shipment_id="11111111-aaaa", is_latest=True, is_submitted=True,
        review_status="APPROVED", document_type="Invoice")]
    response = ask(db, user, "Are my customs documents complete?", "11111111-aaaa")
    assert response["data"][0]["approved_count"] == 1
    assert "1 required documents" in response["reply"]


def test_latest_quotation_and_weather_selection():
    db, user = setup()
    quote = NS(quote_number="FQ-001", shipment=db.rows[ShipmentRequest][0], status="GENERATED",
               converted_amount=None, estimated_total_usd=1200, transit_days=24)
    quote.customer_id = "customer"
    db.rows[Quotation] = [quote]
    assert ask(db, user, "Check my latest quotation")["data"][0]["reference"] == "FQ-001"
    assert ask(db, user, "Check weather for my shipment")["intent"] == "selection"
    report = NS(risk=NS(level="moderate", limitations=[]), segments=[NS(freshness_status="FRESH")])
    with patch("app.api.v1.custom_agent.WeatherService") as weather:
        weather.return_value.route_report.return_value = report
        response = ask(db, user, "Check weather for my shipment", "11111111-aaaa")
    assert response["data"][0]["risk"] == "moderate"


def test_admin_cards_include_operational_fields():
    db, _ = setup()
    response = ask(db, NS(id="admin", role="ADMIN"), "Show shipments")
    assert response["data"][0]["customer"] == "Acme"
    assert "customs_status" in response["data"][0]
    assert "weather_status" in response["data"][0]
