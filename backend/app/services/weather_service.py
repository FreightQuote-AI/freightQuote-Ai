from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.agents.route_agent.matcher import PORT_COORDINATES, normalize_port_name
from app.core.config import settings
from app.models.customs import CustomsAuditEntry
from app.models.dataset import DatasetRoute, RouteDataset
from app.models.notification import Notification
from app.models.shipment import ShipmentRequest
from app.models.user import User
from app.models.weather import WeatherAssessment, WeatherRouteSegment, WeatherSyncLog, WeatherThresholdConfig
from app.schemas.weather import Location, WeatherConditions, WeatherLocationReport, RouteWeatherReport, RiskAssessment
from app.services.audit_service import AuditService
from app.services.notification_service import NotificationService
from app.services.weather_provider import OpenMeteoProvider, WeatherProviderError


class WeatherService:
    def __init__(self) -> None:
        self.provider = OpenMeteoProvider(settings.OPEN_METEO_FORECAST_API_URL,
            settings.OPEN_METEO_MARINE_API_URL, settings.OPEN_METEO_GEOCODING_API_URL,
            settings.WEATHER_API_TIMEOUT_SECONDS)

    def route_report(self, origin: str, destination: str, route_id: str | None = None,
                     db: Session | None = None, customer_id: str | None = None,
                     shipment_id: str | None = None, actor: User | None = None) -> RouteWeatherReport:
        route_stops = self._route_stops(db, route_id, origin, destination) if route_id and db else []
        if route_id and not route_stops:
            raise HTTPException(status_code=404, detail="Selected route has no active route record or verified coordinates.")
        if not route_stops:
            route_stops = self._endpoint_stops(origin, destination)
        if len(route_stops) < 2:
            raise HTTPException(status_code=422, detail="Verified port coordinates are unavailable for this route. Weather was not queried for city-centre guesses.")

        retrieved = datetime.now(timezone.utc)
        reports = [self.location_report(stop, retrieved) for stop in route_stops]
        threshold = self.thresholds(db)
        for item in reports:
            item.risk = self.assess_risk([item], threshold)
        risk = self.assess_risk(reports, threshold)
        report = RouteWeatherReport(
            shipment_id=shipment_id, route_id=route_id,
            origin=reports[0], destination=reports[-1], segments=reports,
            route_limitations=[
                "Open-Meteo forecast and marine grid values are screening data, not vessel observations or an official maritime safety classification.",
                "Weather is sampled at verified route ports and transshipment stops only; no ocean waypoint has been invented.",
            ] + (["This route has no recorded intermediate stop coordinates; conditions between endpoints are not assessed."] if len(reports) == 2 and route_id else []),
            risk=risk, provider_updated_at=retrieved,
            raw_provider_status={"provider": "Open-Meteo", "retrieved_at": retrieved.isoformat(),
                "segments": [{"name": x.location.name, "forecast": x.forecast is not None and not x.forecast.unavailable,
                              "marine": x.marine is not None and not x.marine.unavailable,
                              "freshness": x.freshness_status} for x in reports]},
        )
        if db:
            report = self._persist(db, report, actor, customer_id, shipment_id)
        return report

    def _route_stops(self, db: Session, route_id: str, origin: str, destination: str) -> list[Location]:
        active = db.query(RouteDataset).filter(RouteDataset.is_active.is_(True)).order_by(RouteDataset.uploaded_at.desc()).first()
        if not active:
            return []
        route = db.query(DatasetRoute).filter(DatasetRoute.dataset_id == active.id,
            DatasetRoute.route_id == route_id).first()
        if not route:
            return []
        if normalize_port_name(route.origin).casefold() != normalize_port_name(origin).casefold() or normalize_port_name(route.destination).casefold() != normalize_port_name(destination).casefold():
            raise HTTPException(status_code=409, detail="Selected route does not match the shipment corridor.")
        stops = []
        for stop in route.stops:
            if stop.latitude is None or stop.longitude is None or not stop.is_verified:
                continue
            stops.append(Location(name=stop.port_name, latitude=stop.latitude, longitude=stop.longitude,
                role=stop.port_role, coordinates_verified=True))
        if not stops:
            return self._endpoint_stops(origin, destination)
        stops.sort(key=lambda item: 0 if item.role == "ORIGIN" else 2 if item.role == "DESTINATION" else 1)
        return stops

    @staticmethod
    def _endpoint_stops(origin: str, destination: str) -> list[Location]:
        def lookup(name: str, role: str) -> Location | None:
            canonical = normalize_port_name(name)
            coords = PORT_COORDINATES.get(canonical)
            if coords is None:
                return None
            return Location(name=canonical, latitude=coords[0], longitude=coords[1], role=role, coordinates_verified=True)
        first, last = lookup(origin, "ORIGIN"), lookup(destination, "DESTINATION")
        return [x for x in (first, last) if x is not None]

    def location_report(self, location: Location, retrieved: datetime | None = None) -> WeatherLocationReport:
        retrieved = retrieved or datetime.now(timezone.utc)
        warnings: list[str] = []
        forecast_payload: dict[str, Any] = {}
        marine_payload: dict[str, Any] = {}
        try:
            forecast_payload = self.provider.forecast(location.latitude, location.longitude)
        except WeatherProviderError:
            warnings.append("Open-Meteo forecast data is currently unavailable for this segment.")
        try:
            marine_payload = self.provider.marine(location.latitude, location.longitude)
        except WeatherProviderError:
            warnings.append("Open-Meteo Marine data is currently unavailable for this segment.")
        current = self._forecast_current(forecast_payload) if forecast_payload else None
        forecast = self._forecast_hourly(forecast_payload) if forecast_payload else None
        marine = self._marine_hourly(marine_payload) if marine_payload else None
        current_time = current.observed_at if current else None
        stale = bool(current_time and (retrieved - self._aware(current_time)).total_seconds() > settings.WEATHER_RISK_FRESHNESS_MINUTES * 60)
        freshness = "UNAVAILABLE" if not current and not marine else "STALE" if stale else "FRESH"
        if stale:
            warnings.append("Latest provider current-condition timestamp is older than the configured freshness window.")
        return WeatherLocationReport(location=location, observations=current, forecast=forecast, marine=marine,
            retrieved_at=retrieved, freshness_status=freshness, warnings=warnings)

    def _forecast_current(self, payload: dict[str, Any]) -> WeatherConditions:
        current = payload.get("current") or {}
        required = ("temperature_2m", "precipitation", "wind_speed_10m", "wind_direction_10m", "wind_gusts_10m", "visibility", "weather_code")
        unavailable = [key for key in required if current.get(key) is None]
        return WeatherConditions(source="Open-Meteo Forecast API", data_classification="CURRENT_PROVIDER", observed_at=self._parse_time(current.get("time")),
            temperature_c=self._number(current.get("temperature_2m")), precipitation_mm=self._number(current.get("precipitation")),
            wind_speed_kmh=self._number(current.get("wind_speed_10m")), wind_direction_degrees=self._number(current.get("wind_direction_10m")),
            wind_gusts_kmh=self._number(current.get("wind_gusts_10m")), visibility_m=self._number(current.get("visibility")),
            unavailable=unavailable)

    def _forecast_hourly(self, payload: dict[str, Any]) -> WeatherConditions:
        hourly = payload.get("hourly") or {}
        timeline = []
        times = hourly.get("time") or []
        keys = {"temperature_c": "temperature_2m", "precipitation_mm": "precipitation", "wind_speed_kmh": "wind_speed_10m",
                "wind_direction_degrees": "wind_direction_10m", "wind_gusts_kmh": "wind_gusts_10m", "visibility_m": "visibility", "weather_code": "weather_code"}
        for index, time_value in enumerate(times[:168]):
            entry = {"time": time_value}
            for name, key in keys.items():
                values = hourly.get(key) or []
                entry[name] = self._number(values[index]) if index < len(values) else None
            timeline.append(entry)
        missing = [key for key in keys.values() if key not in hourly]
        return WeatherConditions(source="Open-Meteo Forecast API", data_classification="FORECAST", forecast_for=self._parse_time(times[0]) if times else None,
            unavailable=missing, timeline=timeline)

    def _marine_hourly(self, payload: dict[str, Any]) -> WeatherConditions:
        hourly = payload.get("hourly") or {}
        times = hourly.get("time") or []
        mapping = {"wave_height_m": "wave_height", "wave_direction_degrees": "wave_direction", "wave_period_s": "wave_period",
                   "swell_height_m": "swell_wave_height", "swell_direction_degrees": "swell_wave_direction", "swell_period_s": "swell_wave_period"}
        timeline = []
        for index, time_value in enumerate(times[:168]):
            entry = {"time": time_value}
            for name, key in mapping.items():
                values = hourly.get(key) or []
                entry[name] = self._number(values[index]) if index < len(values) else None
            timeline.append(entry)
        first = {name: (self._number((hourly.get(key) or [])[0]) if hourly.get(key) else None) for name, key in mapping.items()}
        return WeatherConditions(source="Open-Meteo Marine API", data_classification="FORECAST", forecast_for=self._parse_time(times[0]) if times else None,
            unavailable=[key for key in mapping.values() if key not in hourly], timeline=timeline, **first)

    def thresholds(self, db: Session | None) -> WeatherThresholdConfig:
        if not db:
            return WeatherThresholdConfig(
                wind_moderate_kmh=settings.WEATHER_RISK_WIND_KMH_MODERATE,
                wind_high_kmh=settings.WEATHER_RISK_WIND_KMH_HIGH,
                wind_critical_kmh=getattr(settings, "WEATHER_RISK_WIND_KMH_CRITICAL", 65.0),
                wave_moderate_m=settings.WEATHER_RISK_WAVE_M_MODERATE,
                wave_high_m=settings.WEATHER_RISK_WAVE_M_HIGH,
                wave_critical_m=getattr(settings, "WEATHER_RISK_WAVE_M_CRITICAL", 6.0),
                precip_moderate_mm=5, precip_high_mm=15, visibility_low_m=2000,
                freshness_minutes=settings.WEATHER_RISK_FRESHNESS_MINUTES)
        config = db.query(WeatherThresholdConfig).filter_by(config_name="DEFAULT_WEATHER_POLICY").first()
        if not config:
            config = WeatherThresholdConfig(config_name="DEFAULT_WEATHER_POLICY",
                wind_moderate_kmh=settings.WEATHER_RISK_WIND_KMH_MODERATE,
                wind_high_kmh=settings.WEATHER_RISK_WIND_KMH_HIGH,
                wind_critical_kmh=getattr(settings, "WEATHER_RISK_WIND_KMH_CRITICAL", 65.0),
                wave_moderate_m=settings.WEATHER_RISK_WAVE_M_MODERATE,
                wave_high_m=settings.WEATHER_RISK_WAVE_M_HIGH,
                wave_critical_m=getattr(settings, "WEATHER_RISK_WAVE_M_CRITICAL", 6.0),
                freshness_minutes=settings.WEATHER_RISK_FRESHNESS_MINUTES)
            db.add(config); db.commit(); db.refresh(config)
        return config

    @staticmethod
    def assess_risk(reports: list[WeatherLocationReport], threshold: WeatherThresholdConfig) -> RiskAssessment:
        score = 0; reasons: list[str] = []; assessed = 0
        for report in reports:
            conditions = [condition for condition in (report.observations, report.forecast, report.marine) if condition is not None]
            values: dict[str, list[float]] = {"wind": [], "waves": [], "precipitation": [], "visibility": []}
            for condition in conditions:
                wind = condition.wind_gusts_kmh if condition.wind_gusts_kmh is not None else condition.wind_speed_kmh
                if wind is not None: values["wind"].append(wind)
                if condition.wave_height_m is not None: values["waves"].append(condition.wave_height_m)
                if condition.precipitation_mm is not None: values["precipitation"].append(condition.precipitation_mm)
                if condition.visibility_m is not None: values["visibility"].append(condition.visibility_m)
                for point in condition.timeline:
                    wind = point.get("wind_gusts_kmh") if point.get("wind_gusts_kmh") is not None else point.get("wind_speed_kmh")
                    if wind is not None: values["wind"].append(float(wind))
                    if point.get("wave_height_m") is not None: values["waves"].append(float(point["wave_height_m"]))
                    if point.get("precipitation_mm") is not None: values["precipitation"].append(float(point["precipitation_mm"]))
                    if point.get("visibility_m") is not None: values["visibility"].append(float(point["visibility_m"]))
            for field, samples, levels, label in (
                ("wind", values["wind"], (threshold.wind_moderate_kmh, threshold.wind_high_kmh, threshold.wind_critical_kmh), "km/h"),
                ("waves", values["waves"], (threshold.wave_moderate_m, threshold.wave_high_m, threshold.wave_critical_m), "m"),
                ("precipitation", values["precipitation"], (threshold.precip_moderate_mm, threshold.precip_high_mm, float("inf")), "mm"),
            ):
                if not samples: continue
                value = max(samples); assessed += 1
                if value >= levels[2]: score += 4; reasons.append(f"Critical forecast {field} at {report.location.name}: peak {value:.1f} {label} (configured threshold {levels[2]:.1f}).")
                elif value >= levels[1]: score += 2; reasons.append(f"High forecast {field} at {report.location.name}: peak {value:.1f} {label} (configured threshold {levels[1]:.1f}).")
                elif value >= levels[0]: score += 1; reasons.append(f"Moderate forecast {field} at {report.location.name}: peak {value:.1f} {label} (configured threshold {levels[0]:.1f}).")
            visibility = min(values["visibility"]) if values["visibility"] else None
            if visibility is not None:
                assessed += 1
                if visibility < threshold.visibility_low_m:
                    score += 2; reasons.append(f"Low forecast visibility at {report.location.name}: minimum {visibility:.0f} m (configured threshold {threshold.visibility_low_m:.0f} m).")
            weather_codes = [x.get("weather_code") for condition in conditions for x in condition.timeline if x.get("weather_code") is not None]
            if any(code in {95, 96, 99} for code in weather_codes):
                score += 2; reasons.append(f"Thunderstorm indicator appears in the forecast timeline at {report.location.name}.")
        if any(r.freshness_status != "FRESH" for r in reports):
            score += 1; reasons.append("One or more route segments have stale or unavailable provider data; uncertainty increased.")
        if not assessed:
            level = "unknown"
            reasons.append("Weather measurements are unavailable for all verified route segments.")
        else:
            level = "critical" if score >= 8 else "high" if score >= 4 else "moderate" if score >= 2 else "low"
        return RiskAssessment(level=level, score=score, reasons=reasons,
            limitations=["Internal operational screening only; not an official maritime safety classification.",
                         "No vessel speed, draft, weather-routing model, or actual onboard observations are available."])

    def _persist(self, db: Session, report: RouteWeatherReport, actor: User | None,
                 customer_id: str | None, shipment_id: str | None) -> RouteWeatherReport:
        now = datetime.now(timezone.utc)
        previous = None
        if shipment_id:
            previous = db.query(WeatherAssessment).filter(WeatherAssessment.shipment_id == shipment_id).order_by(WeatherAssessment.fetched_at.desc()).first()
        previous_level = previous.overall_risk_level if previous else None
        payload = report.model_dump(mode="json")
        assessment = WeatherAssessment(customer_id=customer_id, shipment_id=shipment_id, route_id=report.route_id,
            origin=report.origin.location.name, destination=report.destination.location.name,
            assessment_type="CURRENT_AND_FORECAST", overall_risk_level=report.risk.level,
            risk_score=report.risk.score, reasons_json=report.risk.reasons,
            limitations_json=report.route_limitations + report.risk.limitations,
            provider_status_json=report.raw_provider_status, report_payload_json=payload,
            is_monitored=shipment_id is not None, data_freshness_status="STALE" if any(x.freshness_status != "FRESH" for x in report.segments) else "FRESH",
            fetched_at=now)
        db.add(assessment); db.flush()
        for order, item in enumerate(report.segments, start=1):
            current = item.observations; marine = item.marine
            db.add(WeatherRouteSegment(assessment_id=assessment.id, sequence_order=order, segment_label=item.location.name,
                port_name=item.location.name, segment_role=item.location.role, latitude=item.location.latitude,
                longitude=item.location.longitude, coords_verified=item.location.coordinates_verified,
                wind_speed_kmh=current.wind_speed_kmh if current else None,
                wind_gusts_kmh=current.wind_gusts_kmh if current else None,
                wind_direction_degrees=current.wind_direction_degrees if current else None,
                wave_height_m=marine.wave_height_m if marine else None,
                wave_direction_degrees=marine.wave_direction_degrees if marine else None,
                wave_period_s=marine.wave_period_s if marine else None,
                swell_height_m=marine.swell_height_m if marine else None,
                precipitation_mm=current.precipitation_mm if current else None,
                temperature_c=current.temperature_c if current else None,
                visibility_m=current.visibility_m if current else None,
                risk_level=report.risk.level, risk_score=report.risk.score,
                risk_reasons_json=report.risk.reasons,
                forecast_timeline_json={"weather": item.forecast.timeline if item.forecast else [], "marine": marine.timeline if marine else []},
                data_classification="CURRENT_AND_FORECAST", unavailable_fields_json=(current.unavailable if current else []) + (marine.unavailable if marine else []),
                observed_at=current.observed_at if current else None))
        db.flush()
        report.assessment_id = assessment.id
        status = report.risk.level
        if shipment_id and report.risk.level in {"high", "critical", "unknown"}:
            shipment = db.get(ShipmentRequest, shipment_id)
            if shipment:
                key = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:20]
                NotificationService.create_notification(db, shipment.customer_id, "WEATHER",
                    "CRITICAL" if status == "critical" else "HIGH" if status == "high" else "WARNING",
                    f"Weather screening: {status.title()}", "; ".join(report.risk.reasons[:3]), shipment_id,
                    f"weather:{shipment_id}:{status}:{key}", dedup_unread_only=False)
                if report.risk.level in {"high", "critical"}:
                    for admin_id, in db.query(User.id).filter(User.role == "ADMIN", User.is_active.is_(True)).all():
                        NotificationService.create_notification(db, admin_id, "WEATHER",
                            "CRITICAL" if status == "critical" else "HIGH", f"High weather risk: {status.title()}",
                            f"Shipment {shipment_id} ({report.origin.location.name} to {report.destination.location.name}): " + "; ".join(report.risk.reasons[:3]),
                            shipment_id, f"weather-admin:{shipment_id}:{status}:{key}:{admin_id}", dedup_unread_only=False)
        if shipment_id and previous_level and previous_level != status:
            shipment = db.get(ShipmentRequest, shipment_id)
            if shipment:
                NotificationService.create_notification(db, shipment.customer_id, "WEATHER", "WARNING",
                    "Weather screening level changed", f"Screening moved from {previous_level} to {status}.", shipment_id,
                    f"weather-change:{assessment.id}:{previous_level}:{status}", dedup_unread_only=False)
        log_status = "FAILED" if all(x.freshness_status == "UNAVAILABLE" for x in report.segments) else "PARTIAL" if any(x.freshness_status != "FRESH" for x in report.segments) else "SUCCESS"
        db.add(WeatherSyncLog(provider_name="Open-Meteo", endpoint_type="route_sync", status=log_status,
            origin=report.origin.location.name, destination=report.destination.location.name, shipment_id=shipment_id,
            triggered_by_user_id=actor.id if actor else None, latency_ms=None,
            error_message="At least one provider segment was unavailable." if log_status != "SUCCESS" else None))
        db.commit(); db.refresh(assessment)
        return report

    @staticmethod
    def report_from_record(record: WeatherAssessment) -> RouteWeatherReport:
        payload = record.report_payload_json or {}
        payload["assessment_id"] = record.id
        return RouteWeatherReport.model_validate(payload)

    @staticmethod
    def _number(value: Any) -> float | None:
        try: return None if value is None else float(value)
        except (TypeError, ValueError): return None

    @staticmethod
    def _parse_time(value: str | None) -> datetime | None:
        if not value: return None
        try: return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError: return None

    @staticmethod
    def _aware(value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
