from datetime import datetime, timedelta, timezone
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from app.api.v1.deps import get_current_admin, get_current_customer, get_current_user
from app.database.session import get_db
from app.models.quotation import Quotation
from app.models.shipment import ShipmentRequest
from app.models.user import User, UserRole
from app.models.weather import WeatherAssessment, WeatherSyncLog, WeatherThresholdConfig
from app.schemas.weather import RouteWeatherReport
from app.services.audit_service import AuditService
from app.services.weather_service import WeatherService

router = APIRouter(prefix="/weather", tags=["Weather Intelligence"])


class ThresholdUpdate(BaseModel):
    wind_moderate_kmh: float = Field(gt=0)
    wind_high_kmh: float = Field(gt=0)
    wind_critical_kmh: float = Field(gt=0)
    wave_moderate_m: float = Field(gt=0)
    wave_high_m: float = Field(gt=0)
    wave_critical_m: float = Field(gt=0)
    precip_moderate_mm: float = Field(ge=0)
    precip_high_mm: float = Field(ge=0)
    visibility_low_m: float = Field(gt=0)
    freshness_minutes: int = Field(ge=15, le=1440)

    @model_validator(mode="after")
    def thresholds_ascending(self):
        for low, medium, high in ((self.wind_moderate_kmh, self.wind_high_kmh, self.wind_critical_kmh),
                                  (self.wave_moderate_m, self.wave_high_m, self.wave_critical_m),
                                  (self.precip_moderate_mm, self.precip_high_mm, float("inf"))):
            if not low < medium < high:
                raise ValueError("Weather risk thresholds must increase from moderate to high to critical.")
        return self


