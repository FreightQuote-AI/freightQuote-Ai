from datetime import datetime, timezone
from io import BytesIO
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import func
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from app.api.v1.deps import get_current_admin, get_current_customer
from app.database.session import get_db
from app.models.customs import CustomsAuditEntry, CustomsRule, CustomsRuleVersion, CustomsShipmentAssessment, HsCodeCatalog
from app.models.shipment import ShipmentRequest
from app.models.shipment_document import ShipmentDocument
from app.models.user import User, UserRole
from app.services.customs_service import CustomsService
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/customs", tags=["Customs Agent"])


class ShipmentCustomsUpdate(BaseModel):
    cargo_description: str | None = Field(default=None, max_length=4000)
    country_of_origin: str | None = Field(default=None, max_length=128)
    destination_country: str | None = Field(default=None, max_length=128)
    origin_country: str | None = Field(default=None, max_length=128)
    declared_hs_code: str | None = Field(default=None, max_length=32)


class RuleInput(BaseModel):
    rule_code: str = Field(min_length=3, max_length=64)
    title: str = Field(min_length=3, max_length=200)
    description: str | None = None
    destination_country: str | None = None
    cargo_type: str | None = None
    mandatory_documents_json: list[str] = []
    mandatory_fields_json: list[str] = []
    restricted_keywords_json: list[str] = []
    effective_from: datetime | None = None
    effective_to: datetime | None = None
    is_active: bool = True


class HsCodeInput(BaseModel):
    hs_code: str = Field(min_length=4, max_length=16)
    chapter: str
    heading: str
    description: str = Field(min_length=3)
    category: str = Field(min_length=2)
    keywords_json: list[str] = []
    restricted_flag: bool = False
    restriction_note: str | None = None
    source_name: str = Field(min_length=2)
    is_active: bool = True


class CorrectionRequest(BaseModel):
    missing_documents: list[str] = Field(default_factory=list)
    incorrect_fields: list[str] = Field(default_factory=list)
    instructions: str = Field(default="", max_length=4000)


def _shipment_summary(db: Session, shipment: ShipmentRequest, customer: User | None = None) -> dict[str, Any]:
    assessment = db.query(CustomsShipmentAssessment).filter_by(shipment_id=shipment.id).first()
    docs = (db.query(ShipmentDocument).filter(ShipmentDocument.shipment_id == shipment.id)
        .order_by(ShipmentDocument.document_type, ShipmentDocument.version_number.desc()).all())
    no_submitted_documents = not any(doc.is_submitted for doc in docs)
    stale_unsubmitted_assessment = assessment is not None and assessment.admin_decision == "PENDING" and no_submitted_documents and assessment.workflow_stage not in {"LEGACY_INCOMPLETE", "NOT_SUBMITTED", "DRAFT"}
    stale_country_check = assessment is not None and bool((shipment.destination_country or '').strip()) and "destination_country" in (assessment.missing_fields_json or [])
    if assessment is None or stale_unsubmitted_assessment or stale_country_check:
        assessment = CustomsService.assess(db, shipment, customer)
    account = shipment.customer
    result = {"shipment": {"id": shipment.id, "customer_id": shipment.customer_id,
        "customer_name": account.full_name if account else None, "customer_email": account.email if account else None,
        "origin": shipment.origin, "origin_country": shipment.origin_country,
        "destination": shipment.destination, "cargo_type": shipment.cargo_type, "cargo_description": shipment.cargo_description,
        "container_quantity": shipment.container_quantity, "cargo_weight": shipment.cargo_weight,
        "country_of_origin": shipment.country_of_origin, "destination_country": shipment.destination_country,
        "declared_hs_code": shipment.declared_hs_code, "status": shipment.status, "created_at": shipment.created_at},
        "assessment": _assessment_dict(assessment), "documents": [_document(d) for d in docs]}
    if assessment.admin_decision == "CORRECTION_REQUIRED":
        latest_correction = db.query(CustomsAuditEntry).filter(
            CustomsAuditEntry.shipment_id == shipment.id,
            CustomsAuditEntry.action == "CUSTOMS_CORRECTION_REQUESTED",
        ).order_by(CustomsAuditEntry.created_at.desc()).first()
        result["assessment"]["correction_instructions"] = (latest_correction.new_value_json or {}).get("instructions") if latest_correction else None
    return result


