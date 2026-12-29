import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, Float, Text, DateTime, ForeignKey, Boolean, JSON, Index
from sqlalchemy.orm import relationship
from app.database.base import Base


class WeatherThresholdConfig(Base):
    __tablename__ = "weather_threshold_configs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    config_name = Column(String(64), nullable=False, unique=True, default="DEFAULT_WEATHER_POLICY")
    wind_moderate_kmh = Column(Float, nullable=False, default=30.0)
    wind_high_kmh = Column(Float, nullable=False, default=45.0)
    wind_critical_kmh = Column(Float, nullable=False, default=65.0)
    wave_moderate_m = Column(Float, nullable=False, default=2.5)
    wave_high_m = Column(Float, nullable=False, default=4.0)
    wave_critical_m = Column(Float, nullable=False, default=6.0)
    precip_moderate_mm = Column(Float, nullable=False, default=5.0)
    precip_high_mm = Column(Float, nullable=False, default=15.0)
    visibility_low_m = Column(Float, nullable=False, default=2000.0)
    freshness_minutes = Column(Integer, nullable=False, default=180)
    updated_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)


class WeatherAssessment(Base):
    __tablename__ = "weather_assessments"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    customer_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    shipment_id = Column(String(36), ForeignKey("shipment_requests.id", ondelete="SET NULL"), nullable=True, index=True)
    route_id = Column(String(32), nullable=True, index=True)
    origin = Column(String(128), nullable=False, index=True)
    destination = Column(String(128), nullable=False, index=True)
    provider_name = Column(String(64), nullable=False, default="Open-Meteo Weather & Marine")
    assessment_type = Column(String(32), nullable=False, default="CURRENT_AND_FORECAST")
    overall_risk_level = Column(String(32), nullable=False, default="unknown", index=True)
    risk_score = Column(Integer, nullable=False, default=0)
    reasons_json = Column(JSON, nullable=False, default=list)
    limitations_json = Column(JSON, nullable=False, default=list)
    provider_status_json = Column(JSON, nullable=False, default=dict)
    report_payload_json = Column(JSON, nullable=False, default=dict)
    is_monitored = Column(Boolean, nullable=False, default=False, index=True)
    data_freshness_status = Column(String(32), nullable=False, default="FRESH")
    fetched_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False, index=True)

    segments = relationship(
        "WeatherRouteSegment",
        back_populates="assessment",
        cascade="all, delete-orphan",
        order_by="WeatherRouteSegment.sequence_order",
    )

    __table_args__ = (
        Index("ix_weather_assessments_lane_created", "origin", "destination", "created_at"),
    )


class WeatherRouteSegment(Base):
    __tablename__ = "weather_route_segments"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    assessment_id = Column(String(36), ForeignKey("weather_assessments.id", ondelete="CASCADE"), nullable=False, index=True)
    sequence_order = Column(Integer, nullable=False)
    segment_label = Column(String(128), nullable=False)
    port_name = Column(String(128), nullable=False)
    segment_role = Column(String(32), nullable=False, default="PORT")  # ORIGIN | TRANSSHIPMENT | WAYPOINT | DESTINATION
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    coords_verified = Column(Boolean, nullable=False, default=False)
    wind_speed_kmh = Column(Float, nullable=True)
    wind_gusts_kmh = Column(Float, nullable=True)
    wind_direction_degrees = Column(Float, nullable=True)
    wave_height_m = Column(Float, nullable=True)
    wave_direction_degrees = Column(Float, nullable=True)
    wave_period_s = Column(Float, nullable=True)
    swell_height_m = Column(Float, nullable=True)
    precipitation_mm = Column(Float, nullable=True)
    temperature_c = Column(Float, nullable=True)
    visibility_m = Column(Float, nullable=True)
    sea_condition_label = Column(String(64), nullable=True)
    risk_level = Column(String(32), nullable=False, default="unknown")
    risk_score = Column(Integer, nullable=False, default=0)
    risk_reasons_json = Column(JSON, nullable=False, default=list)
    forecast_timeline_json = Column(JSON, nullable=False, default=list)
    data_classification = Column(String(32), nullable=False, default="CURRENT_AND_FORECAST")
    unavailable_fields_json = Column(JSON, nullable=False, default=list)
    observed_at = Column(DateTime(timezone=True), nullable=True)

    assessment = relationship("WeatherAssessment", back_populates="segments")


class WeatherSyncLog(Base):
    __tablename__ = "weather_sync_logs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    provider_name = Column(String(64), nullable=False, default="Open-Meteo")
    endpoint_type = Column(String(64), nullable=False)  # forecast | marine | geocode | route_sync
    status = Column(String(32), nullable=False, index=True)  # SUCCESS | PARTIAL | FAILED
    origin = Column(String(128), nullable=True)
    destination = Column(String(128), nullable=True)
    shipment_id = Column(String(36), ForeignKey("shipment_requests.id", ondelete="SET NULL"), nullable=True)
    latency_ms = Column(Integer, nullable=True)
    error_message = Column(Text, nullable=True)
    triggered_by_user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False, index=True)
