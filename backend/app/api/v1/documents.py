import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.exc import IntegrityError
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.v1.deps import get_current_admin, get_current_customer
from app.core.config import settings
from app.database.session import get_db
from app.models.shipment import ShipmentRequest
from app.models.shipment_document import ShipmentDocument
from app.models.user import User
from app.services.customs_service import CustomsService
from app.services.document_extraction import extract_document
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/documents", tags=["Shipping Documents"])
ALLOWED_TYPES = {"application/pdf", "image/png", "image/jpeg"}
ALLOWED_DOCUMENT_TYPES = {"Commercial Invoice", "Bill of Lading", "Packing List", "Certificate of Origin", "HS Code Supporting Document", "Other"}
MAGIC = {"application/pdf": b"%PDF-", "image/png": b"\x89PNG\r\n\x1a\n", "image/jpeg": b"\xff\xd8\xff"}


@router.post("/upload")
async def upload_document(file: UploadFile = File(...), document_type: str = Form(...),
                          shipment_id: str = Form(...), replace_document_id: str | None = Form(None),
                          db: Session = Depends(get_db), customer: User = Depends(get_current_customer)):
    if document_type not in ALLOWED_DOCUMENT_TYPES:
        raise HTTPException(status_code=422, detail="Unsupported document type.")
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=415, detail="Upload a PDF, JPG, JPEG, or PNG file.")
    shipment = CustomsService.get_shipment(db, shipment_id, customer)
    content = await file.read(settings.DOCUMENT_MAX_SIZE_BYTES + 1)
    if len(content) > settings.DOCUMENT_MAX_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="Document exceeds the configured maximum size.")
    if not content.startswith(MAGIC[file.content_type]):
        raise HTTPException(status_code=415, detail="File content does not match its declared document type.")
    digest = hashlib.sha256(content).hexdigest()
    duplicate = db.query(ShipmentDocument).filter(
        ShipmentDocument.shipment_id == shipment.id, ShipmentDocument.document_type == document_type,
        ShipmentDocument.file_sha256 == digest, ShipmentDocument.is_latest.is_(True),
    ).first()
    if duplicate:
        raise HTTPException(status_code=409, detail="This exact document version has already been uploaded.")
    parent = None
    version = 1
    if replace_document_id:
        parent = db.query(ShipmentDocument).filter(ShipmentDocument.id == replace_document_id).with_for_update().first()
        if not parent or parent.customer_id != customer.id or parent.shipment_id != shipment.id or parent.document_type != document_type:
            raise HTTPException(status_code=404, detail="Replaceable document version not found.")
        if not parent.is_latest:
            raise HTTPException(status_code=409, detail="This document version is stale. Refresh the shipment history and replace the current version.")
        current_max = db.query(ShipmentDocument.version_number).filter(
            ShipmentDocument.shipment_id == shipment.id,
            ShipmentDocument.document_type == document_type,
        ).order_by(ShipmentDocument.version_number.desc()).with_for_update().first()
        version = (current_max[0] if current_max else 0) + 1
        if parent.review_status != "APPROVED":
            parent.is_latest = False
    storage = Path(settings.DOCUMENT_STORAGE_PATH).resolve()
    storage.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid.uuid4().hex}{Path(file.filename or 'upload').suffix.lower()}"
    stored_path = storage / stored_filename
    stored_path.write_bytes(content)
    extraction = extract_document(stored_path, document_type, file.content_type)
    document = ShipmentDocument(
        customer_id=customer.id, shipment_id=shipment.id, document_type=document_type,
        original_filename=Path(file.filename or "document").name[:255], stored_filename=stored_filename,
        content_type=file.content_type, size_bytes=str(len(content)), version_number=version,
        parent_document_id=parent.id if parent else None,
        is_latest=parent is None or parent.review_status != "APPROVED", is_submitted=False,
        file_sha256=digest, ocr_engine=extraction["engine"], extraction_confidence=extraction["confidence"],
        raw_extracted_text=extraction["text"][:200000] if extraction["text"] else None,
        processing_status=extraction["status"], review_status="PENDING", extracted_fields=extraction["fields"],
        extraction_results={name: {**result, "source_document": Path(file.filename or "document").name[:255]}
                            for name, result in extraction.get("field_results", {}).items()},
        verification_result={"status": "Pending", "warnings": extraction["warnings"], "requires_admin_review": True},
    )
    db.add(document)
    CustomsService._audit(db, "DOCUMENT_REPLACED" if parent else "DOCUMENT_UPLOADED", customer,
                          shipment.id, document.id,
                          previous={"document_id": parent.id, "version": parent.version_number} if parent else None,
                          new={"document_type": document_type, "version": version, "sha256": digest})
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        stored_path.unlink(missing_ok=True)
        raise HTTPException(status_code=409, detail="A newer document version was created concurrently. Refresh and retry.") from exc
    db.refresh(document)
    NotificationService.create_notification(db, customer.id, "CUSTOMS", "INFO", "Document uploaded",
        f"{document_type} v{version} is uploaded and awaits submission/review.", shipment.id,
        f"customs-upload:{document.id}")
    return _serialize(document)