def _assessment_dict(a: CustomsShipmentAssessment) -> dict[str, Any]:
    return {"id": a.id, "workflow_stage": a.workflow_stage, "verification_status": a.verification_status,
        "risk_level": a.risk_level, "clearance_readiness": a.clearance_readiness, "admin_decision": a.admin_decision,
        "hs_verification_status": a.hs_verification_status, "hs_evidence": a.hs_evidence_json,
        "applied_rules": a.applied_rules_json,
        "required_documents": sorted({doc for rule in (a.applied_rules_json or []) for doc in (rule.get("mandatory_documents") or [])}),
        "missing_documents": a.missing_documents_json,
        "missing_fields": a.missing_fields_json, "discrepancies": a.discrepancies_json,
        "risk_reasons": a.risk_reasons_json,
        "correction_requirements": a.correction_requirements_json or [], "updated_at": a.updated_at}


def _document(d: ShipmentDocument) -> dict[str, Any]:
    return {"id": d.id, "document_type": d.document_type, "original_filename": d.original_filename,
        "version_number": d.version_number, "is_latest": d.is_latest, "is_submitted": d.is_submitted,
        "processing_status": d.processing_status, "review_status": d.review_status,
        "workflow_status": ("APPROVED" if d.review_status == "APPROVED" else
            "NEEDS_CORRECTION" if d.review_status in {"NEEDS_CORRECTION", "REJECTED"} else
            "PENDING_ADMIN_REVIEW" if d.is_submitted else "UPLOADED"),
        "ocr_engine": d.ocr_engine, "extraction_confidence": d.extraction_confidence,
        "extracted_fields": d.extracted_fields, "extraction_results": d.extraction_results or {}, "verified_fields": d.verified_fields,
        "verification_result": d.verification_result, "admin_comments": d.admin_comments,
        "reviewed_at": d.reviewed_at, "submitted_at": d.submitted_at, "created_at": d.created_at,
        "updated_at": d.updated_at, "parent_document_id": d.parent_document_id}


@router.get("/dashboard")
def customer_customs_dashboard(db: Session = Depends(get_db), customer: User = Depends(get_current_customer)):
    shipments = db.query(ShipmentRequest).filter(ShipmentRequest.customer_id == customer.id).order_by(ShipmentRequest.created_at.desc()).all()
    rows = [_shipment_summary(db, shipment, customer) for shipment in shipments]
    assessments = [row["assessment"] for row in rows]
    docs = [doc for row in rows for doc in row["documents"]]
    return {"total_shipments": len(rows), "documents_submitted": sum(bool(d["is_submitted"]) for d in docs),
        "documents_pending": sum(d["is_latest"] and d["is_submitted"] and d["review_status"] == "PENDING" for d in docs),
        "documents_requiring_correction": sum(d["is_latest"] and d["review_status"] == "NEEDS_CORRECTION" for d in docs),
        "pending_admin_review": sum(a["admin_decision"] == "PENDING" and any(d["is_submitted"] for d in row["documents"]) for a, row in zip(assessments, rows)),
        "legacy_incomplete_shipments": sum(a["workflow_stage"] == "LEGACY_INCOMPLETE" for a in assessments),
        "submitted_customs_applications": sum(any(d["is_submitted"] for d in row["documents"]) for row in rows),
        "ready_for_clearance": sum(a["clearance_readiness"] == "READY_FOR_CLEARANCE" for a in assessments),
        "high_risk_shipments": sum(a["risk_level"] == "HIGH" for a in assessments),
        "shipments": rows[:50]}


@router.get("/shipments")
def customer_customs_shipments(db: Session = Depends(get_db), customer: User = Depends(get_current_customer)):
    shipments = db.query(ShipmentRequest).filter(ShipmentRequest.customer_id == customer.id).order_by(ShipmentRequest.created_at.desc()).all()
    return [_shipment_summary(db, item, customer) for item in shipments]


@router.get("/shipments/{shipment_id}")
def customer_customs_shipment(shipment_id: str, db: Session = Depends(get_db), customer: User = Depends(get_current_customer)):
    shipment = CustomsService.get_shipment(db, shipment_id, customer)
    return _shipment_summary(db, shipment, customer)


