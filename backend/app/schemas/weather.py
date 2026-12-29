from datetime import datetime
from typing import Any
from pydantic import BaseModel, Field


class Location(BaseModel):
    name: str
    latitude: float
    longitude: float
    resolved_name: str | None = None
    role: str = "WAYPOINT"
    coordinates_verified: bool = False


class WeatherConditions(BaseModel):
    source: str
    data_classification: str = "FORECAST"
    observed_at: datetime | None = None
    forecast_for: datetime | None = None
    wind_speed_kmh: float | None = None
    wind_direction_degrees: float | None = None
    wind_gusts_kmh: float | None = None
    wave_height_m: float | None = None
    wave_direction_degrees: float | None = None
    wave_period_s: float | None = None
    swell_height_m: float | None = None
    swell_direction_degrees: float | None = None
    swell_period_s: float | None = None
    precipitation_mm: float | None = None
    temperature_c: float | None = None
    visibility_m: float | None = None
    unavailable: list[str] = Field(default_factory=list)
    timeline: list[dict[str, Any]] = Field(default_factory=list)


class RiskAssessment(BaseModel):
    level: str
    score: int
    reasons: list[str]
    limitations: list[str] = Field(default_factory=list)


class WeatherLocationReport(BaseModel):
    location: Location
    observations: WeatherConditions | None = None
    forecast: WeatherConditions | None = None
    marine: WeatherConditions | None = None
    provider: str = "Open-Meteo"
    retrieved_at: datetime
    freshness_status: str = "FRESH"
    risk: RiskAssessment | None = None
    warnings: list[str] = Field(default_factory=list)


class RouteWeatherReport(BaseModel):
    assessment_id: str | None = None
    shipment_id: str | None = None
    route_id: str | None = None
    origin: WeatherLocationReport
    destination: WeatherLocationReport
    segments: list[WeatherLocationReport] = Field(default_factory=list)
    route_limitations: list[str] = Field(default_factory=list)
    risk: RiskAssessment
    provider_updated_at: datetime | None = None
    raw_provider_status: dict[str, Any] = Field(default_factory=dict)