@router.get("/mine")
def list_mine(shipment_id: str | None = None, db: Session = Depends(get_db), customer: User = Depends(get_current_customer)):
    query = db.query(ShipmentDocument).filter(ShipmentDocument.customer_id == customer.id)
    if shipment_id:
        CustomsService.get_shipment(db, shipment_id, customer)
        query = query.filter(ShipmentDocument.shipment_id == shipment_id)
    return [_serialize(d) for d in query.order_by(ShipmentDocument.created_at.desc()).all()]


@router.post("/shipments/{shipment_id}/submit")
def submit_documents(shipment_id: str, db: Session = Depends(get_db), customer: User = Depends(get_current_customer)):
    shipment = CustomsService.get_shipment(db, shipment_id, customer)
    pending_drafts = db.query(ShipmentDocument).filter(ShipmentDocument.shipment_id == shipment.id,
        ShipmentDocument.customer_id == customer.id, ShipmentDocument.is_submitted.is_(False)).order_by(
            ShipmentDocument.document_type, ShipmentDocument.version_number.desc()).all()
    newest_by_type = {}
    for draft in pending_drafts:
        newest_by_type.setdefault(draft.document_type, draft)
    docs = []
    approved_parents = []
    for draft in newest_by_type.values():
        if draft.is_latest:
            docs.append(draft)
            continue
        parent = db.query(ShipmentDocument).filter(ShipmentDocument.id == draft.parent_document_id,
            ShipmentDocument.customer_id == customer.id, ShipmentDocument.shipment_id == shipment.id,
            ShipmentDocument.is_latest.is_(True), ShipmentDocument.review_status == "APPROVED").with_for_update().first()
        if parent:
            approved_parents.append(parent)
            docs.append(draft)
    if approved_parents:
        for parent in approved_parents:
            parent.is_latest = False
        db.flush()
        for draft in docs:
            if not draft.is_latest:
                draft.is_latest = True
    if not docs:
        raise HTTPException(status_code=400, detail="Upload at least one new document before submission.")
    for doc in docs:
        doc.is_submitted = True
        doc.submitted_at = datetime.now(timezone.utc)
        CustomsService._audit(db, "DOCUMENT_SUBMITTED", customer, shipment.id, doc.id,
                              previous={"is_submitted": False}, new={"is_submitted": True})
    db.commit()
    assessment = CustomsService.assess(db, shipment, customer)
    for admin_id, in db.query(User.id).filter(User.role == "ADMIN", User.is_active.is_(True)).all():
        NotificationService.create_notification(db, admin_id, "CUSTOMS", "INFO", "Customs documents submitted",
            f"Customer submitted {len(docs)} document(s) for shipment {shipment.id}.", shipment.id,
            f"customs-doc-submit:{shipment.id}:{max(doc.submitted_at for doc in docs).isoformat()}:{admin_id}", dedup_unread_only=False)
    return {"submitted_count": len(docs), "assessment": _assessment(assessment)}


@router.delete("/{document_id}")
def delete_draft(document_id: str, db: Session = Depends(get_db), customer: User = Depends(get_current_customer)):
    doc = db.get(ShipmentDocument, document_id)
    if not doc or doc.customer_id != customer.id:
        raise HTTPException(status_code=404, detail="Document not found.")
    if doc.is_submitted or doc.review_status != "PENDING":
        raise HTTPException(status_code=409, detail="Submitted document versions are retained in the audit history.")
    CustomsService._audit(db, "DOCUMENT_DRAFT_DELETED", customer, doc.shipment_id, doc.id,
                          new={"document_type": doc.document_type})
    path = (Path(settings.DOCUMENT_STORAGE_PATH).resolve() / doc.stored_filename).resolve()
    db.delete(doc)
    db.commit()
    if path.parent == Path(settings.DOCUMENT_STORAGE_PATH).resolve() and path.is_file():
        path.unlink()
    return {"deleted": True}