def _shipment_history(db: Session, shipment_id: str, include_internal: bool = False) -> list[dict[str, Any]]:
    entries = db.query(CustomsAuditEntry).filter(CustomsAuditEntry.shipment_id == shipment_id).order_by(
        CustomsAuditEntry.created_at.desc()).all()
    return [_history_entry(item, include_internal=include_internal) for item in entries]


def _history_entry(item: CustomsAuditEntry, include_internal: bool = False) -> dict[str, Any]:
    current = dict(item.new_value_json) if isinstance(item.new_value_json, dict) else item.new_value_json
    notes = item.notes
    if not include_internal:
        if isinstance(current, dict):
            current.pop("internal_review_notes", None)
            if item.action.startswith("HS_CODE_"):
                current.pop("notes", None)
        if item.action.startswith("CLEARANCE_") or item.action.startswith("HS_CODE_") or item.action == "DOCUMENT_APPROVED":
            notes = None
    return {"id": item.id, "action": item.action, "actor_email": item.actor_email,
        "actor_role": item.actor_role, "previous": item.previous_value_json, "current": current,
        "notes": notes, "document_id": item.document_id, "created_at": item.created_at}


@router.get("/shipments/{shipment_id}/history")
def customer_customs_history(shipment_id: str, db: Session = Depends(get_db), customer: User = Depends(get_current_customer)):
    shipment = CustomsService.get_shipment(db, shipment_id, customer)
    return {"shipment_id": shipment.id, "history": _shipment_history(db, shipment.id)}