@router.get("/route", response_model=RouteWeatherReport)
def get_route_weather(origin: str = Query(..., min_length=2), destination: str = Query(..., min_length=2),
                      route_id: str | None = None, shipment_id: str | None = None,
                      db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if shipment_id:
        shipment = db.get(ShipmentRequest, shipment_id)
        if not shipment or (current_user.role != UserRole.ADMIN.value and shipment.customer_id != current_user.id):
            raise HTTPException(status_code=404, detail="Shipment not found.")
        if origin.strip().casefold() != shipment.origin.casefold() or destination.strip().casefold() != shipment.destination.casefold():
            raise HTTPException(status_code=409, detail="Weather corridor must match the selected shipment.")
    try:
        return WeatherService().route_report(origin.strip(), destination.strip(), route_id, db,
            shipment.customer_id if shipment_id else current_user.id, shipment_id, current_user)
    except HTTPException:
        raise


@router.get("/shipments")
def my_weather_assessments(db: Session = Depends(get_db), customer: User = Depends(get_current_customer)):
    records = db.query(WeatherAssessment).filter(WeatherAssessment.customer_id == customer.id,
        WeatherAssessment.shipment_id.is_not(None)).order_by(WeatherAssessment.fetched_at.desc()).all()
    return [WeatherService.report_from_record(record).model_dump(mode="json") for record in records]


@router.get("/shipments/{shipment_id}/history")
def shipment_weather_history(shipment_id: str, db: Session = Depends(get_db), customer: User = Depends(get_current_customer)):
    shipment = db.get(ShipmentRequest, shipment_id)
    if not shipment or shipment.customer_id != customer.id:
        raise HTTPException(status_code=404, detail="Shipment not found.")
    records = db.query(WeatherAssessment).filter(WeatherAssessment.shipment_id == shipment_id).order_by(WeatherAssessment.fetched_at.desc()).limit(100).all()
    return [WeatherService.report_from_record(record).model_dump(mode="json") for record in records]


@router.post("/shipments/{shipment_id}/assess", response_model=RouteWeatherReport)
def assess_shipment_weather(shipment_id: str, route_id: str | None = None,
                            db: Session = Depends(get_db), customer: User = Depends(get_current_customer)):
    shipment = db.get(ShipmentRequest, shipment_id)
    if not shipment or shipment.customer_id != customer.id:
        raise HTTPException(status_code=404, detail="Shipment not found.")
    if not route_id:
        quote = db.query(Quotation).filter(Quotation.shipment_id == shipment.id).order_by(Quotation.created_at.desc()).first()
        route_id = quote.selected_route_id if quote else None
    return WeatherService().route_report(shipment.origin, shipment.destination, route_id, db, customer.id, shipment.id, customer)


@router.get("/shipments/{shipment_id}/report.pdf")
def shipment_weather_pdf(shipment_id: str, db: Session = Depends(get_db), customer: User = Depends(get_current_customer)):
    shipment = db.get(ShipmentRequest, shipment_id)
    if not shipment or shipment.customer_id != customer.id:
        raise HTTPException(status_code=404, detail="Shipment not found.")
    report = db.query(WeatherAssessment).filter(WeatherAssessment.shipment_id == shipment.id).order_by(WeatherAssessment.fetched_at.desc()).first()
    if not report:
        raise HTTPException(status_code=404, detail="Run a weather assessment before downloading its report.")
    return _weather_pdf(WeatherService.report_from_record(report))


@router.get("/admin/dashboard")
def admin_weather_dashboard(risk: str | None = None, shipment_id: str | None = None,
                            date_from: datetime | None = None, date_to: datetime | None = None,
                            db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    query = db.query(WeatherAssessment)
    if risk: query = query.filter(WeatherAssessment.overall_risk_level == risk.lower())
    if shipment_id: query = query.filter(WeatherAssessment.shipment_id == shipment_id)
    if date_from: query = query.filter(WeatherAssessment.fetched_at >= date_from)
    if date_to: query = query.filter(WeatherAssessment.fetched_at <= date_to)
    rows = query.order_by(WeatherAssessment.fetched_at.desc()).limit(500).all()
    logs = db.query(WeatherSyncLog).order_by(WeatherSyncLog.created_at.desc()).limit(100).all()
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    recent_failures = sum(1 for log in logs if log.status == "FAILED" and log.created_at >= cutoff)
    last_success = next((log.created_at for log in logs if log.status == "SUCCESS"), None)
    return {"monitored_shipments": db.query(WeatherAssessment.shipment_id).filter(WeatherAssessment.is_monitored.is_(True)).distinct().count(),
        "high_risk_shipments": db.query(WeatherAssessment.shipment_id).filter(WeatherAssessment.is_monitored.is_(True), WeatherAssessment.overall_risk_level.in_(["high", "critical"])).distinct().count(),
        "assessments": [WeatherService.report_from_record(row).model_dump(mode="json") for row in rows],
        "provider_status": {"provider": "Open-Meteo", "last_sync": logs[0].created_at if logs else None,
            "last_successful_sync": last_success,
            "last_status": logs[0].status if logs else "NO_SYNC_RECORDED", "failures_24h": recent_failures},
        "sync_history": [{"id": x.id, "status": x.status, "endpoint_type": x.endpoint_type, "origin": x.origin,
            "destination": x.destination, "shipment_id": x.shipment_id, "latency_ms": x.latency_ms,
            "error_message": x.error_message, "created_at": x.created_at} for x in logs],
        "thresholds": _threshold_dict(WeatherService().thresholds(db))}


@router.get("/admin/thresholds")
def get_thresholds(db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    return _threshold_dict(WeatherService().thresholds(db))


@router.put("/admin/thresholds")
def update_thresholds(data: ThresholdUpdate, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    config = WeatherService().thresholds(db)
    old = _threshold_dict(config)
    for key, value in data.model_dump().items(): setattr(config, key, value)
    config.updated_by = admin.id
    config.updated_at = datetime.now(timezone.utc)
    db.commit(); db.refresh(config)
    AuditService.log(db, "UPDATE_WEATHER_THRESHOLDS", "WEATHER_CONFIG", config.id, admin.id, admin.email,
                     {"previous": old, "new": _threshold_dict(config)})
    return _threshold_dict(config)


@router.get("/admin/shipments/{shipment_id}/report.pdf")
def admin_shipment_weather_pdf(shipment_id: str, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    record = db.query(WeatherAssessment).filter(WeatherAssessment.shipment_id == shipment_id).order_by(WeatherAssessment.fetched_at.desc()).first()
    if not record: raise HTTPException(status_code=404, detail="Weather assessment not found.")
    return _weather_pdf(WeatherService.report_from_record(record))


def _threshold_dict(item: WeatherThresholdConfig):
    return {name: getattr(item, name) for name in ("id", "wind_moderate_kmh", "wind_high_kmh", "wind_critical_kmh",
        "wave_moderate_m", "wave_high_m", "wave_critical_m", "precip_moderate_mm", "precip_high_mm", "visibility_low_m",
        "freshness_minutes", "updated_by", "updated_at")}


def _weather_pdf(report: RouteWeatherReport):
    buffer = BytesIO(); pdf = canvas.Canvas(buffer, pagesize=letter); _, height = letter
    lines = ["FreightQuote Weather Screening Assessment", f"Assessment: {report.assessment_id or 'unpersisted'}",
        f"Route: {report.origin.location.name} -> {report.destination.location.name}",
        f"Route ID: {report.route_id or 'Not assigned'}", f"Risk: {report.risk.level.upper()} (score {report.risk.score})",
        f"Provider retrieval time: {report.provider_updated_at or 'Unavailable'}", "", "Verified route segments:"]
    for item in report.segments:
        wind = item.observations.wind_speed_kmh if item.observations else None
        wave = item.marine.wave_height_m if item.marine else None
        lines.append(f"{item.location.role}: {item.location.name} ({item.location.latitude:.4f}, {item.location.longitude:.4f}) | Wind {wind if wind is not None else 'unavailable'} km/h | Wave {wave if wave is not None else 'unavailable'} m | Data {item.freshness_status}")
    lines.extend(["", "Risk reasons:", *[f"- {reason}" for reason in report.risk.reasons], "", "Limitations:", *[f"- {reason}" for reason in report.route_limitations + report.risk.limitations]])
    y = height - 48
    for line in lines:
        if y < 48: pdf.showPage(); y = height - 48
        pdf.drawString(42, y, line[:130]); y -= 15
    pdf.save(); buffer.seek(0)
    return StreamingResponse(buffer, media_type="application/pdf", headers={"Content-Disposition": "attachment; filename=weather_assessment.pdf"})