@router.get("/{document_id}/file")
def customer_document_file(document_id: str, db: Session = Depends(get_db), customer: User = Depends(get_current_customer)):
    doc = db.get(ShipmentDocument, document_id)
    if not doc or doc.customer_id != customer.id:
        raise HTTPException(status_code=404, detail="Document not found.")
    return _file_response(doc)


@router.get("/admin")
def list_admin_documents(shipment_id: str | None = None, review_status: str | None = None,
                         customer_id: str | None = None, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    query = db.query(ShipmentDocument)
    if shipment_id: query = query.filter(ShipmentDocument.shipment_id == shipment_id)
    if review_status: query = query.filter(ShipmentDocument.review_status == review_status.upper())
    if customer_id: query = query.filter(ShipmentDocument.customer_id == customer_id)
    return [_serialize(d) for d in query.order_by(ShipmentDocument.created_at.desc()).all()]


@router.get("/admin/{document_id}/file")
def admin_document_file(document_id: str, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    doc = db.get(ShipmentDocument, document_id)
    if not doc: raise HTTPException(status_code=404, detail="Document not found.")
    return _file_response(doc)


@router.post("/admin/{document_id}/review")
def admin_review_document(document_id: str, review_status: str = Form(...), comments: str | None = Form(None),
                          verified_fields_json: str | None = Form(None),
                          internal_review_notes: str | None = Form(None),
                          db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    doc = db.get(ShipmentDocument, document_id)
    if not doc: raise HTTPException(status_code=404, detail="Document not found.")
    fields = None
    if verified_fields_json:
        import json
        try: fields = json.loads(verified_fields_json)
        except ValueError as exc: raise HTTPException(status_code=422, detail="Verified fields must be valid JSON.") from exc
        if not isinstance(fields, dict): raise HTTPException(status_code=422, detail="Verified fields must be an object.")
    return _serialize(CustomsService.update_document_review(db, doc, admin, review_status.upper(), comments, fields,
                                                            internal_review_notes))


def _file_response(document: ShipmentDocument) -> FileResponse:
    root = Path(settings.DOCUMENT_STORAGE_PATH).resolve()
    path = (root / document.stored_filename).resolve()
    if path.parent != root or not path.is_file():
        raise HTTPException(status_code=404, detail="Stored document file is unavailable.")
    return FileResponse(path, media_type=document.content_type, filename=document.original_filename)


def _serialize(document: ShipmentDocument) -> dict:
    return {"id": document.id, "shipment_id": document.shipment_id, "customer_id": document.customer_id,
        "document_type": document.document_type, "original_filename": document.original_filename,
        "content_type": document.content_type, "size_bytes": int(document.size_bytes),
        "version_number": document.version_number, "parent_document_id": document.parent_document_id,
        "is_latest": document.is_latest, "is_submitted": document.is_submitted, "processing_status": document.processing_status,
        "review_status": document.review_status,
        "workflow_status": ("APPROVED" if document.review_status == "APPROVED" else
            "NEEDS_CORRECTION" if document.review_status in {"NEEDS_CORRECTION", "REJECTED"} else
            "PENDING_ADMIN_REVIEW" if document.is_submitted else "UPLOADED"),
        "ocr_engine": document.ocr_engine,
        "extraction_confidence": document.extraction_confidence, "extracted_fields": document.extracted_fields,
        "extraction_results": document.extraction_results or {},
        "verified_fields": document.verified_fields, "verification_result": document.verification_result,
        "admin_comments": document.admin_comments if document.review_status in {"NEEDS_CORRECTION", "REJECTED"} else None,
        "reviewed_by": document.reviewed_by,
        "reviewed_at": document.reviewed_at, "submitted_at": document.submitted_at,
        "created_at": document.created_at, "updated_at": document.updated_at}


def _assessment(a):
    return {"id": a.id, "shipment_id": a.shipment_id, "workflow_stage": a.workflow_stage,
        "verification_status": a.verification_status, "risk_level": a.risk_level,
        "clearance_readiness": a.clearance_readiness, "admin_decision": a.admin_decision,
        "hs_verification_status": a.hs_verification_status, "hs_evidence": a.hs_evidence_json,
        "missing_documents": a.missing_documents_json, "missing_fields": a.missing_fields_json,
        "discrepancies": a.discrepancies_json, "risk_reasons": a.risk_reasons_json,
        "applied_rules": a.applied_rules_json, "updated_at": a.updated_at}