@router.get("/admin/shipments/{shipment_id}/history")
def admin_customs_history(shipment_id: str, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    shipment = CustomsService.get_shipment(db, shipment_id, admin)
    return {"shipment_id": shipment.id, "history": _shipment_history(db, shipment.id, include_internal=True),
        "shipment_fields": {"cargo_description": shipment.cargo_description,
            "country_of_origin": shipment.country_of_origin, "destination_country": shipment.destination_country,
            "declared_hs_code": shipment.declared_hs_code}}


@router.put("/shipments/{shipment_id}")
def update_customs_information(shipment_id: str, data: ShipmentCustomsUpdate,
                               db: Session = Depends(get_db), customer: User = Depends(get_current_customer)):
    shipment = CustomsService.get_shipment(db, shipment_id, customer)
    changes = data.model_dump(exclude_unset=True)
    previous = {key: getattr(shipment, key) for key in changes}
    for key, value in changes.items():
        setattr(shipment, key, value.strip() if isinstance(value, str) else value)
    CustomsService._audit(db, "SHIPMENT_CUSTOMS_INFO_UPDATED", customer, shipment.id,
                          previous=previous, new={key: getattr(shipment, key) for key in changes})
    db.commit()
    CustomsService.assess(db, shipment, customer)
    return _shipment_summary(db, shipment, customer)


@router.post("/shipments/{shipment_id}/assess")
def refresh_assessment(shipment_id: str, db: Session = Depends(get_db), customer: User = Depends(get_current_customer)):
    shipment = CustomsService.get_shipment(db, shipment_id, customer)
    return _assessment_dict(CustomsService.assess(db, shipment, customer))


@router.post("/shipments/{shipment_id}/resubmit")
def resubmit_customs_application(shipment_id: str, db: Session = Depends(get_db), customer: User = Depends(get_current_customer)):
    shipment = CustomsService.get_shipment(db, shipment_id, customer)
    assessment = db.query(CustomsShipmentAssessment).filter_by(shipment_id=shipment.id).first()
    if not assessment or assessment.admin_decision != "CORRECTION_REQUIRED":
        raise HTTPException(status_code=409, detail="This customs application is not waiting for corrections.")
    latest = db.query(ShipmentDocument).filter(ShipmentDocument.shipment_id == shipment.id,
        ShipmentDocument.is_latest.is_(True), ShipmentDocument.is_submitted.is_(True)).all()
    requirements = assessment.correction_requirements_json or []
    missing_replacements = [item for item in requirements if item.get("type") == "document" and
        not any(doc.document_type == item.get("value") and doc.review_status == "PENDING" for doc in latest)]
    if missing_replacements:
        raise HTTPException(status_code=409, detail={"message": "Upload and submit the requested replacement documents before resubmission.", "requirements": missing_replacements})
    requested_fields = [item.get("value") for item in requirements if item.get("type") == "field"]
    request_event = db.query(CustomsAuditEntry).filter(CustomsAuditEntry.shipment_id == shipment.id,
        CustomsAuditEntry.action == "CUSTOMS_CORRECTION_REQUESTED").order_by(CustomsAuditEntry.created_at.desc()).first()
    original_values = (request_event.new_value_json or {}).get("field_values_at_request", {}) if request_event else {}
    unresolved_fields = [field for field in requested_fields if field in original_values and
        str(getattr(shipment, field, "") or "").strip() == str(original_values[field] or "").strip()]
    if unresolved_fields:
        raise HTTPException(status_code=409, detail={"message": "Correct the requested shipment fields before resubmission.", "fields": unresolved_fields})
    previous = {"decision": assessment.admin_decision, "requirements": requirements}
    assessment.admin_decision = "PENDING"
    assessment.admin_notes = None
    assessment.correction_requirements_json = []
    assessment.reviewed_by = None
    assessment.reviewed_at = None
    CustomsService._audit(db, "CUSTOMS_CORRECTION_RESUBMITTED", customer, shipment.id,
        previous=previous, new={"decision": "PENDING", "submitted_documents": [d.id for d in latest]})
    db.commit()
    updated = CustomsService.assess(db, shipment, customer)
    for admin_id, in db.query(User.id).filter(User.role == UserRole.ADMIN.value, User.is_active.is_(True)).all():
        NotificationService.create_notification(db, admin_id, "CUSTOMS", "INFO",
            "Customs correction resubmitted", f"Customer resubmitted corrections for shipment {shipment.id}.",
            shipment.id, f"customs-resubmit:{updated.id}:{updated.updated_at.isoformat()}:{admin_id}", dedup_unread_only=False)
    return _assessment_dict(updated)


@router.get("/hs-codes")
def search_hs_codes(q: str = Query(min_length=2, max_length=100), db: Session = Depends(get_db), customer: User = Depends(get_current_customer)):
    CustomsService.ensure_catalog_and_rules(db)
    query = db.query(HsCodeCatalog).filter(HsCodeCatalog.is_active.is_(True))
    query = query.filter((HsCodeCatalog.hs_code.ilike(f"%{q}%")) | (HsCodeCatalog.description.ilike(f"%{q}%")) |
                         (HsCodeCatalog.category.ilike(f"%{q}%")))
    return [{"hs_code": x.hs_code, "description": x.description, "category": x.category,
        "source": x.source_name, "restricted_flag": x.restricted_flag, "restriction_note": x.restriction_note}
        for x in query.order_by(HsCodeCatalog.hs_code).limit(25).all()]


@router.get("/shipments/{shipment_id}/report")
def customer_customs_report(shipment_id: str, kind: str = "verification", db: Session = Depends(get_db), customer: User = Depends(get_current_customer)):
    if kind == "internal":
        raise HTTPException(status_code=403, detail="Internal reports are restricted to administrators.")
    shipment = CustomsService.get_shipment(db, shipment_id, customer)
    assessment = CustomsService.assess(db, shipment, customer)
    return _pdf(shipment, assessment, kind)


@router.get("/admin/dashboard")
def admin_customs_dashboard(destination: str | None = None, status: str | None = None, risk: str | None = None,
                            customer_id: str | None = None, date_from: datetime | None = None, date_to: datetime | None = None,
                            db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    query = db.query(ShipmentRequest).join(CustomsShipmentAssessment,
        CustomsShipmentAssessment.shipment_id == ShipmentRequest.id, isouter=True)
    if destination: query = query.filter(ShipmentRequest.destination_country.ilike(f"%{destination}%"))
    if customer_id: query = query.filter(ShipmentRequest.customer_id == customer_id)
    if status: query = query.filter(CustomsShipmentAssessment.verification_status == status)
    if risk: query = query.filter(CustomsShipmentAssessment.risk_level == risk.upper())
    if date_from: query = query.filter(ShipmentRequest.created_at >= date_from)
    if date_to: query = query.filter(ShipmentRequest.created_at <= date_to)
    shipments = query.order_by(ShipmentRequest.created_at.desc()).limit(500).all()
    rows = [_shipment_summary(db, s, admin) for s in shipments]
    all_rows = db.query(CustomsShipmentAssessment).all()
    submitted_shipment_ids = {x[0] for x in db.query(ShipmentDocument.shipment_id).filter(
        ShipmentDocument.is_latest.is_(True), ShipmentDocument.is_submitted.is_(True)).distinct().all()}
    return {"total_shipments": len(rows),
        "legacy_incomplete_shipments": sum(a.workflow_stage == "LEGACY_INCOMPLETE" for a in all_rows),
        "not_submitted_applications": sum(a.workflow_stage == "NOT_SUBMITTED" for a in all_rows),
        "submitted_customs_applications": len(submitted_shipment_ids),
        "pending_reviews": sum(a.admin_decision == "PENDING" and a.shipment_id in submitted_shipment_ids for a in all_rows),
        "verified_shipments": sum(a.verification_status == "Passed" for a in all_rows),
        "warning_shipments": sum(a.risk_level == "MEDIUM" for a in all_rows),
        "rejected_submissions": sum(a.admin_decision == "REJECTED" for a in all_rows),
        "high_risk_shipments": sum(a.risk_level == "HIGH" for a in all_rows),
        "documents_awaiting_review": db.query(func.count(ShipmentDocument.id)).filter(ShipmentDocument.is_latest.is_(True),
            ShipmentDocument.is_submitted.is_(True), ShipmentDocument.review_status == "PENDING").scalar() or 0,
        "verified_documents": db.query(func.count(ShipmentDocument.id)).filter(ShipmentDocument.is_latest.is_(True),
            ShipmentDocument.is_submitted.is_(True), ShipmentDocument.review_status == "APPROVED").scalar() or 0,
        "documents_requiring_correction": db.query(func.count(ShipmentDocument.id)).filter(ShipmentDocument.is_latest.is_(True),
            ShipmentDocument.review_status.in_(["NEEDS_CORRECTION", "REJECTED"])).scalar() or 0,
        "correction_required_applications": sum(a.admin_decision == "CORRECTION_REQUIRED" for a in all_rows),
        "escalated_hs_classifications": sum(a.hs_admin_override_status == "ESCALATED" for a in all_rows),
        "internally_approved_shipments": sum(a.clearance_readiness == "READY_FOR_CLEARANCE" for a in all_rows),
        "shipments": rows}


@router.post("/admin/shipments/{shipment_id}/decision")
def admin_clearance_decision(shipment_id: str, decision: str = Query(...), notes: str | None = None,
                             db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    shipment = CustomsService.get_shipment(db, shipment_id, admin)
    assessment = CustomsService.assess(db, shipment, admin)
    target = decision.upper()
    if target not in {"APPROVED", "REJECTED", "CORRECTION_REQUIRED", "ESCALATED"}:
        raise HTTPException(status_code=422, detail="Use APPROVED, REJECTED, CORRECTION_REQUIRED, or ESCALATED.")
    if target == "APPROVED":
        unresolved = []
        unresolved.extend(f"Required document: {x}" for x in assessment.missing_documents_json or [])
        unresolved.extend(f"Required field: {x}" for x in assessment.missing_fields_json or [])
        unresolved.extend(f"Unresolved discrepancy: {x.get('field', 'unknown')}" for x in assessment.discrepancies_json or [])
        latest_docs = db.query(ShipmentDocument).filter(ShipmentDocument.shipment_id == shipment.id,
            ShipmentDocument.is_latest.is_(True), ShipmentDocument.is_submitted.is_(True)).all()
        unresolved.extend(f"Document review: {doc.document_type} is {doc.review_status}" for doc in latest_docs if doc.review_status != "APPROVED")
        if assessment.hs_verification_status not in {"VERIFIED", "ADMIN_VERIFIED"}:
            unresolved.append(f"HS classification status: {assessment.hs_verification_status}")
        if assessment.correction_requirements_json:
            unresolved.extend(f"Outstanding correction: {item.get('label') or item.get('value') or item.get('type')}" for item in assessment.correction_requirements_json)
        if assessment.verification_status != "Passed":
            unresolved.append(f"Current document verification status: {assessment.verification_status}")
        if assessment.risk_level != "LOW":
            unresolved.append(f"Current internal screening risk: {assessment.risk_level}")
        if unresolved:
            raise HTTPException(status_code=409, detail={"message": "Internal readiness cannot be approved while mandatory requirements remain unresolved.", "unresolved_requirements": unresolved})
    previous = {"decision": assessment.admin_decision, "readiness": assessment.clearance_readiness}
    assessment.admin_decision = target
    assessment.admin_notes = None
    assessment.reviewed_by = admin.id
    assessment.reviewed_at = datetime.now(timezone.utc)
    assessment.workflow_stage = "ADMIN_VERIFICATION" if target != "APPROVED" else "INTERNAL_READINESS_APPROVED"
    assessment.clearance_readiness = {"APPROVED": "READY_FOR_CLEARANCE", "REJECTED": "REJECTED",
        "CORRECTION_REQUIRED": "CORRECTION_REQUIRED", "ESCALATED": "ESCALATED"}[target]
    CustomsService._audit(db, f"CLEARANCE_{target}", admin, shipment.id, previous=previous,
                          new={"decision": target, "readiness": assessment.clearance_readiness}, notes=notes)
    db.commit()
    NotificationService.create_notification(db, shipment.customer_id, "CUSTOMS", "INFO" if target == "APPROVED" else "WARNING",
        "Customs internal review updated", f"Internal customs review: {target.replace('_', ' ').lower()}.",
        shipment.id, f"customs-clearance:{assessment.id}:{target}:{assessment.reviewed_at.isoformat()}", False)
    return _assessment_dict(assessment)


@router.post("/admin/shipments/{shipment_id}/correction-request")
def request_customs_correction(shipment_id: str, data: CorrectionRequest,
                               db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    shipment = CustomsService.get_shipment(db, shipment_id, admin)
    if not data.missing_documents and not data.incorrect_fields and not data.instructions.strip():
        raise HTTPException(status_code=422, detail="Provide at least one exact correction requirement.")
    assessment = CustomsService.assess(db, shipment, admin)
    requirements = ([{"type": "document", "value": item, "label": f"Submit: {item}"} for item in data.missing_documents] +
        [{"type": "field", "value": item, "label": f"Correct: {item}"} for item in data.incorrect_fields])
    allowed_fields = {"cargo_description", "country_of_origin", "origin_country", "destination_country", "declared_hs_code"}
    invalid_fields = [item for item in data.incorrect_fields if item not in allowed_fields]
    if invalid_fields:
        raise HTTPException(status_code=422, detail={"message": "Unsupported correction field.", "fields": invalid_fields})
    previous = {"decision": assessment.admin_decision, "requirements": assessment.correction_requirements_json or []}
    assessment.admin_decision = "CORRECTION_REQUIRED"
    assessment.clearance_readiness = "CORRECTION_REQUIRED"
    assessment.workflow_stage = "CORRECTION_REQUIRED"
    assessment.correction_requirements_json = requirements
    assessment.admin_notes = data.instructions.strip()
    assessment.reviewed_by = admin.id
    assessment.reviewed_at = datetime.now(timezone.utc)
    CustomsService._audit(db, "CUSTOMS_CORRECTION_REQUESTED", admin, shipment.id,
        previous=previous, new={"requirements": requirements, "instructions": data.instructions.strip(),
            "field_values_at_request": {field: getattr(shipment, field) for field in data.incorrect_fields}})
    db.commit()
    requested = [item["label"] for item in requirements]
    if data.instructions.strip(): requested.append(data.instructions.strip())
    exact = "; ".join(requested)
    NotificationService.create_notification(db, shipment.customer_id, "CUSTOMS", "WARNING",
        "Customs corrections requested", f"Shipment {shipment.id}: {exact}", shipment.id,
        f"customs-correction:{assessment.id}:{assessment.reviewed_at.isoformat()}", dedup_unread_only=False)
    return _assessment_dict(assessment)


@router.post("/admin/shipments/{shipment_id}/hs-decision")
def admin_hs_decision(shipment_id: str, decision: str = Query(...), notes: str | None = None,
                      db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    shipment = CustomsService.get_shipment(db, shipment_id, admin)
    target = decision.upper()
    if target not in {"VERIFIED", "ADMIN_VERIFIED", "REJECTED", "ESCALATED", "UNABLE_TO_VERIFY"}:
        raise HTTPException(status_code=422, detail="Unsupported HS review decision.")
    assessment = CustomsService.assess(db, shipment, admin)
    previous = assessment.hs_admin_override_status
    assessment.hs_admin_override_status = target
    event_time = datetime.now(timezone.utc)
    assessment.reviewed_by = admin.id
    assessment.reviewed_at = event_time
    CustomsService._audit(db, f"HS_CODE_{target}", admin, shipment.id,
                          previous={"status": previous}, new={"status": target, "notes": notes,
                              "evidence": assessment.hs_evidence_json, "reviewer_id": admin.id,
                              "reviewed_at": event_time.isoformat()})
    db.commit()
    assessment = CustomsService.assess(db, shipment, admin)
    event_key_time = event_time.isoformat()
    NotificationService.create_notification(db, shipment.customer_id, "CUSTOMS",
        "INFO" if target in {"VERIFIED", "ADMIN_VERIFIED"} else "WARNING", "HS Code review updated",
        f"HS Code review: {target.replace('_', ' ').lower()}.", shipment.id,
        f"customs-hs:{assessment.id}:{target}:{event_key_time}", dedup_unread_only=False)
    if target == "ESCALATED":
        for admin_id, in db.query(User.id).filter(User.role == "ADMIN", User.is_active.is_(True)).all():
            NotificationService.create_notification(db, admin_id, "CUSTOMS", "HIGH", "HS classification escalated",
                f"Shipment {shipment.id}: {notes or 'Specialist review requested.'}", shipment.id,
                f"customs-hs-escalated:{assessment.id}:{event_key_time}:{admin_id}", dedup_unread_only=False)
    return _assessment_dict(assessment)


@router.get("/admin/rules")
def list_rules(db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    CustomsService.ensure_catalog_and_rules(db)
    return [{**CustomsService.rule_snapshot(r), "id": r.id, "created_at": r.created_at, "updated_at": r.updated_at}
        for r in db.query(CustomsRule).order_by(CustomsRule.rule_code).all()]


@router.post("/admin/rules")
def create_rule(data: RuleInput, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    if db.query(CustomsRule.id).filter(CustomsRule.rule_code == data.rule_code).first():
        raise HTTPException(status_code=409, detail="Rule code already exists.")
    rule = CustomsService.save_rule(db, data.model_dump(), admin)
    return {**CustomsService.rule_snapshot(rule), "id": rule.id}


@router.put("/admin/rules/{rule_id}")
def update_rule(rule_id: str, data: RuleInput, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    rule = db.get(CustomsRule, rule_id)
    if not rule: raise HTTPException(status_code=404, detail="Customs rule not found.")
    return {**CustomsService.rule_snapshot(CustomsService.save_rule(db, data.model_dump(), admin, rule)), "id": rule.id}


@router.get("/admin/rules/{rule_id}/versions")
def rule_versions(rule_id: str, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    if not db.get(CustomsRule, rule_id): raise HTTPException(status_code=404, detail="Customs rule not found.")
    return [{"version_number": v.version_number, "snapshot": v.snapshot_json, "changed_by": v.changed_by_email,
             "reason": v.change_reason, "created_at": v.created_at}
            for v in db.query(CustomsRuleVersion).filter_by(rule_id=rule_id).order_by(CustomsRuleVersion.version_number.desc()).all()]


@router.get("/admin/hs-codes")
def admin_hs_codes(q: str | None = None, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    CustomsService.ensure_catalog_and_rules(db)
    query = db.query(HsCodeCatalog)
    if q: query = query.filter((HsCodeCatalog.hs_code.ilike(f"%{q}%")) | (HsCodeCatalog.description.ilike(f"%{q}%")))
    return [{"hs_code": x.hs_code, "description": x.description, "category": x.category, "source": x.source_name,
             "restricted_flag": x.restricted_flag, "restriction_note": x.restriction_note} for x in query.limit(100).all()]


@router.post("/admin/hs-codes")
def create_hs_code(data: HsCodeInput, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    code = "".join(ch for ch in data.hs_code if ch.isdigit())
    if not code:
        raise HTTPException(status_code=422, detail="HS Code must contain digits.")
    if db.query(HsCodeCatalog.id).filter(HsCodeCatalog.hs_code == code).first():
        raise HTTPException(status_code=409, detail="HS Code already exists.")
    item = HsCodeCatalog(**{**data.model_dump(), "hs_code": code}, chapter=data.chapter or code[:2], heading=data.heading or code[:4])
    db.add(item); db.flush()
    CustomsService._audit(db, "HS_CATALOG_CREATED", admin, new={"hs_code": code, "source": data.source_name})
    db.commit(); db.refresh(item)
    return {"hs_code": item.hs_code, "description": item.description, "category": item.category, "source": item.source_name}


@router.put("/admin/hs-codes/{hs_code}")
def update_hs_code(hs_code: str, data: HsCodeInput, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    item = db.query(HsCodeCatalog).filter(HsCodeCatalog.hs_code == hs_code).first()
    if not item: raise HTTPException(status_code=404, detail="HS Code entry not found.")
    previous = {"description": item.description, "category": item.category, "source_name": item.source_name, "is_active": item.is_active}
    for key, value in data.model_dump().items(): setattr(item, key, value)
    CustomsService._audit(db, "HS_CATALOG_UPDATED", admin, previous=previous,
                          new={"description": item.description, "category": item.category, "source_name": item.source_name, "is_active": item.is_active})
    db.commit(); db.refresh(item)
    return {"hs_code": item.hs_code, "description": item.description, "category": item.category, "source": item.source_name}


@router.get("/admin/shipments/{shipment_id}/report")
def admin_customs_report(shipment_id: str, kind: str = "internal", db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    shipment = CustomsService.get_shipment(db, shipment_id, admin)
    assessment = CustomsService.assess(db, shipment, admin)
    return _pdf(shipment, assessment, kind)


def _pdf(shipment: ShipmentRequest, assessment: CustomsShipmentAssessment, kind: str):
    if kind not in {"verification", "checklist", "missing", "comparison", "internal"}:
        raise HTTPException(status_code=422, detail="Unknown report type.")
    lines = [f"Customs {kind.title()} Report", f"Generated {datetime.now(timezone.utc).isoformat()}",
        f"Shipment {shipment.id}: {shipment.origin} -> {shipment.destination}",
        f"Cargo: {shipment.cargo_type} / {shipment.cargo_description or 'Description unavailable'}",
        f"Weight: {shipment.cargo_weight} kg | Quantity: {shipment.container_quantity}",
        f"Country of origin: {shipment.country_of_origin or 'Not provided'} | HS Code: {shipment.declared_hs_code or 'Not provided'}",
        f"Verification: {assessment.verification_status} | Risk: {assessment.risk_level}",
        f"Internal readiness: {assessment.clearance_readiness} (not government customs clearance)", "",
        "Missing documents: " + (", ".join(assessment.missing_documents_json or []) or "None identified"),
        "Missing fields: " + (", ".join(assessment.missing_fields_json or []) or "None identified"), "", "Risk reasons:"]
    lines.extend(f"- {x}" for x in assessment.risk_reasons_json or ["No screening reasons recorded."])
    lines.extend(["", "Discrepancies:"])
    for item in assessment.discrepancies_json or []:
        lines.append(f"- {item.get('field')}: {item.get('explanation')} Values: {json_safe(item.get('values'))}. Recommendation: {item.get('recommended_correction')}")
    if kind == "internal": lines.extend(["", f"Admin decision: {assessment.admin_decision}", f"Admin notes: {assessment.admin_notes or 'None'}"])
    buffer = BytesIO(); pdf = canvas.Canvas(buffer, pagesize=letter); _, height = letter
    y = height - 54
    for line in lines:
        if y < 48: pdf.showPage(); y = height - 54
        pdf.drawString(48, y, line[:130]); y -= 16
    pdf.save(); buffer.seek(0)
    return StreamingResponse(buffer, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="customs_{shipment.id}_{kind}.pdf"'})


def json_safe(value: Any) -> str:
    import json
    return json.dumps(value, ensure_ascii=True, default=str)
