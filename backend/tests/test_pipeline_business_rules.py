from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from app.agents.route_agent.agent import RouteOptimizationAgent
from app.agents.route_agent.schemas import RouteCandidate
from app.services.currency_service import CurrencyService
from app.services.quotation_service import QuotationService


@pytest.fixture(autouse=True)
def clear_fx_cache():
    CurrencyService.clear_cache()
    yield
    CurrencyService.clear_cache()


def test_fx_live_cache_and_precision():
    response = MagicMock()
    response.json.return_value = {"result": "success", "base_code": "USD", "rates": {"USD": 1, "EUR": 0.9234567}}
    with patch("app.services.currency_service.httpx.get", return_value=response) as get:
        first = CurrencyService.convert_usd_amount(Decimal("1000"), "EUR")
        second = CurrencyService.convert_usd_amount(Decimal("1000"), "EUR")
    assert first.fx_data_status == "LIVE_PROVIDER"
    assert second.fx_data_status == "CACHED_PROVIDER"
    assert first.exchange_rate == Decimal("0.923457")
    assert first.converted_amount == Decimal("923.46")
    assert first.exchange_rate_timestamp == second.exchange_rate_timestamp
    assert get.call_count == 1


@pytest.mark.parametrize("payload", [
    {"result": "error", "rates": {"EUR": 1}},
    {"base_code": "EUR", "rates": {"EUR": 1}},
    {"rates": {"USD": 2, "EUR": 1}},
    {"rates": {"EUR": "NaN"}},
])
def test_invalid_provider_data_falls_back_to_usd(payload):
    response = MagicMock()
    response.json.return_value = payload
    with patch("app.services.currency_service.httpx.get", return_value=response):
        result = CurrencyService.convert_usd_amount(Decimal("100"), "EUR")
    assert result.fx_data_status == "USD_FALLBACK"
    assert result.display_currency == "USD"
    assert result.converted_amount == Decimal("100.00")


def test_mock_is_labeled_and_does_not_populate_cache():
    result = CurrencyService.convert_usd_amount(Decimal("100"), "EUR", rate_override=Decimal("0.8"))
    assert result.fx_data_status == "MOCK_TEST"
    assert not CurrencyService._cached_rates


def test_accepting_expired_accepted_quote_preserves_snapshot():
    quote = SimpleNamespace(status="ACCEPTED", valid_until=datetime.now(timezone.utc)-timedelta(days=1),
                            is_snapshot_locked=True, exchange_rate=Decimal("0.9"))
    db = MagicMock()
    with patch.object(QuotationService, "get_quotation_by_id", return_value=quote):
        assert QuotationService.accept_quotation(db, "q", MagicMock()) is quote
    assert quote.status == "ACCEPTED"
    assert quote.exchange_rate == Decimal("0.9")
    db.commit.assert_not_called()


def test_expired_generated_quote_cannot_be_accepted():
    quote = SimpleNamespace(status="GENERATED", valid_until=datetime.now(timezone.utc)-timedelta(days=1), quote_number="Q")
    db = MagicMock()
    with patch.object(QuotationService, "get_quotation_by_id", return_value=quote):
        with pytest.raises(HTTPException) as exc:
            QuotationService.accept_quotation(db, "q", MagicMock())
    assert exc.value.status_code == 400
    assert quote.status == "EXPIRED"


def test_route_stop_requires_verified_valid_coordinates():
    loader = MagicMock()
    loader.get_stops_for_route.return_value = [
        dict(sequence_order=1, port_name="Chennai", port_role="ORIGIN", latitude=13, longitude=80, is_verified=True),
        dict(sequence_order=2, port_name="Singapore", port_role="TRANSSHIPMENT", latitude=1, longitude=None, is_verified=False),
        dict(sequence_order=3, port_name="Rotterdam", port_role="DESTINATION", latitude=51, longitude=4, is_verified=True),
    ]
    route = RouteCandidate(route_id="R", origin="Chennai", destination="Rotterdam", distance_nm=1,
                           transit_days=1, transshipments=1, route_type="Transshipment", base_freight_usd=1)
    RouteOptimizationAgent(loader)._enrich_candidate_geography(route)
    assert route.origin_coords == [13, 80]
    assert route.destination_coords == [51, 4]
    assert not route.has_verified_intermediate_stops
    assert route.geometry_status == "ENDPOINTS_ONLY_UNVERIFIED_STOPS"
